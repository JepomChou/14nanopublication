# 字段字典与序列化约定

## 1. 文件分工

`result.json` 是平台契约文件，必须包含真实 `case_id` 和 `case.json.output_contract` 要求的全部字段。`nanopublication.json` 是本 Skill 的完整侧车，采用下述 canonical 结构。二者内容一致的部分不得相互矛盾。

- 契约允许扩展：可在指定字段嵌入 canonical 内容，并保留侧车便于复核。
- `additionalProperties:false` 或字段封闭：`result.json` 只写契约字段；完整断言链放侧车。若契约含 artifacts/files/output 等字段，按其类型登记侧车与校验文件路径。
- 契约只允许文本答案：答案文本中列出断言 ID 和页码，侧车保存完整结构；不要把 JSON 字符串伪装成对象，除非契约明确要求字符串化 JSON。
- 所有 JSON 使用 UTF-8、标准 JSON 数值和 `null`，禁止 NaN、Infinity、注释、尾逗号及 Markdown 代码围栏。

## 2. Canonical 根字段

| 字段 | 类型 | 必需 | 定义 |
|---|---|---:|---|
| `schema_version` | string | 是 | 本包结构版本，当前为 `1.0`。 |
| `case_id` | string | 是 | 原样复制自实际 `case.json`。 |
| `status` | string | 是 | `success`、`partial`、`unable_to_determine`、`refused`、`failed` 之一。工作初稿用 `partial`，交付前更新。 |
| `status_detail` | object | 是 | `reason`、`read_scope`、`completed_requirement_ids`、`incomplete_requirement_ids`、`manual_handoff`。无事项时用空数组或空字符串。 |
| `task_answers` | array | 是 | 题目各子要求的直接回答及断言/证据链接；可为空，但成功完成问答任务时通常不应为空。 |
| `sources` | array of object | 是 | 实际材料登记，见第 3 节。 |
| `assertions` | array of object | 是 | 原子科研断言，见第 4 节。无断言时为空并解释。 |
| `evidence` | array of object | 是 | 独立证据记录，见第 5 节。 |
| `uncertainties` | array of object | 是 | 未报告、材料缺失、工具失败、冲突等边界。 |
| `conflicts` | array | 是 | 材料间或材料内冲突；无则为空。 |
| `quality_checks` | array | 是 | 实际执行的覆盖、原子性、语义、定位和契约检查。 |
| `change_records` | array | 是 | 本次运行中真实的建立、修正、合并与降级记录。 |
| `artifacts` | array | 否 | 实际生成的文件、是否可编辑及真实预览路径。 |

不得填写未实际执行的检查、未生成的文件或未发生的修改。

## 3. `sources[]`

| 字段 | 类型 | 必需 | 定义 |
|---|---|---:|---|
| `source_id` | string | 是 | `ingest` 生成的稳定 ID；同一文件和哈希可复现。 |
| `path` | string | 是 | 相对输入目录的实际路径。 |
| `sha256` | string | 是 | 实际文件 SHA-256；不可读时为空并记录错误。 |
| `bytes` | integer | 是 | 实际字节数。 |
| `media_type` | string | 是 | 实际或推断的媒体类型。 |
| `source_type` | string | 否 | `article`、`supplement`、`dataset`、`webpage`、`metadata_record`、`other`。 |
| `title` | string/null | 是 | 实际读到的标题。 |
| `authors` | array of string | 是 | 实际读到的作者；未知为空。 |
| `year` | string/null | 是 | 来源所示年份，保留不确定形式，不猜测。 |
| `version` | string/null | 是 | 预印本版本、接受稿、出版版等；未知为 null。 |
| `venue` | string/null | 否 | 实际来源所示期刊、会议或仓库。 |
| `doi` | string/null | 否 | 来源中实际出现的 DOI；不做远程存在性推断。 |
| `url` | string/null | 否 | 实际提供或读取的 URL。 |
| `extraction` | object | 是 | `status`、`method`、`error`，沿用真实摄取结果；有空白页时状态为 `ok_with_warnings`，并保留 `warnings`、`blank_pages`。 |
| `metadata_gaps` | array of string | 是 | 缺失或无法确认的来源字段。 |
| `read_scope` | string | 是 | 如 `full_text`、`pages_1_3`、`abstract_only`、`metadata_only`。 |

论文元数据来自论文本身或实际提供的记录。仅凭文件名猜测标题、作者或年份属于编造。

## 4. `task_answers[]`

