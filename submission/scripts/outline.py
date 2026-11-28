#!/usr/bin/env python3
"""Deterministic outline + evidence extraction from page-wise paper text.

The document is modelled as an ordered list of lines, each carrying its page
number.  Headings are matched on that list (numbered headings first, then the
canonical section names), and a section owns exactly the lines between its own
heading and the next heading of the same or a shallower level.  That is what
keeps sub-section bullets from repeating inside their neighbours.

No model calls: the same PDF always yields the same outline, which makes the
result reviewable, cheap, and reproducible inside the 900 s runtime budget.

Output schema (dict):
    {
      "title": str, "authors": str, "venue": str, "page_count": int,
      "sections": [{"id", "heading", "role", "page", "page_end",
                    "bullets": [{"text", "quote", "page", "section"}]}],
      "card": {"research_question": [...], "data_and_method": [...],
               "findings": [...], "limitations": [...]},
      "coverage": {...}, "limits": [...]
    }
"""

from __future__ import annotations

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

# Heading name -> role.  Matched on the heading text with the number removed.
ROLE_KEYWORDS = [
    ("abstract", ("abstract", "summary", "摘要")),
    ("introduction", ("introduction", "background", "motivation", "引言", "前言", "研究背景")),
    ("related", ("related work", "related works", "literature review", "previous work", "相关工作", "文献综述")),
    ("method", (
        "method", "methods", "methodology", "approach", "model", "architecture",
        "model architecture", "network architecture", "formulation", "framework",
        "training", "implementation", "experimental setup", "materials and methods",
        "方法", "模型", "架构", "材料与方法", "实现",
    )),
    ("experiment", (
        "experiment", "experiments", "evaluation", "results", "results and discussion",
        "analysis", "ablation", "benchmark", "实验", "结果", "评估", "分析",
    )),
    ("discussion", ("discussion", "讨论")),
    ("conclusion", ("conclusion", "conclusions", "concluding remarks", "summary and outlook", "结论", "总结")),
    ("limitation", ("limitation", "limitations", "limitations and future work", "局限", "局限性")),
    ("references", ("references", "bibliography", "参考文献")),
    ("acknowledgement", ("acknowledgement", "acknowledgements", "acknowledgment", "acknowledgments", "致谢")),
]

NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,2})\.?\s+(\S.{2,78})$")
CAPTION = re.compile(r"^(figure|fig\.?|table|scheme|algorithm|listing|图|表)\s*\d+", re.I)
BANNER = re.compile(
    r"(arxiv:|doi:|https?://|www\.|provided proper attribution|copyright|©|all rights reserved|"
    r"under review|preprint|proceedings of|conference on|published as|licensed under|"
    r"permission to (make|reproduce)|journalistic|solely for use)",
    re.I,
)

FINDING_HINT = re.compile(
    r"\b(we (?:propose|present|show|demonstrate|find|observe|report|introduce|use)|"
    r"our (?:results|findings|approach|method|model)|results (?:show|indicate|suggest)|"
    r"these results|suggest(?:s|ing)? that|outperform(?:s|ed)?)\b|"
    r"(本文|我们)(提出|发现|表明|证明|报告|使用)|结果表明|结果显示|研究发现",
    re.I,
)
LIMIT_HINT = re.compile(
    r"\b(however|limitation|limited to|future work|caveat|remains? (?:unclear|unknown)|"
    r"not (?:yet )?(?:tested|verified|evaluated))\b|(局限|不足|有待|尚不清楚|未来工作|然而)",
    re.I,
)
NUMBER = r"(?<![\d.,A-Za-z])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
NUMERIC = re.compile(
    NUMBER
    + r"\s*(?:%|BLEU(?:\s+score)?|GPUs?|TPUs?|days?|hours?|minutes?|seconds?|"
    r"steps|params|parameters|epochs|layers|heads|sentences|examples|tokens|"
    r"mm|cm|km|nm|kg|mg|g|ms|h|K|°C|Gy|MPa|GPa|kJ|kcal|eV|keV|MeV|mA|V|Hz|kHz|MHz|GHz|"
    r"M|mM|µM|μm|ml|mL|L|GB|TB|FLOPS)\b"
)


