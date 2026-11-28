# 字段字典（FIELD DICTIONARY）

`result.json`、`outline.json`、`evidence.jsonl` 三个文件的字段含义。所有坐标以 1 为起始。

## result.json

| 字段 | 类型 | 含义 |
|---|---|---|
| `case_id` | string | 案例标识，取自 `case.json` 的 `case_id`/`id`，缺失时用目录名 |
| `status` | enum | `success` / `partial` / `unable` / `failed` |
| `skill.name` / `skill.version` | string | 生成本结果的 Skill 标识与版本 |
| `generated_at` | string | UTC 时间戳 |
| `environment` | object | 自检快照：Python 版本、文本层后端、渲染器、字体 |
| `input` | object | `case_dir`、`paper`、`kind`（pdf/text）、`source`（怎么找到的） |
| `outputs` | object | 产物绝对路径：`deck_pptx`、`outline_json`、`evidence_jsonl`、`preview_pdf`、`preview_pngs` |
| `paper` | object | `title`、`authors`、`venue`、`page_count`、`sections[]`（heading/role/page/page_end） |
| `coverage` | object | `sections`、`anchored_bullets`、`total_bullets`、`pages_with_text`、`pages_total` |
| `evidence` | object | `count`、`slide_count`、`format`、`renderer` |
| `limits` | string[] | 明确的能力边界与降级原因（评审先看这里） |
| `uncertainty` | string[] | 抽取层面的不确定项（文本输入无分页、后端降级等） |
| `changes` | string[] | 这次运行依次做了什么，供复核 |
| `output_contract` | object | 原样转发 `case.json.output_contract`，不改写 |
| `unresolved_contract_fields` | string[] | 契约里脚本没有自动填充的键，需 Agent 按案例补齐 |
| `error` | string | 仅 `status=failed` 时出现 |

## outline.json

| 字段 | 含义 |
|---|---|
| `title` / `authors` / `venue` | 首页元数据；识别不到就是空串，不猜测 |
| `page_count` | PDF 页数（文本稿为分页段数） |
| `sections[]` | 按论文顺序排列：`id`、`heading`、`role`、`page`、`page_end`、`bullets[]` |
| `sections[].role` | `abstract`/`introduction`/`related`/`method`/`experiment`/`discussion`/`conclusion`/`limitation`/`other` |
| `bullets[].text` | 幻灯片上显示的句子（≤260 字符） |
| `bullets[].quote` | 逐字引文（≤400 字符），用于核对 |
| `bullets[].page` | 该句所在页码 |
| `card` | 论文卡片四字段：`research_question`、`data_and_method`、`findings`、`limitations`，每字段最多 2–3 条 |
| `facts[]` | 量化事实：`value`（原文中的数值+单位）、`text`、`page`、`section`、`role`、`quote`；最多 8 条 |
| `coverage` | 与 `result.json.coverage` 相同，另含 `headings_detected` |
| `lexicon` | 这次用的章节词表来源 |
| `limits` | 与 `result.json.limits` 相同 |

## evidence.jsonl

每行一个 JSON 对象，字段：

| 字段 | 含义 |
|---|---|
| `slide` | 幻灯片序号（1 起始，与 `preview-NN.png` 一致） |
| `kind` | `card`（论文卡片字段）/ `bullet`（章节要点）/ `fact`（量化事实）/ `verbatim-quote`（整页引文） |
| `value` | 仅 `kind=fact`：原文中的数值与单位（如 `28.4 BLEU`） |
| `field` | 仅 `kind=card`：`research_question` 等 |
| `page` | 原文页码 |
| `section` | 所属章节标题（可能为空） |
| `role` | 仅 `kind=bullet`：章节角色 |
| `quote` | 逐字引文，用于与原文比对 |

约束：`page` 必须落在 `[1, paper.page_count]`；`quote` 必须是原文子串（脚本按整句拷贝，不改写）。
