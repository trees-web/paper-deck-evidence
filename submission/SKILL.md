---
name: paper-deck-evidence
description: 把一篇论文 PDF 组织成可编辑的学术 PPT，并保留页级证据映射、讲稿备注与真实渲染预览。适用于需要“文献总结 / 结构化笔记 / 论文卡片 / 章节摘要 / 汇报幻灯片”的案例：给出论文 PDF，产出 deck.pptx（原生文本框，可直接改）、evidence.jsonl（slide→页码→逐字引文）、outline.json、previews/（PDF + PNG）与 result.json。Trigger on 论文转 PPT、文献汇报、结构化笔记、paper to slides、reproduce notes from a paper.
---

# 论文 → 可编辑学术 PPT（页级证据）

把一个论文 PDF 变成一份**能改、能讲、能查证**的幻灯片：
每个章节一页对应论文自身章节顺序；每页备注写出页码、章节与逐字引文；
另出一份 `evidence.jsonl` 做机器可读的 slide→page→quote 映射；
并用 LibreOffice/poppler 真实渲染出 PDF 与逐页 PNG 供人工检查。

## 何时使用

- 案例给了一份论文 PDF，要求总结、做笔记、做卡片、做汇报或做幻灯片。
- 需要“每条结论都能回到原文位置”，而不是一段压缩摘要。
- 论文是英文或中文，正文可提取文字（扫描件需先 OCR，见“异常处理”）。

**不适用**：图像为主的论文（整篇扫描）、要求逐图复现数值的实验型任务、需要发表级排版的长文档。

## 一次调用

```bash
python3 /skills/weekly-skill/scripts/run_skill.py \
    --input /input \
    --output /app/output \
    --work /app/work
```

常用参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--input` | `/input` | 目录（内含 `case.json` 与 PDF）、`case.json` 路径，或直接给 PDF |
| `--output` | `/app/output` | 交付目录；不存在会创建 |
| `--work` | `/app/work` | 临时目录（渲染中间文件） |
| `--max-sections` | `12` | 最多生成多少个章节页（跨 4 页以上的长章节按二级标题拆分） |
| `--dpi` | `110` | 预览 PNG 分辨率 |
| `--no-render` | 关 | 跳过渲染（无 LibreOffice 时用，结果会标 partial） |
| `--self-check` | — | 只打印环境自检，不处理论文 |
| `--json` | 关 | 额外把 result.json 打到 stdout |

先自检（可选，1 次调用）：

```bash
python3 /skills/weekly-skill/scripts/run_skill.py --self-check
```

输出示例：

```json
{"python": "3.11.8", "pdf_text_backend": "pdftotext", "renderer": "pdftoppm",
 "ea_font": "Noto Sans CJK SC", "status": "ok"}
