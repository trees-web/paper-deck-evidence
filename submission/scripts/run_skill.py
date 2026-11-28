#!/usr/bin/env python3
"""Entry point of the paper-deck skill.

    python3 run_skill.py --input /input/case.json --output /app/output

Reads the case (paper PDF + task), extracts page-anchored evidence, writes an
editable .pptx with speaker notes, renders real PDF/PNG previews, and reports
a structured result.json.  Every stage degrades to an honest partial result
instead of failing silently.

Exit codes
----------
0  success or partial (result.json written)
2  no usable input (result.json written with status "unable")
3  unexpected internal error (traceback on stderr, result.json still attempted)
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import sys
import traceback
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import outline as outline_mod  # noqa: E402
import pdf_text  # noqa: E402
import pptx_build  # noqa: E402
import render_preview  # noqa: E402

SKILL_NAME = "paper-deck-evidence"
SKILL_VERSION = "1.1.0"

ROLE_LABEL = {
    "abstract": "摘要",
    "introduction": "引言",
    "related": "相关工作",
    "method": "方法",
    "experiment": "实验与结果",
    "discussion": "讨论",
    "conclusion": "结论",
    "limitation": "局限",
    "other": "正文",
}

CJK_FONTS = [
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Source Han Sans SC",
    "WenQuanYi Zen Hei",
    "WenQuanYi Micro Hei",
    "Microsoft YaHei",
    "SimHei",
    "PingFang SC",
]


def detect_ea_font() -> tuple[str, str]:
    """Pick an installed CJK-capable font; report the evidence for the choice."""
    try:
        listing = shutil.which("fc-list")
        if listing:
            import subprocess

            out = subprocess.run([listing, ":lang=zh", "family"], capture_output=True, timeout=30, check=False)
            families = {line.strip().split(",")[0] for line in out.stdout.decode("utf-8", "replace").splitlines() if line.strip()}
            for font in CJK_FONTS:
                if font in families:
                    return font, f"fc-list reported {len(families)} zh families"
            if families:
                return sorted(families)[0], "first fc-list zh family"
    except Exception:  # noqa: BLE001
        pass
    if platform.system() == "Windows":
        return "Microsoft YaHei", "Windows default CJK font"
    return "Noto Sans CJK SC", "assumed Linux CJK font (not verified)"


def load_case(input_path: str | None) -> tuple[dict, str, list[str]]:
    """Return (case_dict, base_dir, warnings)."""
    warnings: list[str] = []
    if not input_path:
        for candidate in ("/input/case.json", "case.json"):
            if os.path.exists(candidate):
                input_path = candidate
                break
    if not input_path or not os.path.exists(input_path):
        return {}, os.getcwd(), ["case.json not found"]

    if os.path.isdir(input_path):
        base = input_path
        case_file = os.path.join(base, "case.json")
        if os.path.exists(case_file):
            input_path = case_file
        else:
            return {"case_id": os.path.basename(base.rstrip("/\\"))}, base, ["case.json missing in input directory"]

    base = os.path.dirname(os.path.abspath(input_path))
    if input_path.lower().endswith(".pdf"):
        return {"case_id": os.path.splitext(os.path.basename(input_path))[0], "paper": input_path}, base, [
            "input was a PDF, case.json absent"
        ]
    try:
        with open(input_path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        return {}, base, [f"case.json unreadable: {exc}"]
    if not isinstance(data, dict):
        return {"case_id": "unknown", "payload": data}, base, ["case.json is not an object"]
    return data, base, warnings


def find_source(case: dict, base: str, input_path: str | None = None) -> tuple[str | None, str, str]:
    """Locate the paper: a PDF, or a plain-text manuscript as a fallback.

    Returns (path, kind, note) with kind in {"pdf", "text"}.
    """
    if input_path and os.path.isfile(input_path) and input_path.lower().endswith((".md", ".txt", ".tex")):
        return os.path.abspath(input_path), "text", "input file is plain text"

    pdf_path, pdf_note = find_pdf(case, base)
    if pdf_path:
        return pdf_path, "pdf", pdf_note

    search_dirs = [base, "/input"]
    for directory in search_dirs:
        if not directory or not os.path.isdir(directory):
            continue
        for name in sorted(os.listdir(directory)):
            if name.lower().endswith((".md", ".txt", ".tex")):
                return os.path.abspath(os.path.join(directory, name)), "text", f"text manuscript: {name}"
    return None, "none", pdf_note


PAGE_MARK = re.compile(r"^\s*(?:-{2,}|={2,})?\s*(?:page|p\.)\s*(\d{1,3})\s*(?:-{2,}|={2,})?\s*$", re.I)


def text_pages(path: str) -> tuple[list[str], dict]:
    """Split a plain-text manuscript into pseudo pages."""
    with open(path, "r", encoding="utf-8-sig") as handle:
        text = handle.read()
    if "\f" in text:
        chunks = text.split("\f")
    else:
        chunks = [text]
    pages: list[str] = []
    for chunk in chunks:
        current: list[str] = []
        for line in chunk.splitlines():
            match = PAGE_MARK.match(line)
            if match:
                pages.append("\n".join(current))
                current = []
            else:
                current.append(line)
        pages.append("\n".join(current))
    # Text before the first "Page 1" marker is the title block, not a page of its own.
    if len(pages) > 1 and len(pages[0].strip()) < 200:
        pages[1] = pages[0] + "\n" + pages[1]
        pages.pop(0)
    pages = [page for page in pages if page.strip()]
    info = {
        "path": os.path.abspath(path),
        "backend": "text",
        "page_count": len(pages),
        "sparse_pages": [],
        "chars_total": sum(len(page.strip()) for page in pages),
        "warnings": [
            "输入是纯文本而非 PDF：页码来自文本里的分页标记；无标记时整篇算第 1 页，锚点仍可定位到该文件段落。"
        ],
    }
    return pages, info


def find_pdf(case: dict, base: str) -> tuple[str | None, str]:
    """Locate the paper PDF: explicit key, any *.pdf string, then the input dir."""
    keys = ("paper", "pdf", "paper_pdf", "document", "file", "path", "input", "source")
    for key in keys:
        value = case.get(key)
        for candidate in _strings(value):
            if candidate.lower().endswith(".pdf"):
                resolved = candidate if os.path.isabs(candidate) else os.path.join(base, candidate)
                if os.path.exists(resolved):
                    return os.path.abspath(resolved), f"case.{key}"

    for candidate in _strings(case):
        if candidate.lower().endswith(".pdf"):
            resolved = candidate if os.path.isabs(candidate) else os.path.join(base, candidate)
            if os.path.exists(resolved):
                return os.path.abspath(resolved), "case (nested)"

    search_dirs = [base]
    for extra in ("/input", os.path.join(base, "materials"), os.path.join(base, "reference")):
        if os.path.isdir(extra) and extra not in search_dirs:
            search_dirs.append(extra)
    for directory in search_dirs:
        try:
            names = sorted(os.listdir(directory))
        except OSError:
            continue
        for name in names:
            if name.lower().endswith(".pdf"):
                return os.path.abspath(os.path.join(directory, name)), f"directory scan: {directory}"
    return None, "no PDF found under the case input"


def _strings(value) -> list[str]:
    out: list[str] = []
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            out.extend(_strings(item))
    elif isinstance(value, list):
        for item in value:
            out.extend(_strings(item))
    return out


def clip(text: str, limit: int = 80) -> str:
    """Cut at a word boundary and mark the cut, so a slide never ends mid-word."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:")
    return (cut or text[:limit]).rstrip(" ,;:") + "…"


