# 运行、异常与任务适配

## 1. 环境与依赖

核心脚本：Python 3.9+，仅标准库。PDF 文本提取：Poppler `pdftotext`，由运行镜像提供且位于 PATH。扫描件 OCR、PDF 渲染和其他工具只从 `environment/resources.yaml` 及实际环境声明中解析；bundled 文件相对该 YAML 所在目录，preinstalled 路径以该文件为准。

不要假定开发机路径存在于评测镜像。不要静默安装包，不要联网补充未要求的论文内容，不要把密钥写入结果。若任务允许外部来源检索，新增来源仍须实际读取、登记和定位。

## 2. 推荐命令

```bash
# 材料摄取；0=全部可用且无页级警告，3=部分可用/页级警告，2=必要输入失败或无可用材料
python /skills/weekly-skill/scripts/nanopub_tool.py ingest \
  --input-dir /input --work-dir /app/work

# 结构、契约、页码与引文检查；0=无错误，1=校验错误，2=操作失败
python /skills/weekly-skill/scripts/nanopub_tool.py validate \
  --case /input/case.json \
  --corpus /app/work/corpus.json \
  --result /app/output/result.json \
  --input-dir /input \
  --coverage /app/work/coverage.json \
  --sidecar /app/output/nanopublication.json \
  --report /app/output/validation.json \
  --review /app/output/review.md

# 开发自测，不读取正式案例
python /skills/weekly-skill/scripts/test_nanopub_tool.py
```

`validate` 不修改科学结果。提供 `--input-dir` 时会重读实际来源并核对 SHA-256/bytes，拒绝路径逃逸和符号链接；省略时只对照 corpus，并在报告中留下警告。提供 `--coverage` 时会读取实际覆盖矩阵并核对 requirement 引用；多个阅读、定位或契约要求可共享同一 `answer_id`，不必制造重复回答。`normalized_only` 表示 quote 仅在 NFKC 和空白归一化后匹配，需复核断行、全角字符和 OCR；最好回到 corpus 复制精确原文。

契约校验支持常用的 type/properties/required/additionalProperties/items/enum、boolean schema、const/pattern、长度/数组/数值界限、anyOf/oneOf/allOf 和本地 `$ref`。遇到未支持的验证关键字或不可解析引用会报错，而不是假定通过；普通非 Schema 字段映射只给警告，Agent 必须逐字段人工核对。

## 3. 材料摄取顺序

1. 查看 case/task 指定材料及实际文件，不依据标签猜内容。
2. 若有随案解析文本，检查其覆盖范围、页码和与实际 PDF 的对应关系；无预提取答案层不能成为假设已有答案的理由。
3. 无可用解析时运行 `ingest`，文本文件按 UTF-8 读取，PDF 用 `pdftotext -layout`。
4. 文本层为空、乱码或表格顺序不可靠时，按 resources.yaml 使用 OCR/渲染工具。
5. 所有失败记录真实工具、阶段和错误；同一策略失败两次后停止重复，改用可用替代或保存部分结果。

长论文在预算内优先读题目指定部分、摘要、结论、相关方法/结果、图表和补充材料，并在 `read_scope` 精确记录。只有实际覆盖全文时才写 `full_text`。

## 4. 异常矩阵

| 情况 | 状态与输出 | 可恢复动作 | 禁止行为 |
|---|---|---|---|
| `case.json` 或 `task.md` 缺失 | `failed`；说明缺失路径 | 检查实际输入目录和资源声明 | 编造 case_id 或 output_contract |
| 某论文文件缺失/不可读 | `partial` 或 `unable_to_determine`；`material_missing` | 处理其他材料，指出需补文件 | 写成“论文未报告” |
| 扫描 PDF 无文本层 | 有 OCR 则继续并标 OCR 不确定；无则 partial | 使用声明的 OCR，人工接管具体页 | 根据题名或常识补正文 |
| PDF 工具不存在 | 记录 `tool_failure` 和实际错误 | 使用平台已声明替代；不静默安装 | 声称解析成功 |
| 原文无法访问 | `unable_to_determine`；记录已尝试范围 | 使用用户实际提供的其他版本 | 仅凭摘要回答全文问题 |
| 表格文本错序 | `partial` 或限定具体值 uncertain | 渲染页面，按行列复核 | 按错序文本拼接数值 |
| 证据跨图/表/正文 | 多 evidence，`all_required`；必要时 indirect | 渲染相关页并记录每段位置 | 拼成单一连续 quote |
| 找不到支撑片段 | assertion `unsupported`，answer 标证据不足 | 扩大实际阅读范围一次并记录 | 用相似句冒充证据 |
| 断言与证据冲突 | assertion `contradicted` 或 conflict unresolved | 保留双方并检查条件/版本 | 删除不利证据 |
| 元数据缺失 | 字段 null/空数组 + `metadata_missing` | 只从实际材料补录 | 猜 DOI、作者、年份 |
| 契约字段未知 | 业务值用允许空值，状态 partial | 人工核对字段说明 | 编造科学值通过类型检查 |
| 输出校验错误 | 保存错误报告并修正 | 按路径逐项修复后重跑 | 删除校验报告或宣称通过 |
| 预算接近上限 | 保留已完成结果，降级未完成项 | 优先原题答案和关键证据 | 为附加结构牺牲必需交付 |

## 5. 任务类型适配

### 解析/提取

严格提取指定字段，保留原始名称、值、单位和条件。`task_answers.answer` 可使用契约要求的对象或数组；每个关键提取值链接证据。未出现字段标 not_reported，不填默认值。

### 翻译

先满足目标语言与范围。术语、否定、被动、比较和不确定语气保持一致；数值和单位不变。译文中的关键科学命题链接原语言证据。无法辨认处保留标记并说明，不“顺畅化”掉不确定性。

### 问答

直接回答每个子问题，再列证据。区分“原文回答”“基于多条原文的有限推论”“材料未报告”。需要计算时保留实际表达式、输入值和证据位置。

### 核验

将待核验命题与论文断言区分。若材料反驳待核验命题，可保存该命题为 `status=contradicted`，其 evidence 使用 `support=contradicts`；回答明确“原文反驳”，而不是把反驳证据误标为 direct support。证据不足与反驳不可混用。

### 知识结构化

以 canonical assertions/evidence/sources 为主，保持受控关系和完整限定。若要求 JSON-LD、RDF 或其他形态，按任务目标序列化；没有签名和发布步骤时不得声称已是正式网络 Nanopublication。

## 6. 可编辑产物与预览

默认只交付 JSON、校验报告和 Markdown 审阅表。若任务明确要求 PPTX、DOCX、可编辑图或幻灯片：

- 每页/每对象的关键结论保留 assertion_id 和 evidence 页级映射；
- 讲稿或备注只写实际材料支持的内容；
- 使用实际 Office/渲染工具生成 PDF/PNG；
- 检查页数、文件非空、渲染成功和关键页可读性；
- 渲染失败时保留可编辑源文件并报告真实错误，不能用占位图声称预览。

## 7. 预算与保存策略

平台限制 64 次模型请求、900 秒和单次响应 token 上限。采用增量保存：契约初稿 → corpus → 覆盖矩阵 → 每批回答/断言 → 校验 → 修复。不要一次性等待整篇论文和所有结构完成才写 output。

优先顺序：原契约必需字段与直接答案 > 关键证据和页码 > 不确定性 > 附加结构与美化。平台负责正式对照、重复运行和原生轨迹，本 Skill 不生成对照成绩或伪日志。
