#!/usr/bin/env python3
"""Page-wise PDF text extraction with layered fallbacks.

Backends, tried in order:
  1. pdftotext  (poppler-utils; "-layout" keeps columns readable)
  2. PyMuPDF    (import fitz)
  3. pypdf
  4. builtin    (zlib + content-stream scan; last resort, loses layout)

The caller always receives one string per page, so a page anchor in the
output can be traced back to the same page in the PDF.  When a backend
returns too little text the page is flagged, which is how scanned or
encrypted documents surface as an honest limitation instead of silence.

Public API
----------
    pages, info = extract_pages("paper.pdf")
    pages  -> list[str]           # index 0 == page 1
    info   -> dict                # backend, page_count, sparse_pages, ...
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import zlib

MIN_CHARS_PER_PAGE = 60


def _run(cmd: list[str], timeout: int = 180) -> tuple[int, bytes, bytes]:
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
        return proc.returncode, proc.stdout, proc.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, b"", str(exc).encode()


def _split_pages(text: str) -> list[str]:
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return [p.replace("\r\n", "\n") for p in pages]


def _via_pdftotext(path: str) -> tuple[list[str] | None, str]:
    exe = shutil.which("pdftotext")
    if not exe:
        return None, "pdftotext not found"
    code, out, err = _run([exe, "-layout", "-enc", "UTF-8", path, "-"])
    if code != 0:
        return None, f"pdftotext exit {code}: {err.decode('utf-8', 'replace')[:160]}"
    pages = _split_pages(out.decode("utf-8", "replace"))
    return (pages if pages else None), "pdftotext"


def _via_fitz(path: str) -> tuple[list[str] | None, str]:
    try:
        import fitz  # type: ignore
    except Exception:
        return None, "PyMuPDF not installed"
    try:
        doc = fitz.open(path)
        pages = [page.get_text("text") for page in doc]
        doc.close()
        return (pages if pages else None), "PyMuPDF"
    except Exception as exc:  # noqa: BLE001
        return None, f"PyMuPDF failed: {exc}"


def _via_pypdf(path: str) -> tuple[list[str] | None, str]:
    try:
        from pypdf import PdfReader
    except Exception:
        return None, "pypdf not installed"
    try:
        reader = PdfReader(path, strict=False)
        if getattr(reader, "is_encrypted", False):
            try:
                reader.decrypt("")
            except Exception:
                return None, "pypdf: encrypted and no empty password"
        pages = [(page.extract_text() or "") for page in reader.pages]
        return (pages if pages else None), "pypdf"
    except Exception as exc:  # noqa: BLE001
        return None, f"pypdf failed: {exc}"


_TOKEN = re.compile(rb"\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>")
_STREAM = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.S)


def _decode_pdf_string(raw: bytes) -> str:
    if raw.startswith(b"<"):
        hexdigits = re.sub(rb"[^0-9A-Fa-f]", b"", raw)
        if len(hexdigits) % 2:
            hexdigits += b"0"
        data = bytes.fromhex(hexdigits.decode())
        if data.startswith(b"\xfe\xff"):
            return data[2:].decode("utf-16-be", "replace")
        return data.decode("latin-1", "replace")
    body = raw[1:-1]
    body = body.replace(b"\\n", b"\n").replace(b"\\r", b"\r").replace(b"\\t", b"\t")
    body = body.replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
    if body.startswith(b"\xfe\xff"):
        return body[2:].decode("utf-16-be", "replace")
    return body.decode("latin-1", "replace")


def _via_builtin(path: str) -> tuple[list[str] | None, str]:
    """Minimal content-stream reader; no layout, ASCII/Latin-1 oriented."""
    try:
        with open(path, "rb") as handle:
            blob = handle.read()
    except OSError as exc:
        return None, f"read failed: {exc}"

    page_chunks: list[str] = []
    for stream_match in _STREAM.finditer(blob):
        payload = stream_match.group(1)
        try:
            payload = zlib.decompress(payload)
        except zlib.error:
            pass
        if b"BT" not in payload:
            continue
        text_parts: list[str] = []
        for token in _TOKEN.finditer(payload):
            text_parts.append(_decode_pdf_string(token.group(0)))
            text_parts.append(" ")
        chunk = "".join(text_parts)
        chunk = re.sub(r"[ \t]{2,}", " ", chunk)
        if chunk.strip():
            page_chunks.append(chunk)
    if not page_chunks:
        return None, "builtin: no text streams found"
    # One stream is not one page; join and split on form feeds if present.
    joined = "\n\f\n".join(page_chunks)
    return _split_pages(joined), "builtin"


def extract_pages(path: str) -> tuple[list[str], dict]:
    """Extract text page by page, remembering which backend succeeded."""
    info: dict = {
        "path": os.path.abspath(path),
        "backend": None,
        "attempts": [],
        "page_count": 0,
        "sparse_pages": [],
        "chars_total": 0,
        "warnings": [],
    }
    for backend in (_via_pdftotext, _via_fitz, _via_pypdf, _via_builtin):
        pages, note = backend(path)
        info["attempts"].append(note)
        if pages:
            info["backend"] = note
            break
    else:
        info["warnings"].append("no text backend produced output; document may be scanned or encrypted")
        return [], info

    pages = [p for p in pages]
    info["page_count"] = len(pages)
    info["chars_total"] = sum(len(p.strip()) for p in pages)
    sparse = [i + 1 for i, p in enumerate(pages) if len(p.strip()) < MIN_CHARS_PER_PAGE]
    info["sparse_pages"] = sparse
    if sparse and len(sparse) >= max(1, len(pages) // 2):
        info["warnings"].append(
            f"{len(sparse)}/{len(pages)} pages hold almost no text: likely a scanned PDF, OCR required"
        )
    return pages, info


def page_of_offset(pages: list[str], needle: str) -> int | None:
    """Return the 1-based page holding `needle` (first match)."""
    if not needle:
        return None
    probe = " ".join(needle.split())[:80]
    for idx, page in enumerate(pages, start=1):
        if probe and probe in " ".join(page.split()):
            return idx
    return None