def build_deck(outline: dict, case_id: str, ea_font: str, max_sections: int, generated_at: str) -> tuple[pptx_build.Deck, list[dict]]:
    deck = pptx_build.Deck(
        title=outline["title"],
        subtitle=outline.get("authors") or "",
        lang="zh",
        font_ea=ea_font,
    )
    evidence: list[dict] = []
    slide_no = 0

    def note_for(kind: str, page: int, heading: str, quote: str, extra: str = "") -> str:
        lines = []
        if extra:
            lines.append(extra)
        lines.append(f"证据锚点：p.{page} · §{heading}" if heading else f"证据锚点：p.{page}")
        if quote:
            lines.append(f"原文引文：「{quote[:220]}」")
        lines.append("核验方式：按页码打开原文，对照引文确认；数值与单位未做二次计算。")
        return "\n".join(lines)

    meta_bits = [bit for bit in (outline.get("authors"), outline.get("venue"), f"{outline['page_count']} 页") if bit]
    deck.add_title_slide(
        subtitle="  ·  ".join(meta_bits),
        kicker=f"自动生成于 {generated_at} · 由 {SKILL_NAME} v{SKILL_VERSION} 从原文抽取",
        notes=(
            f"讲稿：本报告把《{outline['title']}》组织成 {len(outline['sections'])} 个有证据锚点的章节页。\n"
            "每页备注给出页码、章节与逐字引文，供复核。\n"
            "生成方式为确定性抽取，页级锚点可用于回查原文。"
        ),
    )
    slide_no += 1

    card = outline["card"]
    card_bullets = []
    for label, key in (("研究问题", "research_question"), ("数据与方法", "data_and_method"), ("主要发现", "findings"), ("局限", "limitations")):
        items = card.get(key) or []
        if not items:
            card_bullets.append(f"{label}：原文未单列，未作推测")
            continue
        for item in items[:2]:
            card_bullets.append(f"{label}（p.{item['page']}）：{item['text']}")
            evidence.append(
                {
                    "slide": slide_no + 1,
                    "kind": "card",
                    "field": key,
                    "page": item["page"],
                    "section": item.get("section", ""),
                    "quote": item.get("quote", ""),
                }
            )
    deck.add_bullets_slide(
        "论文卡片",
        card_bullets,
        kicker="Paper card",
        footer=f"p.1–{outline['page_count']}",
        notes=(
            "讲稿：先用四个固定字段把论文压缩成可比较的卡片：研究问题、数据与方法、主要发现、局限。\n"
            "每个字段最多两条，各自带 p.n 指向支撑它的原文页码。\n"
            "字段缺失时保留空位并注明原因，不用模板话术填充。"
        ),
    )
    slide_no += 1

    facts = outline.get("facts") or []
    if facts:
        fact_bullets = [f"{fact['value']}（p.{fact['page']} · {ROLE_LABEL.get(fact['role'], '正文')}）：{clip(fact['text'], 76)}" for fact in facts[:6]]
        deck.add_bullets_slide(
            "关键数值与条件",
            fact_bullets,
            kicker="Quantitative facts",
            footer="从正文句子抽取",
            notes=(
                "讲稿：这些数值全部来自论文正文中已抽取的句子，没有读图、没有换算。\n"
                + "".join(
                    f"{fact['value']} 出自 p.{fact['page']} §{fact['section']}，原文：「{fact['quote'][:150]}」\n"
                    for fact in facts[:6]
                )
                + "引用前请按页码核对数值与单位。"
            ),
        )
        for fact in facts[:6]:
            evidence.append(
                {
                    "slide": slide_no + 1,
                    "kind": "fact",
                    "page": fact["page"],
                    "section": fact["section"],
                    "role": fact["role"],
                    "quote": fact["quote"],
                    "value": fact["value"],
                }
            )
        slide_no += 1

    for section in outline["sections"][:max_sections]:
        bullets = [f"{bullet['text']}（p.{bullet['page']}）" for bullet in section["bullets"]]
        label = ROLE_LABEL.get(section["role"], "正文")
        pages = f"p.{section['page']}–{section['page_end']}" if section["page_end"] != section["page"] else f"p.{section['page']}"
        deck.add_bullets_slide(
            section["heading"],
            bullets,
            kicker=label,
            footer=f"{pages} · §{section['heading']}"[:80],
            notes=(
                f"讲稿：本节对应原文《{section['heading']}》（{pages}），共 {len(bullets)} 条要点。\n"
                + "".join(
                    f"要点 {i + 1} 依据 p.{bullet['page']}，原文：「{bullet['quote'][:160]}」\n"
                    for i, bullet in enumerate(section["bullets"])
                )
                + "如引文与原文不一致，以原文为准并记录该差异。"
            ),
        )
        slide_no += 1
        for bullet in section["bullets"]:
            evidence.append(
                {
                    "slide": slide_no,
                    "kind": "bullet",
                    "page": bullet["page"],
                    "section": section["heading"],
                    "role": section["role"],
                    "quote": bullet["quote"],
                }
            )

    anchor_section = next(
        (s for s in outline["sections"] if s["role"] in ("experiment", "conclusion", "method")),
        outline["sections"][0] if outline["sections"] else None,
    )
    if anchor_section and anchor_section["bullets"]:
        bullet = anchor_section["bullets"][0]
        deck.add_evidence_slide(
            "关键证据原文",
            [
                f"定位：{anchor_section['heading']}（p.{bullet['page']}）",
                f"引文长度 {len(bullet['quote'])} 字符，逐字摘录未改写",
                "该句支撑论文卡片中的结论字段",
            ],
            bullet["quote"],
            f"p.{bullet['page']} · §{anchor_section['heading']}",
            kicker="Verbatim evidence",
            footer=f"p.{bullet['page']}",
            notes=(
                "讲稿：这一页只放逐字引文，方便与原文逐句比对，不做改写和翻译。\n"
                f"位置：p.{bullet['page']}，章节《{anchor_section['heading']}》。\n"
                "若评审需要更强定位，可用同页的其他句子替换，锚点格式不变。"
            ),
        )
        slide_no += 1
        evidence.append(
            {
                "slide": slide_no,
                "kind": "verbatim-quote",
                "page": bullet["page"],
                "section": anchor_section["heading"],
                "quote": bullet["quote"],
            }
        )

    limits = outline.get("limits") or []
    coverage = outline["coverage"]
    limit_bullets = [
        f"覆盖：识别 {coverage['sections']} 个章节，{coverage['anchored_bullets']}/{coverage['total_bullets']} 条要点带页码锚点",
        f"文本页：{coverage['pages_with_text']}/{coverage['pages_total']} 页可提取文字；图表未做数值解析",
    ]
    limit_bullets += [f"限制：{item}" for item in limits[:4]]
    if not limits:
        limit_bullets.append("限制：未发现文本层缺失，但公式与图表内容未纳入笔记")
    deck.add_bullets_slide(
        "边界与不确定性",
        limit_bullets,
        kicker="Limits",
        footer="coverage",
        notes=(
            "讲稿：这一页明确写出机器能判定的部分和仍需人工确认的部分。\n"
            "扫描页、公式、图注数值不在确定性抽取范围内，需要 OCR 或人工核对。\n"
            "把这些边界写出来，是为了让下游使用者知道哪里不能直接引用。"
        ),
    )
    slide_no += 1

    deck.add_bullets_slide(
        "如何继续使用这份笔记",
        [
            "每页备注含页码与逐字引文，可直接回查原文",
            "evidence.jsonl 以 slide → page → quote 映射，可脚本校验",
            "修改论点后重跑同一命令即可再生成，锚点随之更新",
        ],
        kicker="Reuse",
        footer=f"{case_id}",
        notes="讲稿：讲清楚复用手法：改内容→重跑→锚点重新生成；引用前按页码核对。",
    )
    return deck, evidence


