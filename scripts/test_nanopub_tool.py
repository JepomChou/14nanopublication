"""Unit tests for nanopub_tool; every fixture is temporary and synthetic."""

import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import uuid

SCRIPT_DIR = Path(__file__).resolve().parent
TOOL_PATH = SCRIPT_DIR / "nanopub_tool.py"
ASSET_PATH = SCRIPT_DIR.parent / "assets" / "synthetic-examples.txt"
sys.path.insert(0, str(SCRIPT_DIR))
import nanopub_tool as tool


class NanopubToolTests(unittest.TestCase):
    def setUp(self):
        temporary_root = Path(os.environ.get("NANOPUB_TEST_TMPDIR") or tempfile.gettempdir())
        self.root = temporary_root / ("synthetic-nanopub-test-" + uuid.uuid4().hex)
        self.root.mkdir()
        self.case = {
            "case_id": "synthetic-case",
            "synthetic": True,
            "output_contract": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "answer": {"type": "string"},
                    "synthetic": {"type": "boolean"},
                },
                "required": ["case_id", "answer", "synthetic"],
                "additionalProperties": False,
            },
        }
        self.result = {
            "case_id": "synthetic-case",
            "answer": "synthetic answer",
            "synthetic": True,
        }
        self.text = "Synthetic paper text: Alpha | beta on page one.\n"
        raw = self.text.encode("utf-8")
        extraction = {"status": "ok", "method": "utf-8", "error": None}
        self.corpus = {
            "schema_version": "1.0",
            "case_id": "synthetic-case",
            "synthetic": True,
            "sources": [{
                "source_id": "src_synthetic",
                "path": "synthetic.txt",
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
                "media_type": "text/plain",
                "extraction": copy.deepcopy(extraction),
                "pages": [{"page": 1, "text": self.text}],
            }],
        }
        self.sidecar = {
            "schema_version": "1.0",
            "case_id": "synthetic-case",
            "status": "success",
            "status_detail": {
                "reason": "synthetic test",
                "read_scope": "full_text",
                "completed_requirement_ids": ["r1"],
                "incomplete_requirement_ids": [],
                "manual_handoff": "",
            },
            "synthetic": True,
            "task_answers": [{
                "answer_id": "q1",
                "requirement_id": "r1",
                "question": "synthetic question",
                "answer": "synthetic answer",
                "status": "answered",
                "assertion_ids": ["a1"],
                "evidence_ids": ["e1"],
                "uncertainty_ids": [],
            }],
            "sources": [{
                "source_id": "src_synthetic",
                "path": "synthetic.txt",
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
                "media_type": "text/plain",
                "extraction": copy.deepcopy(extraction),
                "title": "Synthetic paper",
                "authors": [],
                "year": None,
                "version": None,
                "metadata_gaps": ["authors", "year", "version"],
                "read_scope": "full_text",
            }],
            "assertions": [{
                "assertion_id": "a1",
                "statement": "Synthetic assertion",
                "subject": "synthetic subject",
                "predicate": "has_property",
                "predicate_surface": "synthetic relation",
                "object": "synthetic object",
                "qualifiers": {},
                "polarity": "positive",
                "modality": "observed",
                "claim_role": "result",
                "evidence_origin": "current_study",
                "status": "supported",
                "confidence": {"level": "low", "rationale": "synthetic test"},
                "evidence_ids": ["e1"],
                "evidence_composition": "single",
            }],
            "evidence": [{
                "evidence_id": "e1",
                "source_id": "src_synthetic",
                "quote": "Alpha | beta",
                "support": "direct",
                "evidence_type": "prose",
                "rationale": "synthetic direct quotation",
                "extraction_method": "utf-8",
                "locator": {"page": 1},
            }],
            "uncertainties": [],
            "conflicts": [],
            "quality_checks": [],
            "change_records": [],
        }

    def tearDown(self):
        shutil.rmtree(self.root)

    @staticmethod
    def write_json(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def run_main(self, arguments):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = tool.main(arguments)
        output = stdout.getvalue().strip()
        self.assertTrue(output, "main() must print a short JSON summary")
        return code, json.loads(output)

    def validation_paths(self, name):
        directory = self.root / name
        directory.mkdir()
        paths = {key: directory / (key + ".json") for key in (
            "case", "corpus", "result", "sidecar", "report")}
        paths["review"] = directory / "review.md"
        self.write_json(paths["case"], self.case)
        self.write_json(paths["corpus"], self.corpus)
        self.write_json(paths["result"], self.result)
        self.write_json(paths["sidecar"], self.sidecar)
        return paths

    def run_validation(self, name="validation", sidecar=None, result=None, review=False,
                       input_dir=None, coverage=None):
        paths = self.validation_paths(name)
        if sidecar is not None:
            self.write_json(paths["sidecar"], sidecar)
        if result is not None:
            self.write_json(paths["result"], result)
        arguments = [
            "validate", "--case", str(paths["case"]), "--corpus", str(paths["corpus"]),
            "--result", str(paths["result"]), "--report", str(paths["report"]),
            "--sidecar", str(paths["sidecar"]),
        ]
        if review:
            arguments.extend(["--review", str(paths["review"])])
        if input_dir is not None:
            arguments.extend(["--input-dir", str(input_dir)])
        if coverage is not None:
            arguments.extend(["--coverage", str(coverage)])
        code, summary = self.run_main(arguments)
        report = json.loads(paths["report"].read_text(encoding="utf-8"))
        return code, summary, report, paths

    def make_input_dir(self, name):
        input_dir = self.root / name
        input_dir.mkdir()
        self.write_json(input_dir / "case.json", self.case)
        (input_dir / "task.md").write_text("Synthetic task", encoding="utf-8")
        return input_dir

    def align_sidecar_source(self, source):
        canonical_source = {key: copy.deepcopy(value) for key, value in source.items() if key != "pages"}
        canonical_source.update({
            "title": "Synthetic paper", "authors": [], "year": None, "version": None,
            "metadata_gaps": ["authors", "year", "version"], "read_scope": "full_text",
        })
        self.sidecar["sources"] = [canonical_source]
        self.sidecar["evidence"][0]["source_id"] = source["source_id"]

    def test_ingest_text_and_deterministic_hashes(self):
        input_dir = self.make_input_dir("synthetic-input")
        material = input_dir / "materials" / "paper.txt"
        material.parent.mkdir()
        raw = "Synthetic material\n第二行\n".encode("utf-8")
        material.write_bytes(raw)
        outputs = []
        for name in ("work-one", "work-two"):
            code, summary = self.run_main([
                "ingest", "--input-dir", str(input_dir), "--work-dir", str(self.root / name),
            ])
            self.assertEqual(code, 0, summary)
            corpus = json.loads((self.root / name / "corpus.json").read_text(encoding="utf-8"))
            outputs.append(corpus)
            source = corpus["sources"][0]
            self.assertEqual(source["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(source["bytes"], len(raw))
            self.assertEqual(source["pages"][0]["text"], raw.decode("utf-8"))
            self.assertEqual(corpus["case_id"], "synthetic-case")
            summary_file = json.loads((self.root / name / "input-summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary_file["output_contract"], self.case["output_contract"])
            self.assertEqual(summary_file["task_file"]["path"], "task.md")
            self.assertEqual(summary_file["sources"][0]["warnings"], [])
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[0]["sources"][0]["source_id"], outputs[1]["sources"][0]["source_id"])

    def test_ingest_no_material_writes_unavailable_outputs(self):
        input_dir = self.make_input_dir("no-material")
        work_dir = self.root / "no-material-output"
        code, summary = self.run_main([
            "ingest", "--input-dir", str(input_dir), "--work-dir", str(work_dir),
        ])
        self.assertEqual(code, 2)
        self.assertEqual(summary["status"], "unavailable")
        self.assertEqual(summary["sources"], 0)
        corpus = json.loads((work_dir / "corpus.json").read_text(encoding="utf-8"))
        input_summary = json.loads((work_dir / "input-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(corpus["sources"], [])
        self.assertEqual(input_summary["sources"], [])

    def test_ingest_all_failed_and_partially_failed(self):
        all_failed_input = self.make_input_dir("all-failed-input")
        (all_failed_input / "unsupported.bin").write_bytes(b"\x00\x01")
        code, summary = self.run_main([
            "ingest", "--input-dir", str(all_failed_input), "--work-dir", str(self.root / "all-failed"),
        ])
        self.assertEqual(code, 2)
        self.assertEqual(summary["status"], "unavailable")
        self.assertEqual(summary["failed_sources"], 1)

        partial_input = self.make_input_dir("partial-input")
        (partial_input / "good.txt").write_text("Synthetic text", encoding="utf-8")
        (partial_input / "bad.bin").write_bytes(b"\x00")
        code, summary = self.run_main([
            "ingest", "--input-dir", str(partial_input), "--work-dir", str(self.root / "partial"),
        ])
        self.assertEqual(code, 3)
        self.assertEqual(summary["status"], "partial")
        self.assertEqual(summary["failed_sources"], 1)

    def test_ingest_blank_text_is_page_warning(self):
        input_dir = self.make_input_dir("blank-text-input")
        (input_dir / "blank.txt").write_bytes(" \n\t\n".encode("utf-8"))
        work_dir = self.root / "blank-text-output"
        code, summary = self.run_main([
            "ingest", "--input-dir", str(input_dir), "--work-dir", str(work_dir),
        ])
        self.assertEqual(code, 3)
        self.assertEqual(summary["status"], "partial")
        self.assertEqual(summary["warning_sources"], 1)
        corpus = json.loads((work_dir / "corpus.json").read_text(encoding="utf-8"))
        source = corpus["sources"][0]
        self.assertEqual(source["extraction"]["status"], "ok_with_warnings")
        self.assertEqual(source["extraction"]["blank_pages"], [1])
        self.assertTrue(source["extraction"]["warnings"])
        self.assertEqual(source["pages"][0]["text"], " \n\t\n")
        input_summary = json.loads((work_dir / "input-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(input_summary["sources"][0]["blank_pages"], [1])
        self.assertTrue(input_summary["warnings"])

    def test_ingest_mock_mixed_pdf_and_validate_propagates_page_warnings(self):
        input_dir = self.make_input_dir("mixed-pdf-input")
        (input_dir / "mixed.pdf").write_bytes(b"%PDF-synthetic")
        work_dir = self.root / "mixed-pdf-output"
        pages = [{"page": 1, "text": "Alpha | beta"}, {"page": 2, "text": " \n"}]
        with mock.patch.object(tool, "_extract_pdf", return_value=(pages, "pdftotext -layout", None)):
            code, summary = self.run_main([
                "ingest", "--input-dir", str(input_dir), "--work-dir", str(work_dir),
            ])
        self.assertEqual(code, 3, summary)
        self.corpus = json.loads((work_dir / "corpus.json").read_text(encoding="utf-8"))
        source = self.corpus["sources"][0]
        self.assertEqual(source["extraction"]["blank_pages"], [2])
        self.align_sidecar_source(source)
        code, _, report, _ = self.run_validation("mixed-pdf-validation")
        self.assertEqual(code, 0, report["errors"])
        self.assertTrue(any("页级警告" in warning for warning in report["warnings"]))
        self.assertTrue(any("blank_pages" in warning for warning in report["warnings"]))

    def test_ingest_missing_case_is_operational_failure(self):
        input_dir = self.root / "missing-case"
        input_dir.mkdir()
        (input_dir / "task.md").write_text("Synthetic task", encoding="utf-8")
        code, summary = self.run_main([
            "ingest", "--input-dir", str(input_dir), "--work-dir", str(self.root / "unused"),
        ])
        self.assertEqual(code, 2)
        self.assertEqual(summary["status"], "operational_error")
        self.assertIn("case.json", summary["error"])

    def test_validate_success_and_exact_match(self):
        code, summary, report, _ = self.run_validation("exact")
        self.assertEqual(code, 0, report["errors"])
        self.assertTrue(summary["valid"])
        self.assertTrue(report["valid"])
        match = report["evidence_matches"][0]
        self.assertEqual(match["status"], "exact")
        self.assertEqual(self.text[match["char_start"]:match["char_end"]], "Alpha | beta")
        self.assertIn("科学语义", report["scope_note"])
        self.assertIn("未独立验证实际文件", report["scope_note"])
        self.assertTrue(any("--input-dir" in warning for warning in report["warnings"]))

    def test_validate_rejects_invalid_page(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["evidence"][0]["locator"]["page"] = 2
        code, _, report, _ = self.run_validation("bad-page", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertFalse(report["valid"])
        self.assertTrue(any("页码无效" in error for error in report["errors"]))

    def test_validate_rejects_missing_quote(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["evidence"][0]["quote"] = "nonexistent synthetic quotation"
        code, _, report, _ = self.run_validation("missing-quote", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertEqual(report["evidence_matches"][0]["status"], "not_found")
        self.assertIsNone(report["evidence_matches"][0]["char_start"])

    def test_validate_nfkc_and_whitespace_normalized_only(self):
        original = "Synthetic A\u00a0  B\uff11 text"
        self.corpus["sources"][0]["pages"] = [{"page": 1, "text": original}]
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["evidence"][0]["quote"] = "A B1"
        code, _, report, _ = self.run_validation("normalized", sidecar=sidecar)
        self.assertEqual(code, 0, report["errors"])
        match = report["evidence_matches"][0]
        self.assertEqual(match["status"], "normalized_only")
        self.assertTrue(any("归一化" in warning for warning in report["warnings"]))
        self.assertEqual(original[match["char_start"]:match["char_end"]], "A\u00a0  B\uff11")

    def test_validate_missing_contract_required(self):
        result = copy.deepcopy(self.result)
        del result["answer"]
        code, _, report, _ = self.run_validation("required", result=result)
        self.assertEqual(code, 1)
        self.assertTrue(report["contract_checks"]["recognized"])
        self.assertTrue(any("缺失必需字段" in error for error in report["contract_checks"]["errors"]))

    def test_validate_nullable_type_array(self):
        self.case["output_contract"]["properties"]["answer"] = {"type": ["string", "null"]}
        result = copy.deepcopy(self.result)
        result["answer"] = None
        code, _, report, _ = self.run_validation("nullable", result=result)
        self.assertEqual(code, 0, report["errors"])
        self.assertTrue(report["contract_checks"]["recognized"])
        self.assertTrue(report["valid"])

    def test_validate_additional_properties_false(self):
        result = copy.deepcopy(self.result)
        result["unexpected_synthetic_field"] = "not allowed"
        code, _, report, _ = self.run_validation("additional", result=result)
        self.assertEqual(code, 1)
        self.assertTrue(any("不允许额外字段" in error for error in report["contract_checks"]["errors"]))

    def test_plain_contract_mapping_requires_manual_review(self):
        self.case["output_contract"] = {
            "case_id": "string", "answer": "string", "synthetic": "boolean",
        }
        code, _, report, _ = self.run_validation("plain-contract")
        self.assertEqual(code, 0, report["errors"])
        self.assertFalse(report["contract_checks"]["recognized"])
        self.assertTrue(any("人工核对" in warning for warning in report["warnings"]))

    def test_schema_anyof_failure_and_branch_isolation(self):
        self.case["output_contract"]["properties"]["answer"] = {
            "anyOf": [{"type": "string", "minLength": 2}, {"type": "integer", "minimum": 10}],
        }
        code, _, report, _ = self.run_validation("anyof-success")
        self.assertEqual(code, 0, report["errors"])
        self.assertFalse(any("minimum" in error for error in report["errors"]))

        result = copy.deepcopy(self.result)
        result["answer"] = False
        code, _, report, _ = self.run_validation("anyof-failure", result=result)
        self.assertEqual(code, 1)
        self.assertTrue(any("anyOf" in error for error in report["contract_checks"]["errors"]))

    def test_schema_allof(self):
        self.case["output_contract"]["properties"]["answer"] = {
            "allOf": [{"type": "string"}, {"minLength": 5}, {"pattern": "synthetic"}],
        }
        code, _, report, _ = self.run_validation("allof-success")
        self.assertEqual(code, 0, report["errors"])
        result = copy.deepcopy(self.result)
        result["answer"] = "no"
        code, _, report, _ = self.run_validation("allof-failure", result=result)
        self.assertEqual(code, 1)
        self.assertTrue(any("minLength" in error or "pattern" in error
                            for error in report["contract_checks"]["errors"]))

    def test_schema_local_ref_and_definitions(self):
        self.case["output_contract"]["$defs"] = {
            "nonempty": {"type": "string", "minLength": 1},
        }
        self.case["output_contract"]["properties"]["answer"] = {"$ref": "#/$defs/nonempty"}
        code, _, report, _ = self.run_validation("ref-success")
        self.assertEqual(code, 0, report["errors"])
        result = copy.deepcopy(self.result)
        result["answer"] = ""
        code, _, report, _ = self.run_validation("ref-failure", result=result)
        self.assertEqual(code, 1)
        self.assertTrue(any("minLength" in error for error in report["contract_checks"]["errors"]))

    def test_schema_unknown_keyword_and_unresolved_ref_are_errors(self):
        self.case["output_contract"]["uniqueItems"] = True
        code, _, report, _ = self.run_validation("unknown-keyword")
        self.assertEqual(code, 1)
        self.assertTrue(any("不支持的验证关键字" in error for error in report["contract_checks"]["errors"]))

        self.case["output_contract"].pop("uniqueItems")
        self.case["output_contract"]["properties"]["answer"] = {"$ref": "#/definitions/missing"}
        code, _, report, _ = self.run_validation("unresolved-ref")
        self.assertEqual(code, 1)
        self.assertTrue(any("无法解析" in error for error in report["contract_checks"]["errors"]))

    def test_schema_boolean_const_and_bounds(self):
        value = {"name": "abc", "kind": "fixed", "values": [1, 2], "count": 3}
        schema = {
            "type": "object",
            "properties": {
                "name": {"type": "string", "pattern": "^a", "minLength": 3, "maxLength": 3},
                "kind": {"const": "fixed"},
                "values": {"type": "array", "items": True, "minItems": 2, "maxItems": 2},
                "count": {"type": "integer", "minimum": 3, "maximum": 3},
                "optional": False,
            },
            "required": ["name", "kind", "values", "count"],
            "additionalProperties": True,
            "title": "annotations are ignored", "default": None, "examples": [],
        }
        errors, warnings = [], []
        tool._validate_schema(value, schema, "$", errors, warnings)
        self.assertEqual(errors, [])
        invalid = copy.deepcopy(value)
        invalid["kind"] = "changed"
        invalid["count"] = 4
        invalid["optional"] = "present"
        errors, warnings = [], []
        tool._validate_schema(invalid, schema, "$", errors, warnings)
        self.assertTrue(any("const" in error for error in errors))
        self.assertTrue(any("maximum" in error for error in errors))
        self.assertTrue(any("false schema" in error for error in errors))

    def test_validate_duplicate_ids_and_bad_reference(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["evidence"].append(copy.deepcopy(sidecar["evidence"][0]))
        sidecar["assertions"][0]["evidence_ids"] = ["e1", "missing-evidence"]
        code, _, report, _ = self.run_validation("references", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("重复 ID e1" in error for error in report["errors"]))
        self.assertTrue(any("missing-evidence" in error for error in report["errors"]))

    def test_validate_no_evidence_or_contradicts_reference(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["evidence"][0].update({"evidence_id": "e-contra", "support": "contradicts"})
        sidecar["assertions"] = [
            copy.deepcopy(sidecar["assertions"][0]), copy.deepcopy(sidecar["assertions"][0]),
        ]
        sidecar["assertions"][0].update({"assertion_id": "a-empty", "evidence_ids": []})
        sidecar["assertions"][1].update({"assertion_id": "a-contra", "evidence_ids": ["e-contra"]})
        code, _, report, _ = self.run_validation("support", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("必须有对应 evidence_ids" in error for error in report["errors"]))
        self.assertTrue(any("support=contradicts" in error for error in report["errors"]))

    def test_validate_allows_explicitly_contradicted_assertion(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["evidence"][0]["support"] = "contradicts"
        sidecar["assertions"][0]["status"] = "contradicted"
        code, _, report, _ = self.run_validation("valid-contradiction", sidecar=sidecar)
        self.assertEqual(code, 0, report["errors"])
        self.assertTrue(report["valid"])

    def test_validate_supported_none_is_rejected(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["assertions"][0]["evidence_composition"] = "none"
        code, _, report, _ = self.run_validation("supported-none", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("不允许 none" in error for error in report["errors"]))

    def test_validate_evidence_composition_cardinality(self):
        sidecar = copy.deepcopy(self.sidecar)
        second = copy.deepcopy(sidecar["evidence"][0])
        second["evidence_id"] = "e2"
        sidecar["evidence"].append(second)
        sidecar["assertions"][0]["evidence_ids"] = ["e1", "e2"]
        code, _, report, _ = self.run_validation("single-cardinality", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("single 必须恰好" in error for error in report["errors"]))

        sidecar["assertions"][0].update({
            "status": "uncertain", "evidence_composition": "conflicting", "evidence_ids": ["e1"],
        })
        code, _, report, _ = self.run_validation("conflicting-cardinality", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("至少引用 2 条" in error for error in report["errors"]))

    def test_validate_conflicting_requires_complete_conflict_link(self):
        sidecar = copy.deepcopy(self.sidecar)
        second = copy.deepcopy(sidecar["evidence"][0])
        second.update({"evidence_id": "e2", "support": "contradicts", "quote": "beta"})
        sidecar["evidence"].append(second)
        sidecar["assertions"][0].update({
            "status": "uncertain", "evidence_composition": "conflicting", "evidence_ids": ["e1", "e2"],
        })
        code, _, report, _ = self.run_validation("conflicting-no-record", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("必须有 conflicts 记录" in error for error in report["errors"]))

        sidecar["conflicts"] = [{
            "conflict_id": "c1", "description": "Synthetic conflict", "assertion_ids": ["a1", "a2"],
            "evidence_ids": ["e1", "e2"], "resolution_status": "unresolved",
            "resolution_reason": "Synthetic source does not resolve it",
        }]
        opposing = copy.deepcopy(sidecar["assertions"][0])
        opposing["assertion_id"] = "a2"
        sidecar["assertions"].append(opposing)
        code, _, report, _ = self.run_validation("conflicting-valid", sidecar=sidecar)
        self.assertEqual(code, 0, report["errors"])

    def test_validate_uncertainty_ids_and_reference_closure(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["task_answers"][0]["uncertainty_ids"] = ["missing-uncertainty"]
        code, _, report, _ = self.run_validation("missing-uncertainty", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("missing-uncertainty" in error for error in report["errors"]))

        sidecar["uncertainties"] = [{
            "uncertainty_id": "u1", "kind": "not_reported", "description": "Synthetic gap",
            "affected_requirement_ids": ["r1"], "assertion_ids": ["a1"],
        }]
        sidecar["task_answers"][0]["uncertainty_ids"] = ["u1"]
        code, _, report, _ = self.run_validation("valid-uncertainty", sidecar=sidecar)
        self.assertEqual(code, 0, report["errors"])

    def test_validate_derivation_resolution_and_historical_merged_from(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["assertions"][0]["merged_from"] = ["a_historical_not_in_final"]
        sidecar["assertions"][0]["derivation"] = {"input_evidence_ids": ["missing-input"]}
        code, _, report, _ = self.run_validation("derivation", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("missing-input" in error for error in report["errors"]))
        self.assertFalse(any("a_historical_not_in_final" in error for error in report["errors"]))

    def test_validate_source_hash_and_answer_reference(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["sources"][0]["sha256"] = "0" * 64
        sidecar["task_answers"][0]["assertion_ids"] = ["missing-assertion"]
        code, _, report, _ = self.run_validation("provenance", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("sha256 与 corpus 不一致" in error for error in report["errors"]))
        self.assertTrue(any("missing-assertion" in error for error in report["errors"]))

    def test_validate_rejects_unknown_idle_source(self):
        sidecar = copy.deepcopy(self.sidecar)
        unknown = copy.deepcopy(sidecar["sources"][0])
        unknown["source_id"] = "src_not_in_corpus"
        sidecar["sources"].append(unknown)
        code, _, report, _ = self.run_validation("unknown-idle-source", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("src_not_in_corpus" in error and "不存在于 corpus" in error
                            for error in report["errors"]))

    def test_validate_corpus_case_mismatch(self):
        self.corpus["case_id"] = "different-case"
        code, _, report, _ = self.run_validation("corpus-case")
        self.assertEqual(code, 1)
        self.assertTrue(any("corpus.case_id" in error for error in report["errors"]))

    def test_validate_canonical_required_fields_and_controlled_predicate(self):
        sidecar = copy.deepcopy(self.sidecar)
        del sidecar["assertions"][0]["polarity"]
        sidecar["assertions"][0]["predicate"] = "describes"
        sidecar["sources"][0]["bytes"] = "not-an-integer"
        code, _, report, _ = self.run_validation("canonical-fields", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("缺少字段 polarity" in error for error in report["errors"]))
        self.assertTrue(any("请使用 other" in error for error in report["errors"]))
        self.assertTrue(any("bytes" in error for error in report["errors"]))

    def test_validate_other_predicate_remains_warning(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["assertions"][0]["predicate"] = "other"
        code, _, report, _ = self.run_validation("other-predicate", sidecar=sidecar)
        self.assertEqual(code, 0, report["errors"])
        self.assertTrue(any("predicate 为 other" in warning for warning in report["warnings"]))

    def test_validate_sidecar_and_embedded_are_both_checked_without_double_stats(self):
        self.case["output_contract"]["additionalProperties"] = True
        result = copy.deepcopy(self.sidecar)
        result["answer"] = "synthetic answer"
        code, _, report, _ = self.run_validation("both-canonical", result=result)
        self.assertEqual(code, 0, report["errors"])
        self.assertEqual(report["stats"]["assertions"], 1)
        self.assertEqual(report["stats"]["evidence"], 1)
        self.assertEqual(len(report["evidence_matches"]), 2)

        result["assertions"][0]["statement"] = "A different embedded statement"
        code, _, report, _ = self.run_validation("both-mismatch", result=result)
        self.assertEqual(code, 1)
        self.assertTrue(any("共同字段 assertions 不一致" in error for error in report["errors"]))

    def test_validate_actual_file_hashes_and_change_detection(self):
        input_dir = self.root / "actual-input"
        input_dir.mkdir()
        actual = input_dir / "synthetic.txt"
        actual.write_bytes(self.text.encode("utf-8"))
        code, _, report, _ = self.run_validation("actual-valid", input_dir=input_dir)
        self.assertEqual(code, 0, report["errors"])
        self.assertEqual(report["stats"]["actual_files_verified"], 1)
        self.assertEqual(report["actual_files_verified"], 1)
        self.assertIn("重读并核对", report["scope_note"])

        actual.write_bytes((self.text + "changed").encode("utf-8"))
        code, _, report, _ = self.run_validation("actual-changed", input_dir=input_dir)
        self.assertEqual(code, 1)
        self.assertEqual(report["actual_files_verified"], 0)
        self.assertTrue(any("实际文件 SHA-256" in error for error in report["errors"]))
        self.assertTrue(any("实际文件 bytes" in error for error in report["errors"]))

    def test_validate_rejects_input_path_escape(self):
        input_dir = self.root / "safe-input"
        input_dir.mkdir()
        self.corpus["sources"][0]["path"] = "../outside.txt"
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["sources"][0]["path"] = "../outside.txt"
        code, _, report, _ = self.run_validation("path-escape", sidecar=sidecar, input_dir=input_dir)
        self.assertEqual(code, 1)
        self.assertTrue(any("逃逸" in error or "相对路径" in error for error in report["errors"]))

    def test_contract_detection_annotations_and_minproperties(self):
        self.case["output_contract"] = {"case_id": "string", "title": "string"}
        code, _, report, _ = self.run_validation("plain-title-contract")
        self.assertEqual(code, 0, report["errors"])
        self.assertFalse(report["contract_checks"]["recognized"])

        self.case["output_contract"] = {"minProperties": 2}
        code, _, report, _ = self.run_validation("unsupported-minproperties")
        self.assertEqual(code, 1)
        self.assertTrue(report["contract_checks"]["recognized"])
        self.assertTrue(any("minProperties" in error for error in report["contract_checks"]["errors"]))

    def test_sidecar_embedded_answer_mismatch_is_rejected(self):
        self.case["output_contract"]["additionalProperties"] = True
        embedded = copy.deepcopy(self.sidecar)
        embedded["answer"] = "synthetic answer"
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["task_answers"][0]["answer"] = "SIDECAR ANSWER"
        embedded["task_answers"][0]["answer"] = "EMBEDDED ANSWER"
        code, _, report, _ = self.run_validation(
            "answer-mismatch", sidecar=sidecar, result=embedded)
        self.assertEqual(code, 1)
        self.assertTrue(any("共同字段 task_answers 不一致" in error for error in report["errors"]))

    def test_conflicting_rejects_duplicate_ids_and_single_side(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["assertions"][0].update({
            "status": "uncertain", "evidence_composition": "conflicting",
            "evidence_ids": ["e1", "e1"],
        })
        sidecar["conflicts"] = [{
            "conflict_id": "c1", "description": "Synthetic false conflict",
            "assertion_ids": ["a1"], "evidence_ids": ["e1", "e1"],
            "resolution_status": "unresolved", "resolution_reason": "none",
        }]
        code, _, report, _ = self.run_validation("duplicate-conflict", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("重复引用" in error for error in report["errors"]))
        self.assertTrue(any("assertion_ids 必须包含至少 2 个不同 ID" in error for error in report["errors"]))

    def test_uncertainty_requirement_reference_must_resolve(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["uncertainties"] = [{
            "uncertainty_id": "u1", "kind": "not_reported", "description": "Synthetic gap",
            "affected_requirement_ids": ["r-does-not-exist"],
        }]
        sidecar["task_answers"][0]["uncertainty_ids"] = ["u1"]
        code, _, report, _ = self.run_validation("missing-requirement", sidecar=sidecar)
        self.assertEqual(code, 1)
        self.assertTrue(any("r-does-not-exist" in error for error in report["errors"]))

    def test_json_schema_recursive_numeric_boolean_equality(self):
        self.assertTrue(tool._strict_json_equal(1, 1.0))
        self.assertFalse(tool._strict_json_equal({"x": 1}, {"x": True}))
        self.assertFalse(tool._strict_json_equal([1], [True]))
        self.assertTrue(tool._strict_json_equal({"x": [1.0]}, {"x": [1]}))

    def test_malformed_corpus_is_operational_error_with_input_dir(self):
        paths = self.validation_paths("malformed-corpus")
        self.write_json(paths["corpus"], [])
        input_dir = self.root / "malformed-input"
        input_dir.mkdir()
        code, summary = self.run_main([
            "validate", "--case", str(paths["case"]), "--corpus", str(paths["corpus"]),
            "--result", str(paths["result"]), "--sidecar", str(paths["sidecar"]),
            "--report", str(paths["report"]), "--input-dir", str(input_dir),
        ])
        self.assertEqual(code, 2)
        self.assertEqual(summary["status"], "operational_error")

    def test_coverage_registers_shared_non_answer_requirements(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["status_detail"]["completed_requirement_ids"] = ["r1", "r2", "r3"]
        sidecar["uncertainties"] = [{
            "uncertainty_id": "u1", "kind": "other", "description": "Synthetic checked scope",
            "affected_requirement_ids": ["r3"],
        }]
        coverage = self.root / "shared-coverage.json"
        self.write_json(coverage, {
            "case_id": "synthetic-case",
            "requirements": [
                {"requirement_id": "r1", "answer_id": "q1"},
                {"requirement_id": "r2", "answer_id": "q1"},
                {"requirement_id": "r3", "answer_id": "q1"},
            ],
        })
        code, _, report, _ = self.run_validation(
            "coverage", sidecar=sidecar, coverage=coverage)
        self.assertEqual(code, 0, report["errors"])
        self.assertEqual(report["stats"]["coverage_requirements"], 3)

    def test_review_file_is_generated_and_escaped(self):
        sidecar = copy.deepcopy(self.sidecar)
        sidecar["assertions"][0]["statement"] = "Synthetic line one\nline | two"
        sidecar["uncertainties"] = [{
            "uncertainty_id": "u1", "kind": "other",
            "description": "Synthetic uncertainty | unresolved", "assertion_ids": ["a1"],
        }]
        code, _, _, paths = self.run_validation("review", sidecar=sidecar, review=True)
        self.assertEqual(code, 0)
        review = paths["review"].read_text(encoding="utf-8")
        self.assertIn("| assertion_id | statement |", review)
        self.assertIn("Synthetic line one<br>line \\| two", review)
        self.assertIn("Alpha \\| beta", review)
        self.assertIn("Synthetic uncertainty \\| unresolved", review)

    def test_synthetic_examples_jsonl_full_structure_and_quotes(self):
        lines = ASSET_PATH.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 20)
        records = [json.loads(line) for line in lines]
        ids = [record["example_id"] for record in records]
        self.assertEqual(len(set(ids)), 20)
        quote_count = 0
        for record in records:
            source_text = record["source_text"]

            def check_quotes(node):
                nonlocal quote_count
                if isinstance(node, dict):
                    if "quote" in node:
                        self.assertIsInstance(node["quote"], str)
                        self.assertIn(node["quote"], source_text, record["example_id"])
                        quote_count += 1
                    for child in node.values():
                        check_quotes(child)
                elif isinstance(node, list):
                    for child in node:
                        check_quotes(child)

            check_quotes(record["evidence"])
            check_quotes(record.get("additional_evidence", []))
            check_quotes(record.get("translation", {}))
        self.assertGreaterEqual(quote_count, 20)

    def test_subprocess_cli_exit_code_and_json_stdout(self):
        paths = self.validation_paths("subprocess")
        completed = subprocess.run(
            [
                sys.executable, str(TOOL_PATH), "validate", "--case", str(paths["case"]),
                "--corpus", str(paths["corpus"]), "--result", str(paths["result"]),
                "--sidecar", str(paths["sidecar"]), "--report", str(paths["report"]),
            ],
            cwd=str(self.root), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        summary = json.loads(completed.stdout)
        self.assertEqual(summary["command"], "validate")
        self.assertTrue(summary["valid"])
        self.assertEqual(summary["errors"], 0)


if __name__ == "__main__":
    unittest.main()
