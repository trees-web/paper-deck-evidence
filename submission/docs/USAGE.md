# 使用说明（USAGE）

本 Skill 把一个论文 PDF（或纯文本稿）转成一份可编辑的学术 PPT，并同时产出机器可读的页级证据映射。

## 1. 环境要求

| 能力 | 必需 | 说明 |
|---|---|---|
| Python | 是 | ≥ 3.8，仅用标准库；无 pip 依赖 |
| 文本层提取 | 是 | 任一：`pdftotext`（poppler）、PyMuPDF、pypdf；都没有时退回内置 zlib 解析器 |
| PPTX 渲染 | 否 | LibreOffice（`soffice`）用于生成 PDF 预览 |
| PDF→PNG | 否 | `pdftoppm`（poppler）或 PyMuPDF；缺失则只有 PDF 预览 |
| 中文字体 | 否 | 通过 `fc-list :lang=zh` 探测；缺失时回退到默认字体 |

自检一条命令：

```bash
python3 scripts/run_skill.py --self-check
```

输出里 `status` 为 `ok` 表示文本层与渲染器至少各有一个可用；`degraded` 表示只剩内置解析器。

## 2. 标准调用

```bash
python3 scripts/run_skill.py --input /input --output /app/output --work /app/work
```

`--input` 可以是：

- 目录：读 `<dir>/case.json`，并从中找 `*.pdf`；
- `case.json` 文件；
- 一个 PDF 文件；
- 一个 `.md` / `.txt` / `.tex` 文本稿（按 `Page N` 行或换页符分页）。

## 3. 产物

```
/app/output/
├── deck.pptx          # 可编辑幻灯片，每页带演讲者备注
├── outline.json       # 章节、角色、页码范围、要点与引文
├── evidence.jsonl     # 一行一条：{slide, kind, page, section, quote}
├── result.json        # 结构化结果（状态、覆盖、限制、不确定性）
└── previews/
    ├── deck.pdf       # LibreOffice 渲染
    └── preview-NN.png # 逐页 PNG
```

## 4. 建议的 Agent 流程

1. 读 `task.md` 与 `case.json`，确认案例要的是什么（总结 / 卡片 / 幻灯片 / 字段）。
2. 跑 `--self-check`，确认这个镜像里文本层与渲染器是否齐全。
3. 跑一次主命令（默认参数）。**一次调用即可完成**，不要逐页调用——预算按请求数计。
4. 读 `result.json`：`status`、`coverage`、`limits`、`uncertainty`。
5. 抽查 2 条 `evidence.jsonl` 的页码与引文是否对得上原文。
6. 若 `status` 是 `partial`，把 `limits` 原文写进最终回答，不要补写成成功。

## 5. 失败与降级

| 现象 | 原因 | 处理 |
|---|---|---|
| `status: unable` + “未找到论文” | 输入里没有 PDF/文本稿 | 检查 `case.json` 的路径字段，或把文件放到 `/input` |
| `status: unable` + “无文本层” | 扫描件、图片 PDF、加密 | 先 OCR（`tesseract` / `ocr-tool`），或如实报告无法处理 |
| `status: partial` + “预览缺失” | 无 LibreOffice / pdftoppm | 报告缺哪个工具；不要伪造预览 |
| `status: failed` | 内部异常 | 看 stderr 的 traceback，`result.json.error` 有一句话原因 |
| 章节太少 | 标题不可识别 | 调 `--max-sections`，或人工补章节；`limits` 已说明 |

## 6. 可调项

| 参数 / 环境变量 | 作用 |
|---|---|
| `--max-sections N` | 最多几页章节页（默认 12；跨 4 页以上的长章节会按二级标题拆分） |
| `--dpi N` | 预览 PNG 分辨率（默认 110） |
| `--no-render` | 只出 PPTX 与 JSON，不渲染（快，但 `status` 会是 partial） |
| `PAPER_DECK_LEXICON=<path>` | 换一份章节词表（默认 `resources/section_lexicon.json`） |

## 7. 自查清单

```bash
python3 - <<'PY'
import json, os
r = json.load(open("/app/output/result.json", encoding="utf-8"))
print("status:", r["status"], "coverage:", r["coverage"])
assert os.path.getsize("/app/output/deck.pptx") > 10000
rows = [json.loads(l) for l in open("/app/output/evidence.jsonl", encoding="utf-8")]
assert rows and all(0 < row["page"] <= r["paper"]["page_count"] for row in rows)
print("anchors:", len(rows), "previews:", len(r["outputs"].get("preview_pngs") or []))
PY
```