def _clean(text: str) -> str:
    text = text.replace("\u00ad", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text


def _document(pages: list[str]) -> list[dict]:
    """Flatten pages into ordered lines that remember their page number."""
    doc: list[dict] = []
    for page_no, page in enumerate(pages, start=1):
        for line in page.splitlines():
            doc.append({"page": page_no, "text": line.strip(), "index": len(doc)})
    return doc


def _drop_running_heads(doc: list[dict]) -> list[dict]:
    """Remove short lines repeated on most pages (journal banner, page numbers)."""
    pages = {line["page"] for line in doc}
    if len(pages) < 4:
        return doc
    counts: dict[str, int] = {}
    for line in doc:
        text = line["text"]
        if 3 <= len(text) <= 90:
            counts[text] = counts.get(text, 0) + 1
    threshold = max(3, int(len(pages) * 0.5))
    repeated = {text for text, count in counts.items() if count >= threshold}
    return [line for line in doc if line["text"] not in repeated]


def _normalise_heading(text: str) -> tuple[str, int, str]:
    """Return (title_without_number, depth, number)."""
    match = NUMBERED.match(text)
    if match:
        number = match.group(1)
        title = match.group(2).strip()
        return title, number.count(".") + 1, number
    return text.strip(), 0, ""


def _role_of(title: str) -> str:
    probe = re.sub(r"[\d\.\s:：]+$", "", title).strip().lower()
    probe = re.sub(r"^[\d\.\s:：]+", "", probe)
    for role, keywords in ROLE_KEYWORDS:
        for keyword in keywords:
            if probe == keyword:
                return role
    for role, keywords in ROLE_KEYWORDS:
        for keyword in keywords:
            if len(keyword) > 4 and keyword in probe:
                return role
    return "other"


CANONICAL: dict[str, str] = {}
for _role, _keywords in ROLE_KEYWORDS:
    for _keyword in _keywords:
        CANONICAL[_keyword] = _role


def load_lexicon(path: str | None = None) -> str:
    """Optionally replace the built-in heading lexicon with resources/section_lexicon.json.

    Keeping the lexicon in a data file makes the Skill tunable for a new
    discipline without editing code; a broken file falls back to the built-in
    table and reports that, instead of failing the run.
    """
    global ROLE_KEYWORDS, CANONICAL
    candidates = [path] if path else []
    candidates.append(os.environ.get("PAPER_DECK_LEXICON", ""))
    candidates.append(os.path.join(os.path.dirname(HERE), "resources", "section_lexicon.json"))
    for candidate in candidates:
        if not candidate or not os.path.exists(candidate):
            continue
        try:
            with open(candidate, "r", encoding="utf-8-sig") as handle:
                payload = json.load(handle)
            roles = payload.get("roles") if isinstance(payload, dict) else None
            if not isinstance(roles, dict) or not roles:
                continue
            table = [(role, tuple(words)) for role, words in roles.items() if isinstance(words, list) and words]
            if not table:
                continue
            ROLE_KEYWORDS = table
            CANONICAL = {word: role for role, words in table for word in words}
            return f"lexicon: {len(table)} roles from {candidate}"
        except (OSError, json.JSONDecodeError):
            continue
    return "lexicon: built-in defaults"


def _canonical_role(title: str) -> str | None:
    """Exact-name match only: a bare 'Training' line is not a heading."""
    probe = title.strip().lower()
    probe = re.sub(r"^[\d\.\s:：]+", "", probe)
    probe = re.sub(r"[\s:：]+$", "", probe)
    probe = re.sub(r"\s+", " ", probe)
    if len(probe.split()) > 6:
        return None
    return CANONICAL.get(probe)


def _plausible_title(title: str) -> bool:
    """Reject table rows, page furniture and sentence continuations."""
    if not title or len(title) > 70:
        return False
    if title.endswith((".", ",", ";", ":")) and len(title.split()) > 3:
        return False
    first = title[0]
    if not (first.isupper() or "\u4e00" <= first <= "\u9fff"):
        return False
    if len(title.split()) > 9:
        return False
    if len(re.findall(r"\d", title)) > len(title) * 0.35:
        return False
    if re.search(r"(\S+\s+\d+(?:\.\d+)?){3,}", title):
        return False
    if any(token in title for token in ("=", "×", "→", "|")):
        return False
    return True


def _is_heading(line: dict, doc: list[dict]) -> tuple[str, int, str] | None:
    text = line["text"]
    if not text or len(text) > 90:
        return None
    if CAPTION.match(text) or BANNER.search(text):
        return None
    title, depth, number = _normalise_heading(text)
    if depth:
        # numbered headings must look like a title, not like a wrapped sentence
        # or a row of numbers lifted out of a results table
        if not _plausible_title(title):
            return None
        return title, depth, number
    role = _canonical_role(text)
    if role in ("references", "acknowledgement"):
        return title, 1, ""
    if role and len(text) <= 45:
        # a bare canonical name is a heading only when it stands on its own line,
        # not when it is a cell in a table or an inline word
        prev_text = doc[line["index"] - 1]["text"] if line["index"] > 0 else ""
        if prev_text.endswith((".", ",", ";", ":")):
            return None
        if prev_text and len(prev_text.split()) > 2:
            return None
        return title, 1, ""
    return None


def find_headings(doc: list[dict]) -> list[dict]:
    headings: list[dict] = []
    seen: set[str] = set()
    for line in doc:
        found = _is_heading(line, doc)
        if not found:
            continue
        title, depth, number = found
        key = (number + " " + title).lower() if number else title.lower()
        if key in seen:
            continue
        seen.add(key)
        headings.append(
            {
                "heading": (number + " " + title).strip() if number else title,
                "title": title,
                "number": number,
                "depth": depth,
                "page": line["page"],
                "index": line["index"],
                "role": _role_of(title),
            }
        )
    return headings


def _section_end(headings: list[dict], position: int, page_count: int) -> int:
    """Last page owned by the heading at `position` (next same-or-shallower heading)."""
    depth = headings[position]["depth"]
    for other in headings[position + 1 :]:
        if other["depth"] <= depth:
            return max(headings[position]["page"], other["page"] - 1)
    return page_count


def _pick_deck_sections(headings: list[dict], page_count: int = 0, limit: int = 12) -> list[dict]:
    """Keep the level that structures the paper; split sections that run long.

    A top-level section that spans four pages or more is replaced by its
    numbered sub-sections, so a long "Results" chapter becomes several
    anchored slides instead of one crowded one.
    """
    useful = [h for h in headings if h["role"] not in ("references", "acknowledgement")]
    if not useful:
        return []
    depths = [h["depth"] for h in useful if h["depth"]]
    if not depths:
        return useful[:limit]
    depth = min(depths)
    top = [h for h in useful if h["depth"] == depth]
    if len(top) < 3:
        return useful[:limit]

    picked: list[dict] = []
    for heading in top:
        position = headings.index(heading)
        end = _section_end(headings, position, page_count or heading["page"])
        children = [
            other
            for other in headings[position + 1 :]
            if other["index"] <= _index_of_page(headings, end)
            and other["depth"] == depth + 1
            and other["role"] not in ("references", "acknowledgement")
        ]
        if children and (end - heading["page"]) >= 3:
            picked.extend(children)
        else:
            picked.append(heading)
    return picked[:limit]


def _index_of_page(headings: list[dict], page: int) -> int:
    """Index of the first heading after `page`, or a large sentinel."""
    for heading in headings:
        if heading["page"] > page:
            return heading["index"]
    return 10**9


def _sentence_split(text: str) -> list[str]:
    text = re.sub(r"\n(?=[a-z(])", " ", text)
    parts = re.split(r"(?<=[.!?。！？])\s+|\n{2,}", text)
    out = []
    for part in parts:
        sentence = " ".join(part.split())
        if 30 <= len(sentence) <= 420:
            out.append(sentence)
    return out


def _score(sentence: str, role: str) -> float:
    score = 0.0
    if FINDING_HINT.search(sentence):
        score += 3.0
    if NUMERIC.search(sentence):
        score += 2.5
    if LIMIT_HINT.search(sentence):
        score += 2.0
    if 60 <= len(sentence) <= 260:
        score += 1.0
    if CAPTION.match(sentence):
        score -= 3.0
    if sentence.count("(") > 4:
        score -= 1.0
    if role in ("method", "experiment") and NUMERIC.search(sentence):
        score += 1.0
    return score


def section_span(doc: list[dict], headings: list[dict], position: int, limit_chars: int = 8000) -> tuple[str, int]:
    """Text between this heading and the next one of the same or shallower level."""
    start = headings[position]["index"]
    end = len(doc)
    for other in headings[position + 1 :]:
        if other["depth"] <= headings[position]["depth"]:
            end = other["index"]
            break
    chunk_lines = doc[start + 1 : end]
    text = "\n".join(line["text"] for line in chunk_lines)
    return text[:limit_chars], headings[position]["page"]


def _page_lookup(doc: list[dict], needle: str, start_page: int) -> int | None:
    probe = " ".join(needle.split())[:60]
    if not probe:
        return None
    for line in doc:
        if line["page"] < start_page:
            continue
        if probe in " ".join(line["text"].split()):
            return line["page"]
    return None


def collect_bullets(doc: list[dict], headings: list[dict], position: int, limit: int = 4) -> list[dict]:
    heading = headings[position]
    text, _ = section_span(doc, headings, position)
    sentences = _sentence_split(text)
    if not sentences:
        return []
    ranked = sorted(
        ((_score(sentence, heading["role"]), order, sentence) for order, sentence in enumerate(sentences)),
        key=lambda item: (-item[0], item[1]),
    )
    chosen: list[dict] = []
    seen: set[str] = set()
    for score, _order, sentence in ranked:
        if score <= 0 and chosen:
            continue
        norm = re.sub(r"\W+", "", sentence.lower())[:120]
        if norm in seen:
            continue
        seen.add(norm)
        page_no = _page_lookup(doc, sentence, heading["page"]) or heading["page"]
        chosen.append(
            {
                "text": sentence[:260].strip(),
                "quote": sentence[:400].strip(),
                "page": page_no,
                "section": heading["heading"],
                "order": _order,
            }
        )
        if len(chosen) >= limit:
            break
    if not chosen:
        sentence = sentences[0]
        chosen.append(
            {
                "text": sentence[:260].strip(),
                "quote": sentence[:400].strip(),
                "page": heading["page"],
                "section": heading["heading"],
                "order": 0,
            }
        )
    # reading order, so the slide follows the paper instead of the scoring order
    chosen.sort(key=lambda item: (item["page"], item["order"]))
    for item in chosen:
        item.pop("order", None)
    return chosen


AFFILIATION = re.compile(
    r"^(google|brain|university|institute|department|research|laboratory|lab|deepmind|"
    r"facebook|meta|microsoft|openai|college|school|inc\.?|ltd\.?|corp\.?|中国|大学|学院|研究所)$",
    re.I,
)


def _name_from(line: str) -> str:
    """Take the leading name tokens from a line that may end in an affiliation."""
    head = re.split(r"\s{2,}", line.strip())[0].strip()
    tokens = head.split()
    cut = len(tokens)
    for index, token in enumerate(tokens):
        if AFFILIATION.match(token.strip("*,†‡0123456789 ")):
            cut = index
            break
    name = " ".join(tokens[:cut]).strip(" ,;")
    if "@" in name or "http" in name.lower() or "/" in name:
        return ""
    if not (name[:1].isupper() or "\u4e00" <= name[:1] <= "\u9fff"):
        return ""
    if 1 <= len(name.split()) <= 4 and re.search(r"[A-Za-z\u4e00-\u9fff]", name):
        return name
    return ""


def _identity(doc: list[dict], pdf_meta: dict | None) -> dict:
    first_page = [line["text"] for line in doc if line["page"] == 1 and line["text"]]
    title = (pdf_meta or {}).get("title") or ""
    title = title.strip().lstrip("#").strip()
    if not title or BANNER.search(title):
        for candidate in first_page[:12]:
            if candidate.startswith("#"):
                candidate = candidate.lstrip("#").strip()
            if 18 <= len(candidate) <= 200 and not BANNER.search(candidate) and not CAPTION.match(candidate):
                title = candidate
                break
    authors = ""
    if title:
        try:
            start = first_page.index(title)
        except ValueError:
            start = 0
        collected: list[str] = []
        for candidate in first_page[start + 1 : start + 7]:
            if len(collected) >= 3 or not candidate:
                break
            if BANNER.search(candidate) or CAPTION.match(candidate):
                continue
            if candidate.endswith(".") and len(candidate) > 70:
                break
            labelled = re.match(r"^(?:authors?|by)\s*[:：]\s*(.+)$", candidate, re.I)
            if labelled:
                collected.append(labelled.group(1).strip())
                continue
            if "@" in candidate and not _name_from(candidate):
                continue
            name = _name_from(candidate)
            if name and not AFFILIATION.match(name):
                collected.append(name)
        authors = ", ".join(collected)
    venue = ""
    for candidate in first_page[:14]:
        if BANNER.search(candidate):
            continue
        if re.search(r"(conference|proceedings|journal|neurips|nips|icml|iclr|cvpr|acl|emnlp|ieee|acm|nature|science|vol\.|pp\.)", candidate, re.I):
            venue = candidate[:160]
            break
    return {"title": title or "Untitled paper", "authors": authors, "venue": venue}


LIMIT_STRICT = re.compile(
    r"(limitation|future work|not (?:yet )?(?:tested|verified|evaluated)|remains? (?:unclear|unknown)|"
    r"caveat|open question|局限|不足|有待|尚不清楚|未来工作)",
    re.I,
)


def _card(sections: list[dict], limits: list[str]) -> dict:
    def taking(roles: tuple[str, ...], want: int = 2) -> list[dict]:
        out: list[dict] = []
        seen: set[str] = set()
        for section in sections:
            if section["role"] not in roles:
                continue
            for bullet in section["bullets"]:
                key = re.sub(r"\W+", "", bullet["text"].lower())[:80]
                if key in seen:
                    continue
                seen.add(key)
                out.append(bullet)
                if len(out) >= want:
                    return out
        return out

    research = taking(("introduction",), 2) or taking(("other",), 2)
    method = taking(("method",), 2)
    findings = taking(("experiment", "conclusion"), 3)
    limitations = taking(("limitation",), 2)
    if not limitations:
        # a bare "however" is a contrast marker, not a stated limitation; require
        # an explicit limitation word so the field stays honest
        limitations = [
            bullet for section in sections for bullet in section["bullets"] if LIMIT_STRICT.search(bullet["text"])
        ][:2]
    if not limitations:
        limits.append("论文未单列局限章节，局限一栏留空，不用模板话术补造。")
    return {
        "research_question": research,
        "data_and_method": method,
        "findings": findings,
        "limitations": limitations,
    }


def collect_facts(sections: list[dict], limit: int = 8) -> list[dict]:
    """Quantitative statements, each kept with the sentence that states it.

    Only numbers that already appear in an extracted sentence are surfaced; no
    figure or table is read, and nothing is computed from the numbers.
    """
    facts: list[dict] = []
    seen: set[str] = set()
    for section in sections:
        for bullet in section["bullets"]:
            match = NUMERIC.search(bullet["text"])
            if not match:
                continue
            key = f"{match.group(0).lower()}@{bullet['page']}"
            if key in seen:
                continue
            seen.add(key)
            facts.append(
                {
                    "value": match.group(0).strip(),
                    "text": bullet["text"][:200],
                    "page": bullet["page"],
                    "section": section["heading"],
                    "role": section["role"],
                    "quote": bullet["quote"],
                }
            )
    return facts[:limit]


def build_outline(pages: list[str], pdf_info: dict, pdf_meta: dict | None = None, lexicon: str | None = None) -> dict:
    lexicon_note = load_lexicon(lexicon)
    pages = [_clean(page) for page in pages]
    doc = _drop_running_heads(_document(pages))
    headings = find_headings(doc)
    identity = _identity(doc, pdf_meta)
    limits: list[str] = []

    chosen = _pick_deck_sections(headings, len(pages))
    if not chosen:
        limits.append("未识别到章节标题，退化为全文单段；页码锚点仍有效，章节归属不可靠。")
        chosen = [
            {
                "heading": "Full text",
                "title": "Full text",
                "number": "",
                "depth": 1,
                "page": 1,
                "index": 0,
                "role": "other",
            }
        ]

    sections: list[dict] = []
    for heading in chosen:
        position = headings.index(heading)
        bullets = collect_bullets(doc, headings, position)
        if not bullets:
            continue
        following = [h for h in headings[position + 1 :] if h["depth"] <= heading["depth"]]
        page_end = following[0]["page"] if following else len(pages)
        p_end = max(heading["page"], page_end)
        sections.append(
            {
                "id": f"s{len(sections) + 1}",
                "heading": heading["heading"],
                "role": heading["role"],
                "page": heading["page"],
                "page_end": p_end,
                "bullets": bullets,
            }
        )

    if not sections:
        limits.append("章节内未抽到可引用句子，笔记退化为标题与元数据。")

    anchored = sum(1 for section in sections for bullet in section["bullets"] if bullet["page"])
    total = sum(len(section["bullets"]) for section in sections)
    pages_with_text = sum(1 for page in pages if len(page.strip()) >= 60)

    if pdf_info.get("sparse_pages"):
        sparse = ", ".join(str(p) for p in pdf_info["sparse_pages"][:8])
        limits.append(f"第 {sparse} 页文本极少（图表页或扫描页），未做 OCR。")
    if pdf_info.get("backend") == "builtin":
        limits.append("仅用内置解析器读取（无 pdftotext/PyMuPDF/pypdf），分页可能不精确。")

    return {
        "title": identity["title"],
        "authors": identity["authors"],
        "venue": identity["venue"],
        "page_count": len(pages),
        "sections": sections,
        "card": _card(sections, limits),
        "facts": collect_facts(sections),
        "coverage": {
            "sections": len(sections),
            "anchored_bullets": anchored,
            "total_bullets": total,
            "pages_with_text": pages_with_text,
            "pages_total": len(pages),
            "headings_detected": len(headings),
        },
        "lexicon": lexicon_note,
        "limits": limits,
    }


def to_json(outline: dict) -> str:
    return json.dumps(outline, ensure_ascii=False, indent=2)


if __name__ == "__main__":  # manual check: python3 outline.py paper.pdf
    import sys

    from pdf_text import extract_pages

    pages, info = extract_pages(sys.argv[1])
    print(to_json(build_outline(pages, info))[:2000])
