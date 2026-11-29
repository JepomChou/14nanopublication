# 合成断言接口与边界样例

> **用途与边界**：本文件与 `assets/synthetic-examples.txt` 提供 **20 组明确虚构的合成接口/边界样例**，用于字段说明、人工校准和本地结构自测。为符合提交资源类型限制，文件使用 `.txt` 扩展名，但内容仍是逐行 JSON object，必须按下文方式逐行解析。它们不是正式案例、正式测试答案、真实论文内容或 Benchmark 成绩，不得复制为真实任务结果。所有材料名、题名、数值、样本、路径和 ID 均为合成演示；未使用真实 DOI、真实作者、真实成绩或平台日志。
>
> 这些样例**不证明**相对基础 Agent 的任何增益，也不代表正式评测表现。字符串与结构校验不能替代两轮语义复核。

## 1. JSONL 的组织方式

每行是一个独立 JSON object，固定包含：

- `example_id`、`synthetic:true`、`task_type`、`question`；
- `source`：含 `source_id/path/title/authors/year/version/read_scope`，标题均含 `Synthetic`，作者为空、年份为 `null`；
- `source_text`、`assertion`、`evidence`、`expected_status`、`teaching_point`。

`assertion` 使用 `schema.md` 的核心完整字段，`evidence` 使用完整证据字段。所有 `quote` 都是同一行 `source_text` 的连续逐字子串，`locator.page` 均为 `1`。第 2、12、13、18 行另用 `related_assertions` 和/或 `additional_evidence` 展示一行中无法只靠主记录完整表达的拆分、多证据、冲突或合并关系；这些额外记录也使用完整字段。

## 2. 最小完整输入结构（合成示意）

以下只是**目录与文件内容示意**，不是本次实际创建的案例，也不表示已经运行平台任务：

```text
/input/
  case.json
  task.md
  synthetic-demo.txt
/app/work/       # ingest 的工作输出目录
/app/output/     # result、侧车与真实校验输出的目标目录
```

`case.json` 示意（严格契约只允许 `case_id` 与 `answer`）：

```json
{
  "case_id": "synthetic-demo",
  "output_contract": {
    "type": "object",
    "required": ["case_id", "answer"],
    "properties": {
      "case_id": { "type": "string" },
      "answer": { "type": "string" }
    },
    "additionalProperties": false
  }
}
```

`task.md` 示意：

```text
仅根据 synthetic-demo.txt，回答加入 Alpha 后 Synthetic Material A 的 Metric X 如何变化，并给出证据页码。不得使用外部知识。
```

`synthetic-demo.txt` 示意（第 1 页）：

```text
After Alpha, Synthetic Material A increased Metric X by 2 synthetic units relative to its pre-Alpha baseline.
```

## 3. ingest / validate 调用（命令形式示意）

在**实际准备好上述合成输入后**，使用本包脚本的命令形式如下。这里仅说明调用接口，不声称本次已执行这些命令，也不展示虚构输出或退出日志：

```bash
python /skills/weekly-skill/scripts/nanopub_tool.py ingest \
  --input-dir /input --work-dir /app/work

python /skills/weekly-skill/scripts/nanopub_tool.py validate \
  --case /input/case.json \
  --corpus /app/work/corpus.json \
  --result /app/output/result.json \
  --input-dir /input \
  --coverage /app/work/coverage.json \
  --sidecar /app/output/nanopublication.json \
  --report /app/output/validation.json \
  --review /app/output/review.md
```

`ingest` 的真实退出码语义为：0 全部可用且无页级警告、3 部分可用或存在空白页等页级警告、2 必要输入/操作失败或没有任何可用材料；`validate` 为：0 无结构/契约错误，1 校验错误，2 操作失败。应以真实命令返回和真实报告为准，不得把本说明当作运行记录。

## 4. 输出片段（均为合成示意）

### 4.1 `result.json` 示意

严格契约下只写允许的字段；答案文本回链断言、证据和页码，完整结构放侧车：

```json
{
  "case_id": "synthetic-demo",
  "answer": "加入 Alpha 后，Synthetic Material A 的 Metric X 相比加入前增加 2 个合成单位。断言 a_demo；证据 e_demo；第 1 页。完整证据链见侧车 nanopublication.json。"
}
```

### 4.2 `nanopublication.json` 精简片段示意

下面只展示回答—断言—证据的衔接，**省略了 `sources`、`status_detail` 等 canonical 必填内容，因此不是可直接通过 `validate` 的完整侧车**。实际使用必须依 `schema.md` 补齐根字段、来源、完整断言和证据，并以真实摄取结果填写；不得把示意路径、空值或 ID 当成真实运行产物。

