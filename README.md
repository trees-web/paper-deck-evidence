# paper-deck-evidence

把一篇论文组织成**可编辑的学术 PPT**，同时保留**页级证据映射**、**讲稿/备注**与**真实渲染预览**。

参赛作品：玻尔产品周赛 · 北化分站赛第一期 · 阅读10｜文献总结与结构化笔记
挑战 ID：`product-arena-06-6d8cf72b`

## 它解决什么

普通摘要把论文压成一段话，读起来顺，但没法回答“这句出自第几页、哪一节”。
这个 Skill 在生成幻灯片的同时把这条路径固定下来：

| 维度 | 做法 |
|---|---|
| 对得上 | 按论文**自身的编号标题**切章节，不套通用模板 |
| 留得住 | 论文卡片四字段：研究问题 / 数据与方法 / 主要发现 / 局限 |
| 找得回 | 每条要点带 `page` + `section` + 逐字引文，写进页脚、备注与 `evidence.jsonl` |
| 用得上 | 输出可编辑 PPTX + JSON，改完措辞重跑即可更新锚点 |

## 一次调用

```bash
python3 submission/scripts/run_skill.py --input /input --output /app/output --work /app/work
```

产出：`deck.pptx`（原生文本框 + notesSlide）、`evidence.jsonl`、`outline.json`、
`previews/deck.pdf` + `previews/preview-NN.png`、`result.json`。

依赖：Python ≥3.8 标准库；文本层用 `pdftotext`/PyMuPDF/pypdf（有其一即可，否则内置解析器）；
渲染用 LibreOffice + `pdftoppm`（缺失则降级为 partial 并写明原因）。

## 目录

```
submission/
├── SKILL.md               # Skill 说明：用途、调用、输入输出、异常、限制
├── scripts/               # run_skill / pdf_text / outline / pptx_build / render_preview
├── resources/             # 章节词表（可换学科，不必改代码）
├── docs/                  # USAGE / FIELD_DICTIONARY / ANCHOR_SPEC / METHOD
└── examples/minimal/      # 合成文稿 + 示意输出（非正式案例）
trace.jsonl                # 开发过程的会话记录（CLI trace 格式 2）
SUBMISSION_RECORD.md       # 平台提交记录（Attempt ID、bundle 哈希、状态查询）
```

## 本地实测

| 输入 | 输出 |
|---|---|
| `Attention Is All You Need`（arXiv:1706.03762，15 页） | `success`，13 页幻灯片，37 条页级锚点，13 张 PNG |
| `examples/minimal`（合成文稿，4 页） | `success`，11 页幻灯片，21 条锚点，11 张 PNG |

这两行是开发机上的真实运行输出，**不是平台评分**；正式案例由平台提供并评分。

## 诚实说明

- 本仓库不含任何正式案例的答案、分数或对照白板——题面要求由平台生成。
- `examples/minimal` 是合成文稿，输出已标注 `example: true`。
- 平台评测状态见 `SUBMISSION_RECORD.md`，未出分前不声称任何成绩。
