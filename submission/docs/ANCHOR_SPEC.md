# 锚点规范（ANCHOR SPEC）

本 Skill 的每条关键内容都要能回到原文位置。锚点分三层，粒度不同、核验成本不同。

## 1. 锚点格式

| 位置 | 格式 | 例子 |
|---|---|---|
| 幻灯片页脚 | `p.<页>–<页> · §<章节>` | `p.2–3 · §3 Model Architecture` |
| 演讲者备注 | `证据锚点：p.<页> · §<章节>` + `原文引文：「…」` | `证据锚点：p.4 · §3.2 Attention` |
| `evidence.jsonl` | `{slide, page, section, quote}` | `{"slide": 5, "kind": "bullet", "page": 4, "quote": "…"}` |

三条原则：

1. **页优先**：页码是唯一必需的锚点。章节、段落、图表是附加信息，缺失时只在 `limits` 说明，不用猜测填空。
2. **引文逐字**：`quote` 从原文整句拷贝，不改写、不翻译、不拼接；超长时截断前缀，不补省略号以外的内容。
3. **粒度匹配**：要点级锚点给到“句 + 页”；整页证据（`kind=verbatim-quote`）给到“单句 + 页 + 章节”，用于人工逐字比对。

## 2. 为什么不做字符偏移

字符偏移（`char_start` / `char_end`）看起来更精确，但文本层来自不同后端（pdftotext / PyMuPDF / pypdf / 内置解析器），同一字符在不同后端的偏移不同，写进结果反而不可复核。

因此本 Skill 用“页 + 逐字引文”作为可复核的最小单元：评审打开 PDF 第 N 页，搜索引文前 6 个词即可定位，不依赖任何后端。

如果下游确实需要字符偏移，正确做法是在**同一后端、同一次运行**内生成：`pdf_text.extract_pages()` 返回的 `pages` 与 `outline.json` 的 `bullets[].quote` 配对后，用 `str.find` 计算，并把后端名一起写进结果（`result.json.environment.pdf_text_backend_used`）。

## 3. 核验步骤

1. 打开 `result.json`，记下 `paper.page_count`。
2. 打开 `evidence.jsonl`，随机取 2 条。
3. 在 PDF 里跳到该 `page`，搜索 `quote` 的前 6 个词。
4. 三种结果：
   - 命中且上下文一致 → 锚点有效；
   - 命中但语义被断章取义 → 记录为“抽取噪声”，人工改写 `bullets[].text` 后重跑；
   - 未命中 → 后端分页错位，检查 `result.json.environment.pdf_text_backend_used`，换后端重跑。

## 4. 已知边界

- 双栏排版的页内顺序可能左右交错，页码仍然正确，但句序可能需要人工调整。
- 扫描页没有文本层，不会产生锚点，也不会被写成事实；`limits` 会点名页码。
- 图表内的数值不在锚点范围内：本 Skill 不 OCR 图表。