def self_check() -> dict:
    renderer, detail = render_preview.find_renderer()
    ea_font, font_evidence = detect_ea_font()
    has_pdftotext = bool(shutil.which("pdftotext"))
    backends = []
    for name, module in (("PyMuPDF", "fitz"), ("pypdf", "pypdf")):
        try:
            __import__(module)
            backends.append(name)
        except Exception:  # noqa: BLE001
            pass
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "pdf_text_backend": "pdftotext" if has_pdftotext else (backends[0] if backends else "builtin-only"),
        "pdf_text_fallbacks": backends,
        "renderer": renderer,
        "renderer_detail": detail,
        "ea_font": ea_font,
        "ea_font_evidence": font_evidence,
        "status": "ok" if (has_pdftotext or backends) else "degraded",
    }


def write_json(path: str, payload: dict) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Paper PDF -> editable academic deck with page-level evidence")
    parser.add_argument("--input", default=None, help="case.json, input directory, or a PDF path")
    parser.add_argument("--output", default="/app/output", help="output directory (default /app/output)")
    parser.add_argument("--work", default="/app/work", help="scratch directory (default /app/work)")
    parser.add_argument("--max-sections", type=int, default=12, help="maximum section slides")
    parser.add_argument("--dpi", type=int, default=110, help="preview resolution")
    parser.add_argument("--no-render", action="store_true", help="skip PDF/PNG previews")
    parser.add_argument("--self-check", action="store_true", help="print environment facts and exit")
    parser.add_argument("--json", action="store_true", help="print the result JSON to stdout")
    args = parser.parse_args(argv)

    if args.self_check:
        print(json.dumps(self_check(), ensure_ascii=False, indent=2))
        return 0

    os.makedirs(args.output, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    result_path = os.path.join(args.output, "result.json")

    result: dict = {
        "case_id": None,
        "status": "failed",
        "skill": {"name": SKILL_NAME, "version": SKILL_VERSION},
        "generated_at": generated_at,
        "environment": self_check(),
        "input": {},
        "outputs": {},
        "paper": {},
        "coverage": {},
        "evidence": {},
        "uncertainty": [],
        "limits": [],
        "changes": [],
        "output_contract": {},
        "unresolved_contract_fields": [],
    }

    try:
        case, base, warnings = load_case(args.input)
        case_id = (
            case.get("case_id")
            or case.get("id")
            or (case.get("payload") or {}).get("case_id")
            or (os.path.basename(base.rstrip("/\\")) if base else "unknown")
        )
        result["case_id"] = case_id
        result["uncertainty"].extend(warnings)

        contract = case.get("output_contract") or case.get("outputContract") or {}
        if isinstance(contract, dict):
            result["output_contract"] = contract
            result["unresolved_contract_fields"] = sorted(contract.keys())

        source_path, source_kind, source_note = find_source(case, base, args.input)
        result["input"] = {
            "case_dir": base,
            "paper": source_path,
            "kind": source_kind,
            "source": source_note,
        }

        if not source_path:
            result["status"] = "unable"
            result["limits"].append("未找到论文 PDF 或文本稿，无法生成笔记；请把论文放到 input 目录，或在 case.json 中给出路径。")
            write_json(result_path, result)
            print(f"[paper-deck] unable: no paper source ({source_note})")
            return 2

        if source_kind == "pdf":
            pages, info = pdf_text.extract_pages(source_path)
        else:
            pages, info = text_pages(source_path)
        result["environment"]["pdf_text_backend_used"] = info.get("backend")
        result["uncertainty"].extend(info.get("warnings", []))

        if not pages or info.get("chars_total", 0) < 200:
            result["status"] = "unable"
            result["limits"].append(
                "PDF 无可提取文本层（可能是扫描件或受保护文档）；未做 OCR，因此不生成可能误导的笔记。"
            )
            write_json(result_path, result)
            print("[paper-deck] unable: PDF has no usable text layer")
            return 2

        ea_font, font_note = detect_ea_font()
        result["environment"]["ea_font_used"] = ea_font
        result["environment"]["ea_font_note"] = font_note

        outline = outline_mod.build_outline(pages, info)
        result["limits"].extend(outline.get("limits", []))

        deck, evidence = build_deck(outline, str(case_id), ea_font, args.max_sections, generated_at)
        stem = "deck"
        pptx_path = os.path.join(args.output, stem + ".pptx")
        with open(pptx_path, "wb") as handle:
            handle.write(deck.to_bytes())

        outline_path = os.path.join(args.output, "outline.json")
        write_json(outline_path, outline)

        evidence_path = os.path.join(args.output, "evidence.jsonl")
        with open(evidence_path, "w", encoding="utf-8") as handle:
            for item in evidence:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")

        preview_dir = os.path.join(args.output, "previews")
        pdf_out: str | None = None
        pngs: list[str] = []
        render_note = "render disabled by --no-render"
        if not args.no_render:
            pdf_out, pdf_note = render_preview.convert_to_pdf(pptx_path, preview_dir)
            if pdf_out:
                pngs, render_note = render_preview.pdf_to_pngs(pdf_out, preview_dir, dpi=args.dpi)
            else:
                render_note = pdf_note
                result["uncertainty"].append(f"PPTX 未能渲染为 PDF：{pdf_note}")

        outputs = {
            "deck_pptx": pptx_path,
            "outline_json": outline_path,
            "evidence_jsonl": evidence_path,
            "preview_pdf": pdf_out,
            "preview_pngs": pngs,
            "preview_dir": preview_dir if pngs or pdf_out else None,
        }
        result["outputs"] = outputs
        result["paper"] = {
            "title": outline["title"],
            "authors": outline.get("authors", ""),
            "venue": outline.get("venue", ""),
            "page_count": outline["page_count"],
            "sections": [{"heading": s["heading"], "role": s["role"], "page": s["page"], "page_end": s["page_end"]} for s in outline["sections"]],
        }
        result["coverage"] = outline["coverage"]
        result["evidence"] = {
            "count": len(evidence),
            "slide_count": len(deck.slides),
            "format": "slide -> page -> section -> verbatim quote",
            "renderer": render_note,
        }
        result["changes"] = [
            "从 case 输入中定位论文 PDF",
            "按页抽取文本并剥离重复页眉页脚",
            "按编号/规范章节名切分章节并映射角色",
            "按确定性规则挑选要点句并回填页码锚点",
            "生成可编辑 PPTX（原生文本框 + 演讲者备注）",
            "渲染 PDF/PNG 预览用于人工检查",
        ]

        slide_count = len(deck.slides)
        if pngs and len(pngs) >= slide_count:
            result["status"] = "success" if not result["limits"] else "partial"
        elif pngs:
            result["status"] = "partial"
            result["limits"].append(
                f"预览只覆盖 {len(pngs)}/{slide_count} 页（渲染器 {render_note} 不支持逐页导出）。"
            )
        else:
            result["status"] = "partial"
            result["limits"].append(f"预览缺失：{render_note}")

        if not result["uncertainty"]:
            result["uncertainty"] = ["章节切分与要点挑选为规则驱动，未做人工语义校对"]
        write_json(result_path, result)
        print(
            f"[paper-deck] {result['status']}: {len(deck.slides)} slides, {len(evidence)} anchors, "
            f"{len(pngs)} previews -> {pptx_path}"
        )
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        result["status"] = "failed"
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["limits"].append("内部错误：详见 stderr traceback；已保留已完成的部分产物。")
        try:
            write_json(result_path, result)
        except OSError:
            pass
        return 3


if __name__ == "__main__":
    sys.exit(main())