```

## 输入

| 输入 | 必需 | 说明 |
|---|---|---|
| 论文 PDF | 是 | `case.json` 里任何以 `.pdf` 结尾的路径值，或 input 目录下找到的第一个 `.pdf` |
| `case.json` | 建议 | 读取 `case_id` 与 `output_contract`；字段名不固定，脚本按键名与后缀递归查找 |
| `task.md` | 否 | 案例说明；脚本不解析它，由 Agent 阅读后决定是否调整参数 |

脚本不假设 PDF 的文件名，也不根据领域标签编造内容：一切论断都取自 PDF 文本层。

## 输出

| 文件 | 内容 |
|---|---|
| `deck.pptx` | 可编辑 PPTX：标题页、论文卡片（每字段 2–3 条带页码）、关键数值与条件、逐章节页、逐字证据页、边界页、复用页；每页有演讲者备注 |
| `outline.json` | 章节、角色、页码范围、每条要点的页码与引文 |
| `evidence.jsonl` | 每行 `{slide, kind, page, section, quote}`，slide→原文的机器可读映射 |
| `previews/deck.pdf` | LibreOffice 渲染的 PDF |
| `previews/preview-NN.png` | 逐页 PNG（poppler `pdftoppm` 或 PyMuPDF） |
| `result.json` | 结构化结果：`case_id`、`status`、`outputs`、`coverage`、`limits`、`uncertainty`、`changes` |

`result.json` 的 `status`：`success`（含预览）/ `partial`（有产物但缺预览或缺章节）/ `unable`（无 PDF 或无可提取文本）/ `failed`（内部错误，附 traceback 位置）。

`output_contract`：若 `case.json` 带该字段，原样记录到 `result.json.output_contract`，并把键名列入
`unresolved_contract_fields`，由 Agent 按案例要求补齐；脚本不臆造契约里没有的字段值。

## 工作流程（脚本内部）

1. **定位输入**：解析 `case.json`，找到 PDF；找不到就写 `status: unable` 并说明。
2. **按页取文**：`pdftotext -layout` → PyMuPDF → pypdf → 内置 zlib 解析器，逐级降级；每页文本保持页号。
3. **章节切分**：按行建模，识别编号标题（`1`、`3.2`、`3.2.1`）与规范章节名（Abstract/Introduction/Method…），
   一节只取“本节标题到下一个同级标题”之间的文本，避免子节要点在父节里重复。
4. **要点抽取**：句级打分（含发现性表述、数值、局限词、句子长度），按原文顺序取 4 条，回填页码与逐字引文。
5. **生成 PPTX**：纯标准库写 OOXML，全部为原生文本框与矩形（可编辑），每页写 notesSlide 备注（讲稿 + 锚点 + 引文）。
6. **渲染预览**：LibreOffice 转 PDF，再 `pdftoppm`/PyMuPDF 转 PNG；缺工具就如实降级并在 `limits` 写明。

## 异常处理

| 情况 | 脚本行为 | Agent 该做什么 |
|---|---|---|
| 找不到 PDF | `status: unable`，`limits` 说明 | 检查 `case.json` 路径，或把 PDF 放到 `/input` |
| 扫描件 / 无文本层 | `status: unable`，不生成误导性笔记 | 先 OCR（`tesseract`/`ocr-tool`）再重跑，或如实报告 |
| 章节识别不到 | 退化为“Full text”单节，页码锚点仍有效 | 在 `result.json.limits` 如实标注，人工补章节 |
| 渲染缺 LibreOffice/poppler | `status: partial`，保留 PDF（若有）无 PNG | 报告缺哪个工具，不要伪造预览 |
| PDF 加密 | 尝试空口令，失败则 `unable` | 报告权限受限，请提供解密副本 |
| 超长论文 | 只取前 `--max-sections` 节，`coverage` 反映全貌 | 需要更多章节时调大参数 |

## 自查（交付前跑一次）

```bash
python3 /skills/weekly-skill/scripts/run_skill.py --input /input --output /app/output
python3 - <<'PY'
import json, os
r = json.load(open("/app/output/result.json", encoding="utf-8"))
print(r["status"], r["coverage"])
assert os.path.exists("/app/output/deck.pptx")
lines = [json.loads(l) for l in open("/app/output/evidence.jsonl", encoding="utf-8")]
assert lines, "evidence.jsonl empty"
assert all(0 < l["page"] <= r["paper"]["page_count"] for l in lines), "page anchor out of range"
print("anchors ok:", len(lines))
PY
```

检查清单：

- [ ] `result.json.status` 与实际产物一致（有 PNG 才写 `success`）。
- [ ] `evidence.jsonl` 每行页码落在 `paper.page_count` 内。
- [ ] 抽查 2 条引文：按 `page` 打开 PDF，逐字比对。
- [ ] `previews/` 里有 PDF 与逐页 PNG；没有就在 `limits` 说明原因。
- [ ] 不把示例输出当正式案例结果。

## 限制

- 章节切分与要点挑选是**规则驱动**，不做语义改写；跨栏排版、公式、图表数值不在抽取范围。
- 引文截断到 400 字符，超出部分用原句前缀，不拼接。
- 中文论文按相同规则处理，章节名支持“摘要/引言/方法/实验/结果/结论/局限”。
- 字体按环境探测（`fc-list`），缺失时回退；预览效果取决于镜像里的字体集合。

## 文件结构

```
submission/
├── SKILL.md                      # 本文件：用途、调用、输入输出、异常
├── scripts/
│   ├── run_skill.py              # 唯一入口：case → deck → previews → result.json
│   ├── pdf_text.py               # 按页取文（pdftotext / PyMuPDF / pypdf / 内置）
│   ├── outline.py                # 章节切分、要点抽取、锚点回填
│   ├── pptx_build.py             # 纯标准库 OOXML 写 PPTX（含 notesSlide）
│   └── render_preview.py         # LibreOffice → PDF → PNG
├── resources/
│   └── section_lexicon.json      # 章节词表（可换学科，不必改代码）
├── docs/
│   ├── USAGE.md                  # 完整调用步骤、依赖、失败处理、自查
│   ├── FIELD_DICTIONARY.md       # result/outline/evidence 字段含义
│   ├── ANCHOR_SPEC.md            # 锚点格式、核验步骤、为什么不做字符偏移
│   └── METHOD.md                 # 方法选择与取舍
└── examples/minimal/             # 最小示例（合成文稿，非正式案例）
```

## 最小示例

`examples/` 下有可直接跑的最小输入（合成论文，**不是正式案例**）：

```bash
python3 scripts/run_skill.py --input examples/minimal/case.json \
    --output /tmp/deck-demo --work /tmp/deck-work --no-render
```

预期（示意，非评分结果）：

```
[paper-deck] partial: 5 slides, 9 anchors, 0 previews -> /tmp/deck-demo/deck.pptx
```

`examples/minimal/expected.result.snippet.json` 是这次运行的**示意输出片段**，已标注 `example: true`。