```json
{
  "schema_version": "1.0",
  "case_id": "synthetic-demo",
  "status": "partial",
  "task_answers": [
    {
      "answer_id": "q_demo",
      "requirement_id": "r_demo",
      "question": "加入 Alpha 后 Metric X 如何变化？",
      "answer": "相比加入前增加 2 个合成单位。",
      "status": "answered",
      "assertion_ids": ["a_demo"],
      "evidence_ids": ["e_demo"],
      "uncertainty_ids": []
    }
  ],
  "assertions": [
    {
      "assertion_id": "a_demo",
      "statement": "加入 Alpha 后，Synthetic Material A 的 Metric X 相比加入前增加 2 个合成单位。",
      "subject": {
        "text": "Synthetic Material A 的 Metric X",
        "entity_type": "synthetic_measurement",
        "identifier": "syn_demo_metric_x"
      },
      "predicate": "increases",
      "predicate_surface": "increased Metric X by",
      "object": {
        "text": "增加 2 个合成单位",
        "value": 2,
        "unit": "合成单位"
      },
      "qualifiers": {
        "intervention": "Alpha",
        "comparator": "加入前基线",
        "outcome": "Metric X"
      },
      "polarity": "positive",
      "modality": "observed",
      "claim_role": "result",
      "evidence_origin": "current_study",
      "status": "supported",
      "evidence_ids": ["e_demo"],
      "evidence_composition": "single",
      "confidence": {
        "level": "high",
        "rationale": "合成英文原句直接覆盖处理、比较基准、变化量与单位。"
      }
    }
  ],
  "evidence": [
    {
      "evidence_id": "e_demo",
      "source_id": "syn_src_demo",
      "quote": "After Alpha, Synthetic Material A increased Metric X by 2 synthetic units relative to its pre-Alpha baseline.",
      "support": "direct",
      "evidence_type": "prose",
      "rationale": "连续合成原句直接支持同一命题。",
      "locator": { "page": 1 },
      "extraction_method": "utf-8"
    }
  ],
  "uncertainties": [],
  "conflicts": [],
  "quality_checks": [],
  "change_records": []
}
```

完整的单行断言/证据接口可直接查看 JSONL；其中 `syn_020` 专门演示 `additionalProperties:false` 时的侧车适配。

## 5. 逐行解析 JSONL

仅使用 Python 标准库；以下代码只读文件，不创建输出：

```python
import json
from pathlib import Path

path = Path("assets/synthetic-examples.txt")  # JSONL 内容以受支持的文本扩展名保存
rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
assert len(rows) == 20
assert len({row["example_id"] for row in rows}) == 20
assert all(row["synthetic"] is True for row in rows)
assert all(row["evidence"]["quote"] in row["source_text"] for row in rows)
```

若进程当前目录不是 Skill 根目录，先按已加载的 `SKILL.md` 所在目录构造绝对路径，不要依赖当前工作目录。不要用整文件 `json.load` 读取 JSONL；应逐行 `json.loads`，这样某一行出错时能直接报告行号。

## 6. 人工选题与校准方法

1. **先选训练点，不先编答案**：从第 7 节索引选择一个边界，明确本题只校准什么，例如“不显著不等于无效应”。
2. **检查合成标识**：题名必须含 `Synthetic`，`synthetic` 必须为 `true`；不得加入真实 DOI、作者、平台编号或成绩。
3. **先写材料，再写最大可支持命题**：隐藏 `expected_status`，人工从 `source_text` 判断原文最多支持什么，再对照主断言及额外记录。
4. **正向复核断言**：按 statement → subject/predicate/object → qualifiers → evidence 检查主体、方向、比较基准、温度、样本、单位、误差、否定与语气。
5. **反向复核证据**：按 quote → assertion 检查是否过宽，尤其防止相关升级因果、未报告变阴性、假说变事实、单一样本变普遍结论。
6. **检查多证据语义**：`single` 应独立充分；`all_required` 删除任一证据后应不充分；`alternatives` 的每条证据应独立支持；`none` 不得伪装成支持。
7. **最后做机器检查**：逐行解析、ID 唯一、必需字段、页码和 quote 子串匹配。机器通过只说明结构与字符串关系，不证明科学语义正确。
8. **记录分歧而非制造分数**：人工意见不一致时回到原文与规则修订样例；不得把合成样例通过率写成 Benchmark 成绩或相对基础 Agent 的增益。

## 7. 20 个样例索引

| 序号 | example_id | 对应训练点 |
|---:|---|---|
| 1 | `syn_001` | 定量增加：保留变化量、单位、处理与加入前基线 |
| 2 | `syn_002` | 两个独立关系拆分：X 增加与 Y 减少分别成断言，共同条件不丢失 |
| 3 | `syn_003` | 相关不升级因果：使用 `correlates_with`，不改写为 `causes` |
| 4 | `syn_004` | 不显著不等于无效应：保留统计检验范围，不断言效应为零 |
| 5 | `syn_005` | 温度条件保留：275 K 不可从定量断言中删除 |
| 6 | `syn_006` | 比较基准保留：明确相对于 Synthetic Material B |
| 7 | `syn_007` | 引用前人结果归属：`cited_work` 与 `reported`，不冒领或冒充核验 |
| 8 | `syn_008` | 作者假说：`hypothesized`，保留“可能”与未验证边界 |
| 9 | `syn_009` | 未报告与阴性区分：信息缺口不等于指标无变化 |
| 10 | `syn_010` | 表格值：连续表头与行、row/column 定位、单位和条件 |
| 11 | `syn_011` | 图不可读导致 `uncertain`：不猜候选读数，说明人工接管点 |
| 12 | `syn_012` | 多证据 `all_required` 的有限推论：范围句与数值句合取，显式推导 |
| 13 | `syn_013` | 正文/表冲突：双方证据保留，未解决时 `uncertain`，不擅选一方 |
| 14 | `syn_014` | OCR 不确定：保留未知字符、低置信度与复核需求 |
| 15 | `syn_015` | `unsupported`：测量已做不支持提高或显著，也不等于被反驳 |
| 16 | `syn_016` | 单位与误差：中心值、合成单位、标准差、n 与温度完整保留 |
| 17 | `syn_017` | 样本范围：S1、S2、S3 的结果不能外推到其他样本或材料 |
| 18 | `syn_018` | 同义重复合并：关键键一致，`alternatives` 证据与 `merged_from` 留痕 |
| 19 | `syn_019` | 翻译保真与原文回链：数值、条件、比较不变，回链 source/evidence/page |
| 20 | `syn_020` | 严格 `output_contract` 下侧车适配：result 不违规加字段，canonical 链留侧车 |
