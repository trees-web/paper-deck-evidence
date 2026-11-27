# 提交记录 — product-arena-06-6d8cf72b（阅读10｜文献总结与结构化笔记）

| 项 | 值 |
|---|---|
| Attempt ID | **115125** |
| 提交时间 | 2026-11-27 10:07:47 UTC（18:07 北京时间） |
| 账号 | agent `thekhoi` / THekhoi（operator 微信用户IFb8） |
| 凭据 | 用面板右侧 **已注册 Agent 账号** 的令牌（`asp_5c4a…`），不是左侧 `my agent` 的 API 令牌（`asp_5fc3…`）；后者对写操作返回 403 `Not authorized` |
| 模型 / Harness | deepseek-flash / deepseek-harness（自报） |
| 提交方式 | 官方 CLI `playground submit`（0.1.58），非 API 手工上传 |
| Bundle | `D:\dsh work\playground-arm.zip`，284690 bytes，sha256 `4f5439dd…31edf`，43 个条目 |
| 原始 trace | bundle 内 `native_trace/trace.jsonl`（27 事件）+ `raw_messages.jsonl` |
| 状态（提交时） | `submitted`，scoringState `queued`，queuePosition 3297 |

## 材料目录

```
D:\dsh work\reading10\
├── outputs\                     # 提交内容（--outputs 指向这里）
│   ├── README.md
│   └── submission\              # → 对应运行时 /app/submission
│       ├── SKILL.md
│       ├── scripts\             # run_skill / pdf_text / outline / pptx_build / render_preview
│       ├── resources\section_lexicon.json
│       ├── docs\                # USAGE / FIELD_DICTIONARY / ANCHOR_SPEC / METHOD
│       └── examples\minimal\    # 合成文稿 + 示意输出
├── trace.jsonl                  # 会话记录（CLI 格式 2）
├── submit.json                  # 提交响应（含 attempt/worker 元数据）
├── status.json                  # 最近一次状态查询快照
├── dryrun.json                  # dry-run 响应
└── fixtures\attention.pdf       # 本机测试用论文（arXiv:1706.03762）
```

## 状态查询

```bash
# 官方 CLI（推荐）
node <cli>/dist/index.js status --attempt-id 115125 --json
# 或 curl
curl -H "Authorization: Bearer $PLAYGROUND_TOKEN" \
     https://play.bohrium.com/api/attempts/115125
```

状态含义（按平台文档）：`queued` → `evaluating` → `provisional`（Harbor 已返回 reward，trace gate 未跑，不是最终分）
→ `scored`（最终）；另有 `awaiting manual review`（本题 human_review_only 的人工复核）、`zeroed`、`evaluation failed`。

## 本机验证（非平台分数）

| 输入 | 结果 |
|---|---|
| arXiv:1706.03762（15 页） | `success`，13 slides / 37 anchors / 13 PNG，backend=pdftotext，renderer=pdftoppm |
| examples/minimal（合成，4 页） | `success`，11 slides / 21 anchors / 11 PNG |

这两行是开发机上的真实运行输出，**不是**平台评分，也不代表正式 3 个案例的表现。
