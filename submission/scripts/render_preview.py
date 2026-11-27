#!/usr/bin/env python3
"""Turn a rendered PDF into PNG previews, with layered fallbacks.

Order: pdftoppm (poppler) -> PyMuPDF -> LibreOffice single-page export.
A missing renderer is reported, never silently skipped: the caller writes the
reason into result.json so a reviewer knows the preview set is incomplete.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile


def _soffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        path = shutil.which(name)
        if path:
            return path
    for candidate in (
        "/usr/bin/soffice",
        "/usr/lib/libreoffice/program/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ):
        if os.path.exists(candidate):
            return candidate
    return None


def find_renderer() -> tuple[str, str]:
    """Return (renderer, detail) for PDF -> PDF/PNG rendering."""
    if shutil.which("pdftoppm"):
        return "pdftoppm", shutil.which("pdftoppm") or "pdftoppm"
    try:
        import fitz  # noqa: F401

        return "pymupdf", f"PyMuPDF {getattr(__import__('fitz'), '__doc__', '').splitlines()[0][:60]}"
    except Exception:
        pass
    soffice = _soffice()
    if soffice:
        return "libreoffice", soffice
    return "none", "no PDF renderer found (pdftoppm / PyMuPDF / LibreOffice)"


def convert_to_pdf(pptx_path: str, out_dir: str, timeout: int = 300) -> tuple[str | None, str]:
    """Convert a .pptx to .pdf with LibreOffice headless."""
    soffice = _soffice()
    if not soffice:
        return None, "LibreOffice not found; cannot render the deck to PDF"
    os.makedirs(out_dir, exist_ok=True)
    # The LibreOffice profile is scratch state, not a deliverable: keep it out of
    # the output directory and remove it afterwards.
    profile = tempfile.mkdtemp(prefix="lo-profile-")
    uri = "file:///" + profile.replace("\\", "/").replace(" ", "%20")
    cmd = [
        soffice,
        f"-env:UserInstallation={uri}",
        "--headless",
        "--norestore",
        "--convert-to",
        "pdf",
        "--outdir",
        out_dir,
        pptx_path,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"LibreOffice conversion failed: {exc}"
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    stem = os.path.splitext(os.path.basename(pptx_path))[0]
    pdf_path = os.path.join(out_dir, stem + ".pdf")
    if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 1000:
        return pdf_path, "ok"
    detail = (proc.stderr or b"").decode("utf-8", "replace")[:300]
    return None, f"LibreOffice produced no PDF (exit {proc.returncode}): {detail}"


def pdf_to_pngs(pdf_path: str, out_dir: str, dpi: int = 110, max_pages: int = 40) -> tuple[list[str], str]:
    """Render every PDF page to PNG; returns (paths, method_or_error)."""
    os.makedirs(out_dir, exist_ok=True)
    renderer, detail = find_renderer()

    if renderer == "pdftoppm":
        stem = os.path.join(out_dir, "preview")
        cmd = ["pdftoppm", "-png", "-r", str(dpi), "-f", "1", "-l", str(max_pages), pdf_path, stem]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=300, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return [], f"pdftoppm failed: {exc}"
        if proc.returncode != 0:
            return [], f"pdftoppm exit {proc.returncode}: {(proc.stderr or b'').decode('utf-8', 'replace')[:200]}"
        paths = sorted(
            os.path.join(out_dir, name) for name in os.listdir(out_dir) if name.startswith("preview") and name.endswith(".png")
        )
        return paths, "pdftoppm"

    if renderer == "pymupdf":
        try:
            import fitz

            doc = fitz.open(pdf_path)
            paths = []
            for index in range(min(doc.page_count, max_pages)):
                pix = doc[index].get_pixmap(dpi=dpi)
                path = os.path.join(out_dir, f"preview-{index + 1:02d}.png")
                pix.save(path)
                paths.append(path)
            doc.close()
            return paths, "PyMuPDF"
        except Exception as exc:  # noqa: BLE001
            return [], f"PyMuPDF render failed: {exc}"

    if renderer == "libreoffice":
        # LibreOffice exports only the first slide as PNG; that is a partial preview.
        try:
            proc = subprocess.run(
                [detail, "--headless", "--norestore", "--convert-to", "png", "--outdir", out_dir, pdf_path],
                capture_output=True,
                timeout=300,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return [], f"LibreOffice PNG export failed: {exc}"
        paths = [os.path.join(out_dir, n) for n in os.listdir(out_dir) if n.endswith(".png")]
        if paths:
            return sorted(paths), "libreoffice-first-page-only"
        return [], "LibreOffice PNG export produced nothing"

    return [], detail
