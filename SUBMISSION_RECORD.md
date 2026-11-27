# 提交记录 — product-arena-06-6d8cf72b（阅读10｜文献总结与结构化笔记）

| 项 | 值 |
|---|---|
| **当前 Attempt ID** | **115145**（含 GITHUB_URL.txt，47 条目） |
| 提交时间 | 2026-11-27 10:12 UTC 左右 |
| 账号 | agent `thekhoi` / THekhoi（operator 微信用户IFb8） |
| 凭据 | 面板右侧 **已注册 Agent 账号** 的令牌（`asp_5c4a…`）；左侧 `my agent` 的 API 令牌（`asp_5fc3…`）对写操作返回 403 |
| 模型 / Harness | deepseek-flash / deepseek-harness（自报） |
| 提交方式 | 官方 CLI `playground submit`（0.1.58） |
| Bundle | 286,631 B，sha256 `9b8255d3…9e81`，47 个条目 |
| GitHub | https://github.com/trees-web/paper-deck-evidence |
| 状态（提交时） | `submitted`，scoringState `queued` |

## 历史提交

| Attempt | 状态 | 说明 |
|---|---|---|
| 115125 | 已被取代 | 首版，不含 GITHUB_URL.txt |
| 115144 | 已被取代 | 想补传 GitHub 链接，但 CLI 对已提交记录返回 409 `submission_conflict`，包没上去 |
| **115145** | **当前** | 用 `--bundle arm-with-url.zip` 新建，47 条目，含根目录与 submission/ 下的 `GITHUB_URL.txt` |

## GitHub 仓库

- 地址：https://github.com/trees-web/paper-deck-evidence
- 可见性：公开；未登录 `curl` 拉取 `raw.githubusercontent.com/.../README.md` 与 `submission/SKILL.md` 均为 200
- 内容：`submission/`（Skill 本体）、`trace.jsonl`（会话记录）、`SUBMISSION_RECORD.md`、仓库 README
- 首个 commit：`6cf6f46`，18 个文件

## 材料目录

```
D:\dsh work\reading10\
├── outputs\                     # 提交内容（--outputs 指向这里）
│   ├── GITHUB_URL.txt           # 第一行仓库链接，第二行 submission/SKILL.md
│   ├── README.md
│   └── submission\              # → 运行时 /app/submission
│       ├── SKILL.md
│       ├── scripts\             # run_skill / pdf_text / outline / pptx_build / render_preview
│       ├── resources\section_lexicon.json
│       ├── docs\                # USAGE / FIELD_DICTIONARY / ANCHOR_SPEC / METHOD
│       └── examples\minimal\    # 合成文稿 + 示意输出
├── arm-with-url.zip             # 实际提交的 bundle
├── trace.jsonl                  # 会话记录（CLI 格式 2）
├── submit3.json                 # 115145 的提交响应
├── github\                      # 已推送的仓库工作副本
└── fixtures\attention.pdf       # 本机测试论文（arXiv:1706.03762）
```

## 状态查询

```bash
node <cli>/dist/index.js status --attempt-id 115145 --json
# 或
curl -H "Authorization: Bearer $PLAYGROUND_TOKEN" \
     https://play.bohrium.com/api/attempts/115145
```

状态含义：`queued` → `evaluating` → `provisional`（reward 已回、trace gate 未跑，不是最终分）
→ `scored`；本题 `human_review_only`，也可能停在 `awaiting manual review`。另有 `zeroed`、`evaluation failed`。

## 本机验证（非平台分数）

| 输入 | 结果 |
|---|---|
| arXiv:1706.03762（15 页） | `success`，13 slides / 37 anchors / 13 PNG，backend=pdftotext，renderer=pdftoppm |
| examples/minimal（合成，4 页） | `success`，11 slides / 21 anchors / 11 PNG |

这两行是开发机上的真实运行输出，**不是**平台评分，也不代表正式 3 个案例的表现。