| 字段 | 类型 | 必需 | 定义 |
|---|---|---:|---|
| `answer_id` | string | 是 | 稳定 ID，如 `q_0001`。 |
| `requirement_id` | string | 是 | 链接覆盖矩阵中的任务子要求。 |
| `question` | string | 是 | 原任务子问题或其忠实分解。 |
| `answer` | any | 是 | 按指定语言、格式和范围作答；未报告时明确写未报告。 |
| `status` | string | 是 | `answered`、`partially_answered`、`not_reported`、`unable_to_determine`、`conflicted`、`refused`。 |
| `assertion_ids` | array | 是 | 支撑回答中关键结论的断言。 |
| `evidence_ids` | array | 是 | 直接便于复核的证据；可与断言证据重合。 |
| `uncertainty_ids` | array | 是 | 相关限制或缺口。 |

翻译可把译文放 `answer`，并按需要增加 `source_segments`，每项含原文区间和对应 evidence；不得改变指定输出字段类型。

## 5. `assertions[]`

| 字段 | 类型 | 必需 | 定义 |
|---|---|---:|---|
| `assertion_id` | string | 是 | 稳定唯一 ID，如 `a_0001`。 |
| `statement` | string | 是 | 一条可独立判断真假的完整命题，不含多个独立结果。 |
| `subject` | object/string | 是 | 建议对象：`text`、`entity_type`、`identifier`；至少主体文本无歧义。 |
| `predicate` | string | 是 | 第 9 节受控关系。 |
| `predicate_surface` | string/null | 是 | 原文关系措辞，便于检查映射。 |
| `object` | object/string | 是 | 客体；定量值建议含 `text`、`value`、`unit`。 |
| `qualifiers` | object | 是 | 所有改变真值的条件，见第 6 节。 |
| `polarity` | string | 是 | `positive` 或 `negative`。 |
| `modality` | string | 是 | `observed`、`reported`、`inferred`、`hypothesized`、`recommended`、`estimated`。 |
| `claim_role` | string | 是 | `background`、`method`、`result`、`discussion`、`conclusion`、`other`。 |
| `evidence_origin` | string | 是 | `current_study`、`cited_work`、`author_interpretation`、`external_material`、`unknown`。 |
| `status` | string | 是 | `supported`、`unsupported`、`contradicted`、`uncertain`。 |
| `evidence_ids` | array | 是 | 支持该断言的证据；反驳断言可链接 `contradicts` 证据，未支持断言可为空。 |
| `evidence_composition` | string | 是 | `single`、`all_required`、`alternatives`、`conflicting`、`none`。 |
| `confidence` | object | 是 | `level` 为 `high/medium/low/unknown`，`rationale` 解释本次抽取和绑定可靠性。 |
| `merged_from` | array | 否 | 去重合并的原断言 ID。 |
| `derivation` | object/null | 否 | 间接推论或真实计算的表达式、输入证据和步骤；直接摘录为 null。 |

`status` 描述原文对该命题的支持关系，不断言命题在现实世界中必然为真。`confidence` 也不是统计置信区间。

## 6. `qualifiers` 建议键

保留适用的键，不用空字符串填满全部键：

- `study_context`：研究体系、实验或数据集。
- `population` / `sample`：人群、材料、样本和样本量。
- `intervention` / `exposure`：处理、干预、暴露。
- `comparator`：对照或比较基准。
- `conditions`：温度、压力、剂量、溶剂、pH、参数等，可用对象或数组保留名称和值。
- `time` / `duration`：时间范围、反应时长、随访。
- `location`：空间或实验位置。
- `method`：测量或分析方法。
- `outcome`：被测终点。
- `statistical_scope`：显著性、置信区间、误差、检验方法。
- `scope_note`：其他不可省略的限定。

限定词必须来自证据。对“在某些条件下”之类模糊限定，保留原文模糊性，不自行补出条件。

## 7. `evidence[]`

| 字段 | 类型 | 必需 | 定义 |
|---|---|---:|---|
| `evidence_id` | string | 是 | 稳定唯一 ID，如 `e_0001`。 |
| `source_id` | string | 是 | 链接 `sources` 和 `corpus` 中真实材料。 |
| `quote` | string | 是 | 所标页中的最小连续逐字片段；OCR 时标明是 OCR 文本。 |
| `support` | string | 是 | `direct`、`indirect`、`contradicts`、`unsupported`。 |
| `evidence_type` | string | 是 | `prose`、`table`、`figure`、`caption`、`equation`、`metadata`、`supplement`、`other`。 |
| `rationale` | string | 是 | 该片段如何支持、反驳或不足以判断断言。 |
| `locator` | object | 是 | 至少含 1-based `page`；可增加下述定位。 |
| `extraction_method` | string | 是 | `utf-8`、`pdftotext -layout`、实际 OCR/解析工具名等。 |
| `notes` | string/null | 否 | 断行、OCR、图像可读性等真实问题。 |

