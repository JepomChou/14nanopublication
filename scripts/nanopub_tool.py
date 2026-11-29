#!/usr/bin/env python3
"""Deterministic corpus ingestion and structural nanopublication validation.

This tool deliberately does not use the network, install dependencies, or alter
scientific results.  It only reads local files and checks their structure and
quoted evidence.
"""

import argparse
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata


SCHEMA_VERSION = "1.0"
TEXT_SUFFIXES = {".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".html", ".htm"}
SUPPORT_VALUES = {"direct", "indirect", "contradicts", "unsupported"}
CONFIDENCE_VALUES = {"high", "medium", "low", "unknown"}
SCHEMA_TYPES = {"null", "boolean", "object", "array", "number", "integer", "string"}
PREDICATES = {
    "increases", "decreases", "improves", "worsens", "outperforms", "underperforms",
    "greater_than", "less_than", "equals", "not_equals", "associated_with",
    "correlates_with", "predicts", "causes", "activates", "inhibits", "regulates",
    "has_value", "has_property", "has_part", "uses", "evaluates", "measures",
    "includes", "located_in", "expressed_in", "derived_from", "interacts_with",
    "binds_to", "reports", "supports", "contradicts", "hypothesizes", "other",
}
POLARITY_VALUES = {"positive", "negative"}
MODALITY_VALUES = {"observed", "reported", "inferred", "hypothesized", "recommended", "estimated"}
CLAIM_ROLE_VALUES = {"background", "method", "result", "discussion", "conclusion", "other"}
EVIDENCE_ORIGIN_VALUES = {
    "current_study", "cited_work", "author_interpretation", "external_material", "unknown",
}
UNCERTAINTY_KINDS = {
    "material_missing", "not_reported", "unable_to_determine", "source_conflict",
    "ocr_uncertain", "metadata_missing", "tool_failure", "contract_limit", "other",
}
EVIDENCE_TYPES = {
    "prose", "table", "figure", "caption", "equation", "metadata", "supplement", "other",
}
ANNOTATION_KEYWORDS = {
    "title", "description", "examples", "default", "$schema", "$id", "$comment",
}
DEFINITION_KEYWORDS = {"$defs", "definitions"}
SUPPORTED_SCHEMA_KEYWORDS = ANNOTATION_KEYWORDS | DEFINITION_KEYWORDS | {
    "$ref", "type", "properties", "required", "additionalProperties", "items", "enum",
    "const", "pattern", "minLength", "maxLength", "minItems", "maxItems", "minimum",
    "maximum", "anyOf", "oneOf", "allOf",
}


class OperationalError(Exception):
    """A missing, unreadable, or malformed required input/output."""


def _read_bytes(path, description):
    try:
        return Path(path).read_bytes()
    except (OSError, ValueError) as exc:
        raise OperationalError("无法读取{}: {} ({})".format(description, path, exc))


def _load_json(path, description):
    raw = _read_bytes(path, description)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise OperationalError("{}不是有效 UTF-8: {} ({})".format(description, path, exc))
    try:
        return json.loads(text, parse_constant=lambda value: (_ for _ in ()).throw(
            ValueError("非标准 JSON 常量 {}".format(value))))
    except (json.JSONDecodeError, ValueError) as exc:
        raise OperationalError("{}不是有效 JSON: {} ({})".format(description, path, exc))


def _write_json(path, value):
    try:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    except (OSError, TypeError, ValueError) as exc:
        raise OperationalError("无法写入 JSON: {} ({})".format(path, exc))


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _source_id(relative_path, digest):
    stable = (relative_path + "\0" + digest).encode("utf-8")
    return "src_" + hashlib.sha256(stable).hexdigest()[:24]


def _media_type(path):
    if path.suffix.lower() == ".pdf":
        return "application/pdf"
    explicit = {
        ".md": "text/markdown", ".csv": "text/csv", ".tsv": "text/tab-separated-values",
        ".json": "application/json", ".jsonl": "application/x-ndjson",
        ".html": "text/html", ".htm": "text/html", ".txt": "text/plain",
    }
    suffix = path.suffix.lower()
    if suffix in explicit:
        return explicit[suffix]
    return mimetypes.guess_type(str(path))[0] or "application/octet-stream"


def _short_error(value, limit=500):
    text = str(value).replace("\x00", "").strip()
    if len(text) > limit:
        return text[:limit] + "..."
    return text


def _extract_text(raw):
    text = raw.decode("utf-8-sig")
    return [{"page": 1, "text": text}]


def _extract_pdf(path):
    executable = shutil.which("pdftotext")
    if not executable:
        return None, "pdftotext -layout", "未找到 pdftotext；不会自动安装依赖"
    try:
        # A stdout target avoids temporary-directory ACL problems and preserves
        # the exact pdftotext bytes, including form-feed page boundaries.
        completed = subprocess.run(
            [executable, "-layout", str(path), "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=120,
        )
        if completed.returncode != 0:
            detail = completed.stderr.decode("utf-8", errors="replace")
            return None, "pdftotext -layout", "pdftotext 退出码 {}: {}".format(
                completed.returncode, _short_error(detail))
        raw = completed.stdout
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "pdftotext -layout", "PDF 提取失败: {}".format(_short_error(exc))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return None, "pdftotext -layout", "pdftotext 输出不是 UTF-8: {}".format(exc)
    pieces = text.split("\f")
    # A final form feed is a terminator, not an additional blank page.
    if len(pieces) > 1 and pieces[-1] == "":
        pieces.pop()
    if not pieces or not any(piece.strip() for piece in pieces):
        return None, "pdftotext -layout", "PDF 未提取到文本层"
    return [{"page": index, "text": piece} for index, piece in enumerate(pieces, 1)], \
        "pdftotext -layout", None


def _input_files(input_dir):
    files = []
    for root, dirs, names in os.walk(str(input_dir), followlinks=False):
        dirs[:] = sorted(name for name in dirs if not (Path(root) / name).is_symlink())
        for name in sorted(names):
            path = Path(root) / name
            if path.is_symlink():
                continue
            relative = path.relative_to(input_dir).as_posix()
            if relative in {"case.json", "task.md"}:
                continue
            if path.is_file():
                files.append((relative, path))
    return sorted(files, key=lambda item: item[0])


def _page_warnings(pages):
    blank_pages = [page["page"] for page in pages if not page.get("text", "").strip()]
    warnings = ["第 {} 页为空白".format(page) for page in blank_pages]
    return warnings, blank_pages


def ingest(args):
    input_dir = Path(args.input_dir).resolve()
    work_dir = Path(args.work_dir).resolve()
    if not input_dir.is_dir():
        raise OperationalError("输入目录不存在或不是目录: {}".format(input_dir))
    case_path = input_dir / "case.json"
    task_path = input_dir / "task.md"
    if not case_path.is_file():
        raise OperationalError("缺少必要输入 case.json: {}".format(case_path))
    if not task_path.is_file():
        raise OperationalError("缺少必要输入 task.md: {}".format(task_path))
    case = _load_json(case_path, "case.json")
    if not isinstance(case, dict) or not isinstance(case.get("case_id"), str) or not case["case_id"]:
        raise OperationalError("case.json 必须包含非空字符串 case_id")
    task_raw = _read_bytes(task_path, "task.md")
    try:
        task_raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise OperationalError("task.md 不是有效 UTF-8: {}".format(exc))

    sources = []
    for relative, path in _input_files(input_dir):
        try:
            raw = path.read_bytes()
        except OSError as exc:
            source = {
                "source_id": _source_id(relative, "unreadable"), "path": relative,
                "sha256": "", "bytes": 0, "media_type": _media_type(path),
                "extraction": {
                    "status": "error", "method": "none",
                    "error": "无法读取来源: {}".format(_short_error(exc)),
                },
            }
            sources.append(source)
            continue
        digest = _sha256(raw)
        source = {
            "source_id": _source_id(relative, digest), "path": relative,
            "sha256": digest, "bytes": len(raw), "media_type": _media_type(path),
        }
        suffix = path.suffix.lower()
        pages = None
        if suffix in TEXT_SUFFIXES:
            method = "utf-8"
            try:
                pages = _extract_text(raw)
                error = None
            except UnicodeDecodeError as exc:
                error = "UTF-8 解码失败: {}".format(exc)
        elif suffix == ".pdf":
            pages, method, error = _extract_pdf(path)
        else:
            method = "none"
            error = "不支持的文件类型: {}".format(suffix or "(无扩展名)")
        if error is None and pages is not None:
            page_warnings, blank_pages = _page_warnings(pages)
            extraction = {"status": "ok", "method": method, "error": None}
            if blank_pages:
                extraction.update({
                    "status": "ok_with_warnings", "warnings": page_warnings,
                    "blank_pages": blank_pages,
                })
            source["extraction"] = extraction
            source["pages"] = pages
        else:
            source["extraction"] = {"status": "error", "method": method, "error": error}
        sources.append(source)

    corpus = {"schema_version": SCHEMA_VERSION, "case_id": case["case_id"], "sources": sources}
    summary_sources = []
    all_warnings = []
    all_blank_pages = []
    for source in sources:
        extraction = source["extraction"]
        warnings = list(extraction.get("warnings", []))
        blank_pages = list(extraction.get("blank_pages", []))
        summary_sources.append({
            "source_id": source["source_id"], "path": source["path"],
            "sha256": source["sha256"], "bytes": source["bytes"],
            "status": extraction["status"], "method": extraction["method"],
            "error": extraction["error"], "warnings": warnings, "blank_pages": blank_pages,
        })
        all_warnings.extend("{}: {}".format(source["path"], item) for item in warnings)
        if blank_pages:
            all_blank_pages.append({
                "source_id": source["source_id"], "path": source["path"], "pages": blank_pages,
            })
    summary = {
        "case_id": case["case_id"], "output_contract": case.get("output_contract"),
        "task_file": {"path": "task.md", "sha256": _sha256(task_raw)},
        "sources": summary_sources, "warnings": all_warnings, "blank_pages": all_blank_pages,
    }
    _write_json(work_dir / "corpus.json", corpus)
    _write_json(work_dir / "input-summary.json", summary)

    failed = sum(source["extraction"]["status"] == "error" for source in sources)
    warned = sum(source["extraction"]["status"] == "ok_with_warnings" for source in sources)
    if not sources or failed == len(sources):
        code, status = 2, "unavailable"
    elif failed or warned:
        code, status = 3, "partial"
    else:
        code, status = 0, "ok"
    return code, {
        "command": "ingest", "case_id": case["case_id"], "sources": len(sources),
        "failed_sources": failed, "warning_sources": warned, "status": status,
    }


def _looks_like_schema(contract):
    # A plain field-to-example mapping is not JSON Schema and needs manual
    # contract review.  Once schema keywords appear, unsupported constraints
    # are errors rather than silently ignored.  {} is a valid open schema.
    if isinstance(contract, bool):
        return True
    if not isinstance(contract, dict):
        return False
    if not contract:
        return True
    common_unsupported = {
        "format", "uniqueItems", "patternProperties", "prefixItems", "contains",
        "minContains", "maxContains", "dependentRequired", "dependentSchemas",
        "propertyNames", "if", "then", "else", "not", "exclusiveMinimum",
        "exclusiveMaximum", "multipleOf", "contentEncoding", "contentMediaType",
        "minProperties", "maxProperties", "additionalItems", "unevaluatedItems",
        "unevaluatedProperties", "dependencies", "$recursiveRef", "$recursiveAnchor",
    }
    schema_evidence_keys = (SUPPORTED_SCHEMA_KEYWORDS - ANNOTATION_KEYWORDS) | common_unsupported
    return any(key in schema_evidence_keys or key.startswith("$") for key in contract)


def _json_type_matches(value, expected):
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    return False


def _resolve_local_ref(root_schema, reference):
    if reference == "#":
        return True, root_schema
    if not isinstance(reference, str) or not reference.startswith("#/"):
        return False, None
    target = root_schema
    for raw_part in reference[2:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(target, dict) and part in target:
            target = target[part]
        elif isinstance(target, list) and part.isdigit() and int(part) < len(target):
            target = target[int(part)]
        else:
            return False, None
    return True, target


def _preflight_schema(schema, root_schema, path, errors, seen):
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        errors.append("契约 {} 的子模式必须是 object 或 boolean".format(path))
        return
    identity = id(schema)
    if identity in seen:
        return
    seen.add(identity)
    for keyword in schema:
        if keyword not in SUPPORTED_SCHEMA_KEYWORDS:
            errors.append("契约 {} 含不支持的验证关键字 {}".format(path, keyword))
    if "$ref" in schema:
        reference = schema["$ref"]
        resolved, target = _resolve_local_ref(root_schema, reference)
        if not resolved:
            errors.append("契约 {} 含无法解析的本地 $ref: {}".format(path, reference))
        else:
            _preflight_schema(target, root_schema, path + ".$ref", errors, seen)
    if "type" in schema:
        expected = schema["type"]
        expected_types = expected if isinstance(expected, list) else [expected]
        if (not expected_types or not all(
                isinstance(item, str) and item in SCHEMA_TYPES for item in expected_types)):
            errors.append("契约 {} 的 type 无效".format(path))
    properties = schema.get("properties")
    if "properties" in schema:
        if not isinstance(properties, dict):
            errors.append("契约 {}.properties 必须是 object".format(path))
        else:
            for name, child in properties.items():
                _preflight_schema(child, root_schema, "{}.properties.{}".format(path, name), errors, seen)
    if "required" in schema:
        required = schema["required"]
        if not isinstance(required, list) or not all(isinstance(item, str) for item in required):
            errors.append("契约 {}.required 必须是 string array".format(path))
    if "additionalProperties" in schema and not isinstance(schema["additionalProperties"], (bool, dict)):
        errors.append("契约 {}.additionalProperties 必须是 schema".format(path))
    elif isinstance(schema.get("additionalProperties"), dict):
        _preflight_schema(schema["additionalProperties"], root_schema,
                          path + ".additionalProperties", errors, seen)
    if "items" in schema:
        if not isinstance(schema["items"], (bool, dict)):
            errors.append("契约 {}.items 必须是 schema".format(path))
        else:
            _preflight_schema(schema["items"], root_schema, path + ".items", errors, seen)
    if "enum" in schema and (not isinstance(schema["enum"], list) or not schema["enum"]):
        errors.append("契约 {}.enum 必须是非空 array".format(path))
    if "pattern" in schema:
        if not isinstance(schema["pattern"], str):
            errors.append("契约 {}.pattern 必须是 string".format(path))
        else:
            try:
                re.compile(schema["pattern"])
            except re.error as exc:
                errors.append("契约 {}.pattern 无效: {}".format(path, exc))
    for keyword in ("minLength", "maxLength", "minItems", "maxItems"):
        if keyword in schema and (not _is_int(schema[keyword]) or schema[keyword] < 0):
            errors.append("契约 {}.{} 必须是非负 integer".format(path, keyword))
    for keyword in ("minimum", "maximum"):
        if keyword in schema and (not isinstance(schema[keyword], (int, float))
                                  or isinstance(schema[keyword], bool)):
            errors.append("契约 {}.{} 必须是 number".format(path, keyword))
    for keyword in ("anyOf", "oneOf", "allOf"):
        if keyword not in schema:
            continue
        branches = schema[keyword]
        if not isinstance(branches, list) or not branches:
            errors.append("契约 {}.{} 必须是非空 schema array".format(path, keyword))
            continue
        for index, child in enumerate(branches):
            _preflight_schema(child, root_schema, "{}.{}[{}]".format(path, keyword, index), errors, seen)
    for keyword in DEFINITION_KEYWORDS:
        if keyword not in schema:
            continue
        definitions = schema[keyword]
        if not isinstance(definitions, dict):
            errors.append("契约 {}.{} 必须是 object".format(path, keyword))
            continue
        for name, child in definitions.items():
            _preflight_schema(child, root_schema, "{}.{}.{}".format(path, keyword, name), errors, seen)


def _strict_json_equal(value, candidate):
    """JSON Schema equality: numeric values may cross int/float, never bool."""
    if isinstance(value, bool) or isinstance(candidate, bool):
        return isinstance(value, bool) and isinstance(candidate, bool) and value == candidate
    if isinstance(value, (int, float)) and isinstance(candidate, (int, float)):
        return value == candidate
    if value is None or candidate is None:
        return value is None and candidate is None
    if isinstance(value, str) or isinstance(candidate, str):
        return isinstance(value, str) and isinstance(candidate, str) and value == candidate
    if isinstance(value, list) and isinstance(candidate, list):
        return len(value) == len(candidate) and all(
            _strict_json_equal(left, right) for left, right in zip(value, candidate)
        )
    if isinstance(value, dict) and isinstance(candidate, dict):
        return value.keys() == candidate.keys() and all(
            _strict_json_equal(value[key], candidate[key]) for key in value
        )
    return False


def _validate_schema(value, schema, path, errors, warnings):
    if not isinstance(schema, (dict, bool)):
        errors.append("契约 {} 必须是 JSON Schema object 或 boolean".format(path))
        return
    _preflight_schema(schema, schema, path, errors, set())
    _validate_schema_value(value, schema, schema, path, errors, warnings, set())


def _validate_schema_value(value, schema, root_schema, path, errors, warnings, active_refs):
    if schema is True:
        return
    if schema is False:
        errors.append("契约 false schema 拒绝 {}".format(path))
        return
    if not isinstance(schema, dict):
        return
    if "$ref" in schema:
        reference = schema["$ref"]
        resolved, target = _resolve_local_ref(root_schema, reference)
        if not resolved:
            errors.append("契约 {} 含无法解析的本地 $ref: {}".format(path, reference))
        else:
            key = (reference, path)
            if key not in active_refs:
                active_refs.add(key)
                _validate_schema_value(value, target, root_schema, path, errors, warnings, active_refs)
                active_refs.remove(key)
    if "type" in schema:
        expected = schema["type"]
        expected_types = expected if isinstance(expected, list) else [expected]
        known = [item for item in expected_types if isinstance(item, str) and item in SCHEMA_TYPES]
        if known and not any(_json_type_matches(value, item) for item in known):
            errors.append("契约类型错误 {}: 期望 {}，实际 {}".format(
                path, "/".join(known), type(value).__name__))
            return
    if "const" in schema and not _strict_json_equal(value, schema["const"]):
        errors.append("契约 const 不匹配 {}".format(path))
    if "enum" in schema and isinstance(schema["enum"], list):
        if not any(_strict_json_equal(value, candidate) for candidate in schema["enum"]):
            errors.append("契约 enum 不匹配 {}".format(path))
    if isinstance(value, str):
        if "pattern" in schema and isinstance(schema["pattern"], str):
            try:
                if re.search(schema["pattern"], value) is None:
                    errors.append("契约 pattern 不匹配 {}".format(path))
            except re.error:
                pass  # The preflight pass already reported the invalid contract.
        if "minLength" in schema and _is_int(schema["minLength"]) and len(value) < schema["minLength"]:
            errors.append("契约 minLength 不满足 {}".format(path))
        if "maxLength" in schema and _is_int(schema["maxLength"]) and len(value) > schema["maxLength"]:
            errors.append("契约 maxLength 不满足 {}".format(path))
    if isinstance(value, list):
        if "minItems" in schema and _is_int(schema["minItems"]) and len(value) < schema["minItems"]:
            errors.append("契约 minItems 不满足 {}".format(path))
        if "maxItems" in schema and _is_int(schema["maxItems"]) and len(value) > schema["maxItems"]:
            errors.append("契约 maxItems 不满足 {}".format(path))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and isinstance(schema["minimum"], (int, float)) \
                and not isinstance(schema["minimum"], bool) and value < schema["minimum"]:
            errors.append("契约 minimum 不满足 {}".format(path))
        if "maximum" in schema and isinstance(schema["maximum"], (int, float)) \
                and not isinstance(schema["maximum"], bool) and value > schema["maximum"]:
            errors.append("契约 maximum 不满足 {}".format(path))
    for keyword in ("anyOf", "oneOf"):
        branches = schema.get(keyword)
        if not isinstance(branches, list) or not branches:
            continue
        successes = 0
        successful_warnings = []
        for branch in branches:
            branch_errors = []
            branch_warnings = []
            _validate_schema_value(value, branch, root_schema, path, branch_errors,
                                   branch_warnings, active_refs.copy())
            if not branch_errors:
                successes += 1
                successful_warnings.extend(branch_warnings)
        if (keyword == "anyOf" and successes == 0) or (keyword == "oneOf" and successes != 1):
            errors.append("契约 {} 不匹配 {}（成功分支数 {}）".format(path, keyword, successes))
        else:
            warnings.extend(successful_warnings)
    branches = schema.get("allOf")
    if isinstance(branches, list):
        for branch in branches:
            _validate_schema_value(value, branch, root_schema, path, errors, warnings, active_refs.copy())
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            properties = {}
        required = schema.get("required", [])
        if isinstance(required, list):
            for name in required:
                if isinstance(name, str) and name not in value:
                    errors.append("契约缺失必需字段 {}.{}".format(path, name))
        additional = schema.get("additionalProperties")
        for name, item in value.items():
            child_path = "{}.{}".format(path, name)
            if name in properties:
                _validate_schema_value(item, properties[name], root_schema, child_path,
                                       errors, warnings, active_refs.copy())
            elif additional is False:
                errors.append("契约不允许额外字段 {}".format(child_path))
            elif isinstance(additional, (dict, bool)):
                _validate_schema_value(item, additional, root_schema, child_path,
                                       errors, warnings, active_refs.copy())
    if isinstance(value, list) and isinstance(schema.get("items"), (dict, bool)):
        for index, item in enumerate(value):
            _validate_schema_value(item, schema["items"], root_schema, "{}[{}]".format(path, index),
                                   errors, warnings, active_refs.copy())


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _normalized_with_map(text):
    """NFKC plus collapsed/stripped whitespace, retaining source offsets."""
    expanded = []
    for index, char in enumerate(text):
        for normalized_char in unicodedata.normalize("NFKC", char):
            expanded.append((normalized_char, index, index + 1))
    output = []
    offsets = []
    pending_space = None
    for char, start, end in expanded:
        if char.isspace():
            if output and pending_space is None:
                pending_space = [start, end]
            elif pending_space is not None:
                pending_space[1] = end
            continue
        if pending_space is not None:
            output.append(" ")
            offsets.append((pending_space[0], pending_space[1]))
            pending_space = None
        output.append(char)
        offsets.append((start, end))
    return "".join(output), offsets


def _match_quote(quote, page_text):
    exact = page_text.find(quote)
    if exact >= 0:
        return "exact", exact, exact + len(quote)
    normalized_text, offsets = _normalized_with_map(page_text)
    normalized_quote, _ = _normalized_with_map(quote)
    if normalized_quote:
        found = normalized_text.find(normalized_quote)
        if found >= 0:
            end_index = found + len(normalized_quote) - 1
            return "normalized_only", offsets[found][0], offsets[end_index][1]
    return "not_found", None, None


def _validate_string_array(value, prefix, field, errors):
    if not isinstance(value, list):
        errors.append("{} {} 必须是 array".format(prefix, field))
        return False
    for item in value:
        if not isinstance(item, str):
            errors.append("{} {} 的引用必须是字符串".format(prefix, field))
    return True


def _validate_nanopublication(document, corpus_pages, corpus_metadata, case_id, require_root,
                              errors, warnings, evidence_matches, label, coverage_requirement_ids=None):
    if not isinstance(document, dict):
        errors.append("{} 必须是 JSON object".format(label))
        return {"assertions": 0, "evidence": 0, "uncertainties": 0}
    if require_root:
        for key in ("schema_version", "case_id", "status", "status_detail", "task_answers",
                    "sources", "assertions", "evidence", "uncertainties", "conflicts",
                    "quality_checks", "change_records"):
            if key not in document:
                errors.append("{} 缺少 root 字段 {}".format(label, key))
        if document.get("schema_version") != SCHEMA_VERSION:
            errors.append("{} schema_version 必须等于 1.0".format(label))
        if document.get("case_id") != case_id:
            errors.append("{} case_id 与 case.json 不一致".format(label))
        for key in ("task_answers", "sources", "assertions", "evidence", "uncertainties",
                    "conflicts", "quality_checks", "change_records"):
            if key in document and not isinstance(document[key], list):
                errors.append("{} {} 必须是 array".format(label, key))
        detail = document.get("status_detail")
        if not isinstance(detail, dict):
            errors.append("{} status_detail 必须是 object".format(label))
        else:
            for key in ("reason", "read_scope", "completed_requirement_ids",
                        "incomplete_requirement_ids", "manual_handoff"):
                if key not in detail:
                    errors.append("{} status_detail 缺少字段 {}".format(label, key))
            for key in ("reason", "read_scope", "manual_handoff"):
                if key in detail and not isinstance(detail[key], str):
                    errors.append("{} status_detail.{} 必须是 string".format(label, key))
            for key in ("completed_requirement_ids", "incomplete_requirement_ids"):
                if key in detail:
                    _validate_string_array(detail[key], label + ".status_detail", key, errors)
        if document.get("status") not in {
                "success", "partial", "unable_to_determine", "refused", "failed"}:
            errors.append("{} status 必须是 success/partial/unable_to_determine/refused/failed".format(label))

    declared_source_ids = set()
    sources = document.get("sources")
    if isinstance(sources, list):
        for index, source in enumerate(sources):
            prefix = "{}.sources[{}]".format(label, index)
            if not isinstance(source, dict):
                errors.append("{} 必须是 object".format(prefix))
                continue
            for key in ("source_id", "path", "sha256", "bytes", "media_type", "extraction",
                        "title", "authors", "year", "version", "metadata_gaps", "read_scope"):
                if key not in source:
                    errors.append("{} 缺少字段 {}".format(prefix, key))
            source_id = source.get("source_id")
            if not isinstance(source_id, str) or not source_id:
                errors.append("{} source_id 必须是非空字符串".format(prefix))
            elif source_id in declared_source_ids:
                errors.append("{} 重复 source_id {}".format(prefix, source_id))
            else:
                declared_source_ids.add(source_id)
                actual_source = corpus_metadata.get(source_id)
                if actual_source is None:
                    errors.append("{} source_id 不存在于 corpus: {}".format(prefix, source_id))
                else:
                    for key in ("path", "sha256", "bytes", "extraction"):
                        if source.get(key) != actual_source.get(key):
                            errors.append("{} {} 与 corpus 不一致".format(prefix, key))
            for key in ("path", "sha256", "media_type", "read_scope"):
                if key in source and not isinstance(source[key], str):
                    errors.append("{} {} 必须是 string".format(prefix, key))
            if "bytes" in source and (not _is_int(source["bytes"]) or source["bytes"] < 0):
                errors.append("{} bytes 必须是非负 integer".format(prefix))
            for key in ("title", "year", "version"):
                if key in source and source[key] is not None and not isinstance(source[key], str):
                    errors.append("{} {} 必须是 string/null".format(prefix, key))
            for key in ("authors", "metadata_gaps"):
                if key in source:
                    _validate_string_array(source[key], prefix, key, errors)
            if "extraction" in source and not isinstance(source["extraction"], dict):
                errors.append("{} extraction 必须是 object".format(prefix))

    assertions = document.get("assertions", [])
    evidence = document.get("evidence", [])
    uncertainties = document.get("uncertainties", [])
    conflicts = document.get("conflicts", [])
    assertions = assertions if isinstance(assertions, list) else []
    evidence = evidence if isinstance(evidence, list) else []
    uncertainties = uncertainties if isinstance(uncertainties, list) else []
    conflicts = conflicts if isinstance(conflicts, list) else []

    evidence_by_id = {}
    seen_ids = set()
    for index, item in enumerate(evidence):
        prefix = "{}.evidence[{}]".format(label, index)
        if not isinstance(item, dict):
            errors.append("{} 必须是 object".format(prefix))
            continue
        for key in ("evidence_id", "source_id", "quote", "support", "locator",
                    "evidence_type", "rationale", "extraction_method"):
            if key not in item:
                errors.append("{} 缺少字段 {}".format(prefix, key))
        evidence_id = item.get("evidence_id")
        if not isinstance(evidence_id, str) or not evidence_id:
            errors.append("{} evidence_id 必须是非空字符串".format(prefix))
            evidence_id = None
        elif evidence_id in seen_ids:
            errors.append("{} 重复 ID {}".format(prefix, evidence_id))
        else:
            seen_ids.add(evidence_id)
            evidence_by_id[evidence_id] = item
        source_id = item.get("source_id")
        pages = corpus_pages.get(source_id) if isinstance(source_id, str) else None
        if pages is None:
            errors.append("{} 引用无法解析的 source_id {}".format(prefix, source_id))
        if source_id not in declared_source_ids:
            errors.append("{} source_id 未在本结果 sources 中登记: {}".format(prefix, source_id))
        locator = item.get("locator")
        page_number = locator.get("page") if isinstance(locator, dict) else None
        if not isinstance(locator, dict) or "page" not in locator:
            errors.append("{} 缺少 locator.page".format(prefix))
        elif not _is_int(page_number) or page_number < 1:
            errors.append("{} locator.page 必须是正整数".format(prefix))
        page_text = None
        if pages is not None and _is_int(page_number):
            page_text = pages.get(page_number)
            if page_text is None:
                errors.append("{} 页码无效: source {} page {}".format(prefix, source_id, page_number))
        support = item.get("support")
        if support not in SUPPORT_VALUES:
            errors.append("{} support 必须为 direct/indirect/contradicts/unsupported".format(prefix))
        if item.get("evidence_type") not in EVIDENCE_TYPES:
            errors.append("{} evidence_type 无效".format(prefix))
        quote = item.get("quote")
        if not isinstance(quote, str) or not quote:
            errors.append("{} quote 必须是非空字符串".format(prefix))
        for key in ("rationale", "extraction_method"):
            if not isinstance(item.get(key), str) or not item.get(key, "").strip():
                errors.append("{} {} 必须是非空字符串".format(prefix, key))
        match = {
            "evidence_id": evidence_id if evidence_id is not None else "evidence[{}]".format(index),
            "source_id": source_id, "page": page_number,
            "status": "not_found", "char_start": None, "char_end": None,
        }
        if isinstance(quote, str) and quote and page_text is not None:
            match["status"], match["char_start"], match["char_end"] = _match_quote(quote, page_text)
            if match["status"] == "normalized_only":
                warnings.append("{} quote 仅在 NFKC+空白归一化后匹配".format(prefix))
            elif match["status"] == "not_found":
                errors.append("{} quote 未在指定 source/page 原文中找到".format(prefix))
        evidence_matches.append(match)

    assertion_ids = set()
    assertion_by_id = {}
    for index, assertion in enumerate(assertions):
        prefix = "{}.assertions[{}]".format(label, index)
        if not isinstance(assertion, dict):
            errors.append("{} 必须是 object".format(prefix))
            continue
        for key in ("assertion_id", "statement", "subject", "predicate", "predicate_surface",
                    "object", "qualifiers", "polarity", "modality", "claim_role",
                    "evidence_origin", "status", "evidence_ids", "evidence_composition", "confidence"):
            if key not in assertion:
                errors.append("{} 缺少字段 {}".format(prefix, key))
        assertion_id = assertion.get("assertion_id")
        if not isinstance(assertion_id, str) or not assertion_id:
            errors.append("{} assertion_id 必须是非空字符串".format(prefix))
            assertion_id = None
        elif assertion_id in assertion_ids or assertion_id in seen_ids:
            errors.append("{} 重复 ID {}".format(prefix, assertion_id))
        else:
            assertion_ids.add(assertion_id)
            assertion_by_id[assertion_id] = assertion
        if not isinstance(assertion.get("statement"), str) or not assertion.get("statement", "").strip():
            errors.append("{} statement 必须是非空字符串".format(prefix))
        predicate = assertion.get("predicate")
        if not isinstance(predicate, str):
            errors.append("{} predicate 必须是字符串".format(prefix))
        elif predicate not in PREDICATES:
            errors.append("{} predicate 不在 schema.md 受控词表中: {}；请使用 other 并保留 predicate_surface".format(
                prefix, predicate))
        elif predicate == "other":
            warnings.append("{} predicate 为 other，需要人工明确语义".format(prefix))
        if assertion.get("predicate_surface") is not None and not isinstance(assertion.get("predicate_surface"), str):
            errors.append("{} predicate_surface 必须是 string/null".format(prefix))
        enum_fields = (
            ("polarity", POLARITY_VALUES), ("modality", MODALITY_VALUES),
            ("claim_role", CLAIM_ROLE_VALUES), ("evidence_origin", EVIDENCE_ORIGIN_VALUES),
        )
        for field, allowed in enum_fields:
            if assertion.get(field) not in allowed:
                errors.append("{} {} 必须为 {}".format(prefix, field, "/".join(sorted(allowed))))
        assertion_status = assertion.get("status")
        if assertion_status not in {"supported", "unsupported", "contradicted", "uncertain"}:
            errors.append("{} status 必须为 supported/unsupported/contradicted/uncertain".format(prefix))
        composition = assertion.get("evidence_composition")
        if composition not in {"single", "all_required", "alternatives", "conflicting", "none"}:
            errors.append("{} evidence_composition 无效".format(prefix))
        if not isinstance(assertion.get("qualifiers"), dict):
            errors.append("{} qualifiers 必须是 object".format(prefix))
        for slot in ("subject", "object"):
            slot_value = assertion.get(slot)
            if isinstance(slot_value, str):
                if not slot_value.strip():
                    errors.append("{} {} 字符串不能为空".format(prefix, slot))
            elif isinstance(slot_value, dict):
                if not slot_value:
                    errors.append("{} {} object 不能为空".format(prefix, slot))
            else:
                errors.append("{} {} 必须是非空字符串或 object".format(prefix, slot))
        confidence = assertion.get("confidence")
        if not isinstance(confidence, dict):
            errors.append("{} confidence 必须是 object".format(prefix))
        else:
            if confidence.get("level") not in CONFIDENCE_VALUES:
                errors.append("{} confidence.level 必须为 high/medium/low/unknown".format(prefix))
            if not isinstance(confidence.get("rationale"), str) or not confidence.get("rationale", "").strip():
                errors.append("{} 缺少 confidence.rationale".format(prefix))
        evidence_ids = assertion.get("evidence_ids")
        ids_are_array = _validate_string_array(evidence_ids, prefix, "evidence_ids", errors)
        if ids_are_array:
            distinct_evidence_ids = set(evidence_ids) if all(
                isinstance(item, str) for item in evidence_ids) else set()
            if len(distinct_evidence_ids) != len(evidence_ids):
                errors.append("{} evidence_ids 含重复引用".format(prefix))
            if composition == "single" and len(evidence_ids) != 1:
                errors.append("{} single 必须恰好引用 1 条 evidence".format(prefix))
            if composition in {"all_required", "alternatives", "conflicting"} and len(distinct_evidence_ids) < 2:
                errors.append("{} {} 必须至少引用 2 条不同 evidence".format(prefix, composition))
            if assertion_status in {"supported", "contradicted"} and not evidence_ids:
                errors.append("{} 为 {}，必须有对应 evidence_ids".format(prefix, assertion_status))
        if composition == "none":
            if assertion_status not in {"unsupported", "uncertain"}:
                errors.append("{} none 只能用于 unsupported/uncertain；{} 不允许 none".format(
                    prefix, assertion_status))
        elif assertion_status == "unsupported":
            errors.append("{} unsupported 断言的 evidence_composition 必须为 none".format(prefix))
        if composition == "conflicting" and assertion_status != "uncertain":
            errors.append("{} conflicting 证据组合仅可用于 uncertain 断言".format(prefix))
        for evidence_id in evidence_ids if ids_are_array else []:
            if not isinstance(evidence_id, str):
                continue
            referenced = evidence_by_id.get(evidence_id)
            if referenced is None:
                errors.append("{} 引用无法解析的 evidence_id {}".format(prefix, evidence_id))
                continue
            support = referenced.get("support")
            compatible = (
                (assertion_status == "supported" and support in {"direct", "indirect"})
                or (assertion_status == "contradicted" and support == "contradicts")
                or (assertion_status == "unsupported" and support == "unsupported")
                or (assertion_status == "uncertain" and support in SUPPORT_VALUES)
            )
            if composition == "none":
                compatible = support == "unsupported"
            if not compatible:
                errors.append("{} 状态/组合 {}:{} 与 evidence {} 的 support={} 不兼容".format(
                    prefix, assertion_status, composition, evidence_id, support))
        if "merged_from" in assertion:
            _validate_string_array(assertion["merged_from"], prefix, "merged_from", errors)
        if "derivation" in assertion:
            derivation = assertion["derivation"]
            if derivation is not None and not isinstance(derivation, dict):
                errors.append("{} derivation 必须是 object/null".format(prefix))
            elif isinstance(derivation, dict) and "input_evidence_ids" in derivation:
                input_ids = derivation["input_evidence_ids"]
                if _validate_string_array(input_ids, prefix + ".derivation", "input_evidence_ids", errors):
                    for evidence_id in input_ids:
                        if evidence_id not in evidence_by_id:
                            errors.append("{} derivation 引用无法解析的 evidence_id {}".format(prefix, evidence_id))

    answers = document.get("task_answers", [])
    answers = answers if isinstance(answers, list) else []
    requirement_ids = set(coverage_requirement_ids or ())
    detail = document.get("status_detail")
    if isinstance(detail, dict):
        for field in ("completed_requirement_ids", "incomplete_requirement_ids"):
            values = detail.get(field)
            if isinstance(values, list):
                requirement_ids.update(item for item in values if isinstance(item, str) and item)
    for answer in answers:
        if not isinstance(answer, dict):
            continue
        requirement_id = answer.get("requirement_id")
        if isinstance(requirement_id, str) and requirement_id:
            requirement_ids.add(requirement_id)

    uncertainty_ids = set()
    for index, uncertainty in enumerate(uncertainties):
        prefix = "{}.uncertainties[{}]".format(label, index)
        if not isinstance(uncertainty, dict):
            errors.append("{} 必须是 object".format(prefix))
            continue
        uncertainty_id = uncertainty.get("uncertainty_id")
        if not isinstance(uncertainty_id, str) or not uncertainty_id:
            errors.append("{} uncertainty_id 必须是非空字符串".format(prefix))
        elif uncertainty_id in uncertainty_ids:
            errors.append("{} 重复 uncertainty_id {}".format(prefix, uncertainty_id))
        else:
            uncertainty_ids.add(uncertainty_id)
        if uncertainty.get("kind") not in UNCERTAINTY_KINDS:
            errors.append("{} kind 不在 schema.md 不确定性词表中".format(prefix))
        if not isinstance(uncertainty.get("description"), str) or not uncertainty.get("description", "").strip():
            errors.append("{} description 必须是非空字符串".format(prefix))
        for field in ("affected_requirement_ids", "assertion_ids", "evidence_ids"):
            if field not in uncertainty:
                continue
            values = uncertainty[field]
            if not _validate_string_array(values, prefix, field, errors):
                continue
            registry = (assertion_by_id if field == "assertion_ids" else
                        evidence_by_id if field == "evidence_ids" else requirement_ids)
            if registry is not None:
                for reference in values:
                    if reference not in registry:
                        errors.append("{} 引用无法解析的 {} {}".format(prefix, field[:-1], reference))

    conflict_by_id = {}
    for index, conflict in enumerate(conflicts):
        prefix = "{}.conflicts[{}]".format(label, index)
        if not isinstance(conflict, dict):
            errors.append("{} 必须是 object".format(prefix))
            continue
        for field in ("conflict_id", "description", "assertion_ids", "evidence_ids",
                      "resolution_status", "resolution_reason"):
            if field not in conflict:
                errors.append("{} 缺少字段 {}".format(prefix, field))
        conflict_id = conflict.get("conflict_id")
        if not isinstance(conflict_id, str) or not conflict_id:
            errors.append("{} conflict_id 必须是非空字符串".format(prefix))
        elif conflict_id in conflict_by_id:
            errors.append("{} 重复 conflict_id {}".format(prefix, conflict_id))
        else:
            conflict_by_id[conflict_id] = conflict
        if not isinstance(conflict.get("description"), str) or not conflict.get("description", "").strip():
            errors.append("{} description 必须是非空字符串".format(prefix))
        if not isinstance(conflict.get("resolution_reason"), str):
            errors.append("{} resolution_reason 必须是 string".format(prefix))
        if conflict.get("resolution_status") not in {"unresolved", "resolved_by_source", "not_applicable"}:
            errors.append("{} resolution_status 无效".format(prefix))
        for field, minimum in (("assertion_ids", 2), ("evidence_ids", 2)):
            values = conflict.get(field)
            if (isinstance(values, list) and all(isinstance(item, str) for item in values)
                    and len(set(values)) < minimum):
                errors.append("{} {} 必须包含至少 {} 个不同 ID".format(prefix, field, minimum))
        for field, registry in (("assertion_ids", assertion_by_id), ("evidence_ids", evidence_by_id)):
            values = conflict.get(field)
            if _validate_string_array(values, prefix, field, errors):
                for reference in values:
                    if reference not in registry:
                        errors.append("{} 引用无法解析的 {} {}".format(prefix, field[:-1], reference))

    for assertion_id, assertion in assertion_by_id.items():
        if assertion.get("evidence_composition") != "conflicting":
            continue
        evidence_ids = assertion.get("evidence_ids", [])
        required_evidence = {item for item in evidence_ids if isinstance(item, str)} \
            if isinstance(evidence_ids, list) else set()
        linked = False
        for conflict in conflict_by_id.values():
            conflict_assertions = conflict.get("assertion_ids", [])
            conflict_evidence = conflict.get("evidence_ids", [])
            if (isinstance(conflict_assertions, list) and assertion_id in conflict_assertions
                    and isinstance(conflict_evidence, list)
                    and required_evidence.issubset(set(item for item in conflict_evidence
                                                     if isinstance(item, str)))):
                linked = True
                break
        if not linked:
            errors.append("{}.assertions[{}] conflicting 必须有 conflicts 记录链接该断言及全部相关 evidence".format(
                label, assertion_id))

    answer_ids = set()
    for index, answer in enumerate(answers):
        prefix = "{}.task_answers[{}]".format(label, index)
        if not isinstance(answer, dict):
            errors.append("{} 必须是 object".format(prefix))
            continue
        for key in ("answer_id", "requirement_id", "question", "answer", "status",
                    "assertion_ids", "evidence_ids", "uncertainty_ids"):
            if key not in answer:
                errors.append("{} 缺少字段 {}".format(prefix, key))
        answer_id = answer.get("answer_id")
        if not isinstance(answer.get("requirement_id"), str) or not answer.get("requirement_id"):
            errors.append("{} requirement_id 必须是非空字符串".format(prefix))
        if not isinstance(answer_id, str) or not answer_id:
            errors.append("{} answer_id 必须是非空字符串".format(prefix))
        elif answer_id in answer_ids:
            errors.append("{} 重复 answer_id {}".format(prefix, answer_id))
        else:
            answer_ids.add(answer_id)
        if answer.get("status") not in {
                "answered", "partially_answered", "not_reported", "unable_to_determine",
                "conflicted", "refused"}:
            errors.append("{} 回答 status 无效".format(prefix))
        for field, registry in (("assertion_ids", assertion_by_id), ("evidence_ids", evidence_by_id),
                                ("uncertainty_ids", {item: True for item in uncertainty_ids})):
            values = answer.get(field)
            if _validate_string_array(values, prefix, field, errors):
                for reference in values:
                    if reference not in registry:
                        errors.append("{} 引用无法解析的 {} {}".format(prefix, field[:-1], reference))
    detail = document.get("status_detail")
    if isinstance(detail, dict):
        for field in ("completed_requirement_ids", "incomplete_requirement_ids"):
            values = detail.get(field)
            if isinstance(values, list):
                for reference in values:
                    if isinstance(reference, str) and reference not in requirement_ids:
                        errors.append("{} status_detail.{} 引用未在 task_answers 登记的 requirement {}".format(
                            label, field, reference))
    return {
        "assertions": len(assertions), "evidence": len(evidence), "uncertainties": len(uncertainties),
    }


def _corpus_page_map(corpus, errors, warnings=None):
    pages_by_source = {}
    if not isinstance(corpus, dict) or not isinstance(corpus.get("sources"), list):
        errors.append("corpus 必须包含 sources array")
        return pages_by_source
    for index, source in enumerate(corpus["sources"]):
        if not isinstance(source, dict) or not isinstance(source.get("source_id"), str):
            errors.append("corpus.sources[{}] 缺少 source_id".format(index))
            continue
        source_id = source["source_id"]
        if source_id in pages_by_source:
            errors.append("corpus 重复 source_id {}".format(source_id))
            continue
        pages = {}
        extraction = source.get("extraction", {})
        if not isinstance(extraction, dict):
            errors.append("corpus source {} extraction 必须是 object".format(source_id))
            extraction = {}
        status = extraction.get("status")
        if status in {"ok", "ok_with_warnings"}:
            raw_pages = source.get("pages")
            if not isinstance(raw_pages, list):
                errors.append("corpus source {} 成功提取但缺少 pages".format(source_id))
                raw_pages = []
            for page in raw_pages:
                if isinstance(page, dict) and _is_int(page.get("page")) and isinstance(page.get("text"), str):
                    pages[page["page"]] = page["text"]
        if status == "ok_with_warnings" and warnings is not None:
            raw_warnings = extraction.get("warnings", [])
            if isinstance(raw_warnings, list):
                for message in raw_warnings:
                    warnings.append("corpus source {} 页级警告: {}".format(source_id, message))
            blank_pages = extraction.get("blank_pages", [])
            if isinstance(blank_pages, list) and blank_pages:
                warnings.append("corpus source {} blank_pages: {}".format(source_id, blank_pages))
        pages_by_source[source_id] = pages
    return pages_by_source


def _markdown_cell(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value.replace("|", "\\|").replace("\r\n", "<br>").replace("\r", "<br>").replace("\n", "<br>")


def _related_uncertainties(assertion_id, uncertainties):
    related = []
    for uncertainty in uncertainties:
        if not isinstance(uncertainty, dict):
            continue
        ids = uncertainty.get("assertion_ids", [])
        if not isinstance(ids, list):
            ids = []
        if uncertainty.get("assertion_id") == assertion_id or assertion_id in ids:
            related.append(uncertainty.get("description", uncertainty.get("statement", uncertainty)))
    return related


def _write_review(path, document):
    assertions = document.get("assertions", []) if isinstance(document, dict) else []
    evidence = document.get("evidence", []) if isinstance(document, dict) else []
    uncertainties = document.get("uncertainties", []) if isinstance(document, dict) else []
    assertions = assertions if isinstance(assertions, list) else []
    evidence = evidence if isinstance(evidence, list) else []
    uncertainties = uncertainties if isinstance(uncertainties, list) else []
    evidence_by_id = {
        item.get("evidence_id"): item for item in evidence
        if isinstance(item, dict) and isinstance(item.get("evidence_id"), str)
    }
    lines = [
        "# Nanopublication 审阅表", "",
        "> 仅整理真实结果与原文引文；不代表科学语义已经获得验证。", "",
        "| assertion_id | statement | predicate | confidence | source | page | support | quote | uncertainties |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for assertion in assertions:
        if not isinstance(assertion, dict):
            continue
        assertion_id = assertion.get("assertion_id")
        confidence = assertion.get("confidence", {})
        level = confidence.get("level", "") if isinstance(confidence, dict) else ""
        related = _related_uncertainties(assertion_id, uncertainties)
        ids = assertion.get("evidence_ids", [])
        if not isinstance(ids, list) or not ids:
            ids = [None]
        for evidence_id in ids:
            item = evidence_by_id.get(evidence_id, {})
            locator = item.get("locator", {}) if isinstance(item, dict) else {}
            page = locator.get("page", "") if isinstance(locator, dict) else ""
            row = [
                assertion_id, assertion.get("statement"), assertion.get("predicate"), level,
                item.get("source_id") if item else "", page,
                item.get("support") if item else "", item.get("quote") if item else "", related,
            ]
            lines.append("| " + " | ".join(_markdown_cell(value) for value in row) + " |")
    if uncertainties:
        lines.extend(["", "## Uncertainties", ""])
        for uncertainty in uncertainties:
            lines.append("- " + _markdown_cell(uncertainty))
    try:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OperationalError("无法写入 review: {} ({})".format(path, exc))


def _embedded_nanopublication(result):
    if isinstance(result.get("nanopublication"), dict) and any(
            key in result["nanopublication"] for key in ("assertions", "evidence", "sources")):
        return result["nanopublication"], "result.nanopublication"
    if any(key in result for key in ("assertions", "evidence", "sources")):
        return result, "result"
    return None, None


def _safe_source_path(input_dir, raw_path):
    if not isinstance(raw_path, str) or not raw_path:
        raise ValueError("source.path 必须是非空相对路径")
    relative = Path(raw_path)
    if relative.is_absolute() or relative.drive or relative.anchor or ".." in relative.parts:
        raise ValueError("source.path 必须是无法逃逸输入目录的相对路径: {}".format(raw_path))
    current = input_dir
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("拒绝符号链接 source.path: {}".format(raw_path))
    candidate = input_dir / relative
    resolved = candidate.resolve()
    try:
        resolved.relative_to(input_dir)
    except ValueError:
        raise ValueError("source.path 逃逸输入目录: {}".format(raw_path))
    if resolved.is_symlink() or candidate.is_symlink():
        raise ValueError("拒绝符号链接 source.path: {}".format(raw_path))
    if not candidate.is_file():
        raise ValueError("source.path 不是可读实际文件: {}".format(raw_path))
    return candidate


def validate(args):
    case = _load_json(args.case, "case")
    corpus = _load_json(args.corpus, "corpus")
    result = _load_json(args.result, "result")
    sidecar = _load_json(args.sidecar, "sidecar") if args.sidecar else None
    if not isinstance(case, dict):
        raise OperationalError("case 必须是 JSON object")
    if not isinstance(result, dict):
        raise OperationalError("result 必须是 JSON object")
    if not isinstance(corpus, dict) or not isinstance(corpus.get("sources"), list):
        raise OperationalError("corpus 必须是含 sources array 的 JSON object")
    case_id = case.get("case_id")
    errors = []
    warnings = []
    evidence_matches = []
    coverage_requirement_ids = set()
    if getattr(args, "coverage", None):
        coverage = _load_json(args.coverage, "coverage")
        requirements = coverage.get("requirements") if isinstance(coverage, dict) else coverage
        if not isinstance(requirements, list):
            raise OperationalError("coverage 必须是 array 或含 requirements array 的 object")
        if isinstance(coverage, dict) and coverage.get("case_id") != case_id:
            errors.append("coverage.case_id 与 case.json 不一致")
        for index, requirement in enumerate(requirements):
            if not isinstance(requirement, dict):
                errors.append("coverage.requirements[{}] 必须是 object".format(index))
                continue
            requirement_id = requirement.get("requirement_id")
            if not isinstance(requirement_id, str) or not requirement_id:
                errors.append("coverage.requirements[{}] requirement_id 必须是非空字符串".format(index))
            elif requirement_id in coverage_requirement_ids:
                errors.append("coverage 重复 requirement_id {}".format(requirement_id))
            else:
                coverage_requirement_ids.add(requirement_id)
    if result.get("case_id") != case_id:
        errors.append("result.case_id 与 case.json 不一致")
    if not isinstance(corpus, dict) or corpus.get("case_id") != case_id:
        errors.append("corpus.case_id 与 case.json 不一致")
    corpus_pages = _corpus_page_map(corpus, errors, warnings)
    corpus_metadata = {
        source.get("source_id"): source for source in corpus.get("sources", [])
        if isinstance(source, dict) and isinstance(source.get("source_id"), str)
    } if isinstance(corpus, dict) and isinstance(corpus.get("sources"), list) else {}

    actual_files_verified = 0
    input_dir_provided = bool(getattr(args, "input_dir", None))
    if input_dir_provided:
        input_dir = Path(args.input_dir).resolve()
        if not input_dir.is_dir():
            errors.append("--input-dir 不存在或不是目录: {}".format(input_dir))
        else:
            for source in corpus.get("sources", []):
                if not isinstance(source, dict):
                    continue
                source_id = source.get("source_id", "(unknown)")
                try:
                    actual_path = _safe_source_path(input_dir, source.get("path"))
                    raw = actual_path.read_bytes()
                except (OSError, ValueError) as exc:
                    errors.append("实际文件核验失败 source {}: {}".format(source_id, _short_error(exc)))
                    continue
                actual_digest = _sha256(raw)
                if actual_digest != source.get("sha256"):
                    errors.append("实际文件 SHA-256 与 corpus 不一致 source {}".format(source_id))
                if len(raw) != source.get("bytes"):
                    errors.append("实际文件 bytes 与 corpus 不一致 source {}".format(source_id))
                if actual_digest == source.get("sha256") and len(raw) == source.get("bytes"):
                    actual_files_verified += 1
    else:
        warnings.append("未提供 --input-dir；来源仅对照 corpus 登记值，未重读实际文件或重新计算哈希")

    contract = case.get("output_contract")
    contract_errors = []
    contract_warnings = []
    recognized = _looks_like_schema(contract)
    if recognized:
        _validate_schema(result, contract, "$", contract_errors, contract_warnings)
    else:
        contract_warnings.append("未识别的契约形式，需要 Agent 逐字段人工核对")
    errors.extend(contract_errors)
    warnings.extend(contract_warnings)

    stats = {
        "sources": len(corpus_pages), "assertions": 0, "evidence": 0, "uncertainties": 0,
        "actual_files_verified": actual_files_verified,
        "coverage_requirements": len(coverage_requirement_ids),
    }
    embedded, embedded_label = _embedded_nanopublication(result)
    review_document = None
    if sidecar is not None:
        review_document = sidecar
        counts = _validate_nanopublication(
            sidecar, corpus_pages, corpus_metadata, case_id, True,
            errors, warnings, evidence_matches, "sidecar", coverage_requirement_ids)
        stats.update(counts)
    if embedded is not None:
        counts = _validate_nanopublication(
            embedded, corpus_pages, corpus_metadata, case_id, True,
            errors, warnings, evidence_matches, embedded_label, coverage_requirement_ids)
        if sidecar is None:
            review_document = embedded
            stats.update(counts)
        else:
            for field in ("schema_version", "case_id", "status", "status_detail", "task_answers",
                          "sources", "assertions", "evidence", "uncertainties", "conflicts",
                          "quality_checks", "change_records", "artifacts"):
                if field in sidecar and field in embedded and sidecar[field] != embedded[field]:
                    errors.append("sidecar 与 {} 的共同字段 {} 不一致".format(embedded_label, field))
    if args.review:
        _write_review(args.review, review_document or {})

    stats.update({
        "errors": len(errors), "warnings": len(warnings),
        "evidence_exact": sum(item["status"] == "exact" for item in evidence_matches),
        "evidence_normalized_only": sum(item["status"] == "normalized_only" for item in evidence_matches),
        "evidence_not_found": sum(item["status"] == "not_found" for item in evidence_matches),
    })
    if input_dir_provided:
        trust_note = "已按 --input-dir 对可安全解析的 corpus 来源重读并核对 SHA-256/bytes；拒绝路径逃逸与符号链接。"
    else:
        trust_note = "未提供 --input-dir，哈希与字节数只对照 corpus，未独立验证实际文件。"
    report = {
        "valid": not errors, "errors": errors, "warnings": warnings, "stats": stats,
        "actual_files_verified": actual_files_verified,
        "contract_checks": {
            "recognized": recognized, "errors": contract_errors, "warnings": contract_warnings,
        },
        "evidence_matches": evidence_matches,
        "scope_note": (
            "valid 仅表示本次结构、契约与引文原文检查无错误；不能据此判定科学语义、结论或证据充分性成立。"
            + trust_note
        ),
    }
    _write_json(args.report, report)
    return (1 if errors else 0), {
        "command": "validate", "valid": not errors,
        "errors": len(errors), "warnings": len(warnings),
    }


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    ingest_parser = subparsers.add_parser("ingest", help="摄取本地材料并生成 corpus")
    ingest_parser.add_argument("--input-dir", required=True)
    ingest_parser.add_argument("--work-dir", required=True)
    validate_parser = subparsers.add_parser("validate", help="校验结果、证据和契约")
    validate_parser.add_argument("--case", required=True)
    validate_parser.add_argument("--corpus", required=True)
    validate_parser.add_argument("--result", required=True)
    validate_parser.add_argument("--report", required=True)
    validate_parser.add_argument("--sidecar")
    validate_parser.add_argument("--review")
    validate_parser.add_argument("--input-dir")
    validate_parser.add_argument("--coverage")
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "ingest":
            code, summary = ingest(args)
        elif args.command == "validate":
            code, summary = validate(args)
        else:
            raise OperationalError("未知子命令")
    except OperationalError as exc:
        code = 2
        summary = {"command": args.command, "status": "operational_error", "error": str(exc)}
    except (OSError, ValueError, TypeError) as exc:
        code = 2
        summary = {
            "command": args.command, "status": "operational_error",
            "error": "操作失败: {}".format(_short_error(exc)),
        }
    print(json.dumps(summary, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