`locator` 可选键：`printed_page`、`section`、`paragraph`、`figure`、`table`、`row`、`column`、`equation`、`field`、`bbox`、`char_start`、`char_end`。只填写实际可见或由工具计算的位置。`char_start`/`char_end` 是相对该页 `text` 的 0-based 半开区间。

多条证据的语义：

- `single`：恰好一条证据独立充分。
- `all_required`：至少两条不同证据合取后才充分，例如正文定义 + 表格数值。
- `alternatives`：至少两条不同证据各自独立支撑，例如摘要和结果段的同一结果。
- `conflicting`：所列证据指向不一致结论，仅用于 `uncertain` 断言并链接 conflicts；不表示证据合取后支持该命题。
- `none`：没有支持性证据；可链接 `unsupported` 证据解释支撑缺失，但不得伪装成支持。

## 8. 不确定性、冲突与变更

`uncertainties[]` 建议字段：`uncertainty_id`、`kind`、`description`、`affected_requirement_ids`、`assertion_ids`、`checked_scope`、`handoff`。

`kind` 受控值：`material_missing`、`not_reported`、`unable_to_determine`、`source_conflict`、`ocr_uncertain`、`metadata_missing`、`tool_failure`、`contract_limit`、`other`。材料缺失与论文未报告不得互换。

`conflicts[]` 建议字段：`conflict_id`、`description`、`assertion_ids`、`evidence_ids`、`resolution_status`（`unresolved/resolved_by_source/not_applicable`）、`resolution_reason`。每个实际冲突至少链接两条不同断言和两条不同证据角色记录；同一原文在针对不同断言承担不同 support 角色时使用不同 evidence_id。未解决时不得写成已统一结论。

`change_records[]` 建议字段：`record_id`、`action`（`created/updated/split/merged/reclassified/downgraded/removed`）、`target_ids`、`reason`、`files`。记录实际动作即可，不伪造时间、耗时或模型调用次数。

## 9. 关系受控词表

| 类别 | predicate | 使用约束 |
|---|---|---|
| 方向变化 | `increases`、`decreases`、`improves`、`worsens` | 必须保留比较基准；改善/恶化仅用于相应终点。 |
| 比较 | `outperforms`、`underperforms`、`greater_than`、`less_than`、`equals`、`not_equals` | 不把“数值更高”自动映射为“性能更优”。 |
| 统计/关联 | `associated_with`、`correlates_with`、`predicts` | 不得升级为因果；预测需有预测任务或模型证据。 |
| 因果/调控 | `causes`、`activates`、`inhibits`、`regulates` | 需要明确因果措辞或设计；相关研究通常不用 `causes`。 |
| 数值/属性 | `has_value`、`has_property`、`has_part` | 定量对象保留值、单位和条件。 |
| 方法/研究 | `uses`、`evaluates`、`measures`、`includes` | 区分研究方法、评价对象和实际测得结果。 |
| 结构/位置 | `located_in`、`expressed_in`、`derived_from` | 仅用于对应原文含义。 |
| 相互作用 | `interacts_with`、`binds_to` | 结合需比泛泛相互作用更直接的证据。 |
| 论述 | `reports`、`supports`、`contradicts`、`hypothesizes` | 用于观点归属、证据关系或假说，不替代实验关系。 |
| 兜底 | `other` | 必须给 `predicate_surface` 和明确 rationale，并在质量检查中复核。 |

否定由 `polarity:negative` 表达，predicate 仍保持关系方向。例如“未降低”不是 `decreases` 的肯定断言；若原文仅称差异不显著，statement 必须保留“不显著”而非写成“无效应”。

## 10. 最终自查

1. 所有 `output_contract` 必需字段均存在，类型和 enum 正确，无禁止的额外字段。
2. 每个任务子要求都有回答或明确的未报告/无法判断状态。
3. 每条断言只含一个命题，主体、关系、客体、条件和否定无丢失。
4. 每个 supported/contradicted 断言都有对应语义证据；引用可解析且页码真实。
5. 每段 quote 是真实连续原文；间接推论有多证据和推导说明。
6. 来源哈希、路径、元数据和实际阅读范围可回溯。
7. 未报告、材料缺失、冲突和工具失败分别记录。
8. `quality_checks` 只包含实际执行项目，`change_records` 只包含真实变更。
9. `validation.json` 无错误；所有警告已逐条处理或说明。
10. 若生成可编辑 Office/slide/diagram，预览来自真实渲染而非伪造图片。
