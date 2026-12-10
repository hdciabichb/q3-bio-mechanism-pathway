#!/usr/bin/env python3
"""Render an SVG to PNG/PDF with an explicit renderer chain, no silent fallback.

The chain is tried in order and the renderer that actually produced the file is
reported. If nothing works the script exits non-zero and names what is missing;
it never claims an export that did not happen.

Order (PNG): resvg-py -> resvg CLI -> cairosvg -> Inkscape -> rsvg-convert
             -> PyMuPDF -> headless Edge/Chrome
Order (PDF): Inkscape -> rsvg-convert -> headless Edge/Chrome -> cairosvg
             -> PyMuPDF -> svglib+reportlab

``--check`` inspects the produced files (pixel size, ink ratio, PDF page count,
text characters, embedded fonts) and reports facts instead of a pass/fail that
would only prove "a file exists".
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

BROWSER_CANDIDATES = (
    "msedge", "microsoft-edge", "chrome", "google-chrome", "google-chrome-stable",
    "chromium", "chromium-browser",
)
WINDOWS_BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)


def svg_dimensions(path: Path):
    root = ET.parse(path).getroot()
    vb = root.get("viewBox")
    if vb:
        vals = [float(x) for x in re.split(r"[ ,]+", vb.strip())]
        if len(vals) == 4 and vals[2] > 0 and vals[3] > 0:
            return vals[2], vals[3]

    def parse_len(v, default):
        if not v:
            return default
        m = re.match(r"\s*([0-9.]+)", str(v))
        return float(m.group(1)) if m else default

    return parse_len(root.get("width"), 1200), parse_len(root.get("height"), 800)


def find_browser():
    for name in BROWSER_CANDIDATES:
        p = shutil.which(name)
        if p:
            return p
    for cand in WINDOWS_BROWSERS:
        if Path(cand).is_file():
            return cand
    return None


def _run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


# ------------------------------------------------------------------ PNG backends
def png_resvg_py(svg: Path, out: Path, dpi: int):
    import resvg_py  # type: ignore

    # resvg only rescales when it is told the target pixel size, so the dpi is
    # converted explicitly instead of being passed through and ignored.
    w, h = svg_dimensions(svg)
    data = resvg_py.svg_to_bytes(svg_path=str(svg), dpi=float(dpi),
                                 width=max(1, round(w * dpi / 96)),
                                 height=max(1, round(h * dpi / 96)))
    out.write_bytes(bytes(data))
    return "resvg-py"


def png_resvg_cli(svg: Path, out: Path, dpi: int):
    exe = shutil.which("resvg")
    if not exe:
        raise RuntimeError("resvg CLI not installed")
    _run([exe, "--zoom", f"{dpi / 96.0:.4f}", str(svg), str(out)])
    return "resvg"


def png_cairosvg(svg: Path, out: Path, dpi: int):
    import cairosvg  # type: ignore

    w, h = svg_dimensions(svg)
    cairosvg.svg2png(url=str(svg), write_to=str(out),
                     output_width=max(1, round(w * dpi / 96)),
                     output_height=max(1, round(h * dpi / 96)))
    return "cairosvg"


def png_inkscape(svg: Path, out: Path, dpi: int):
    exe = shutil.which("inkscape")
    if not exe:
        raise RuntimeError("Inkscape not installed")
    _run([exe, str(svg), f"--export-filename={out}", f"--export-dpi={dpi}"])
    return "inkscape"


def png_rsvg(svg: Path, out: Path, dpi: int):
    exe = shutil.which("rsvg-convert")
    if not exe:
        raise RuntimeError("rsvg-convert not installed")
    _run([exe, "-d", str(dpi), "-p", str(dpi), "-o", str(out), str(svg)])
    return "rsvg-convert"


def png_fitz(svg: Path, out: Path, dpi: int):
    import fitz  # type: ignore

    doc = fitz.open(str(svg))
    doc[0].get_pixmap(dpi=dpi, alpha=False).save(str(out))
    doc.close()
    return "pymupdf"


def png_browser(svg: Path, out: Path, dpi: int):
    exe = find_browser()
    if not exe:
        raise RuntimeError("no headless browser found")
    w, h = svg_dimensions(svg)
    with tempfile.TemporaryDirectory(prefix="svgrender-") as profile:
        # a private profile avoids colliding with an already-running browser,
        # which silently produced no file before
        _run([exe, "--headless=new", "--disable-gpu", "--no-sandbox",
              "--hide-scrollbars", "--default-background-color=ffffffff",
              f"--user-data-dir={profile}", "--virtual-time-budget=4000",
              f"--window-size={round(w)},{round(h)}",
              f"--screenshot={out.resolve()}", svg.resolve().as_uri()])
    return "headless-browser"


# ------------------------------------------------------------------ PDF backends
def pdf_inkscape(svg: Path, out: Path, dpi: int):
    exe = shutil.which("inkscape")
    if not exe:
        raise RuntimeError("Inkscape not installed")
    _run([exe, str(svg), f"--export-filename={out}", "--export-type=pdf"])
    return "inkscape"


def pdf_rsvg(svg: Path, out: Path, dpi: int):
    exe = shutil.which("rsvg-convert")
    if not exe:
        raise RuntimeError("rsvg-convert not installed")
    _run([exe, "-f", "pdf", "-o", str(out), str(svg)])
    return "rsvg-convert"


def pdf_browser(svg: Path, out: Path, dpi: int):
    """Print an SVG through headless Edge/Chrome.

    The SVG is inlined into a minimal HTML page whose @page box equals the SVG
    canvas, so the PDF page is the figure size instead of a Letter sheet and the
    text stays selectable with embedded fonts.
    """
    exe = find_browser()
    if not exe:
        raise RuntimeError("no headless browser found")
    w, h = svg_dimensions(svg)
    markup = svg.read_text(encoding="utf-8")
    markup = re.sub(r"<\?xml[^>]*\?>", "", markup, count=1).strip()
    html = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<style>@page{{size:{w:.0f}px {h:.0f}px;margin:0}}"
        "html,body{margin:0;padding:0;background:#fff}"
        f"svg{{display:block;width:{w:.0f}px;height:{h:.0f}px}}</style></head>"
        f"<body>{markup}</body></html>"
    )
    with tempfile.TemporaryDirectory(prefix="svgrender-") as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(html, encoding="utf-8")
        profile = Path(tmp) / "profile"
        _run([exe, "--headless=new", "--disable-gpu", "--no-sandbox",
              "--no-pdf-header-footer", f"--user-data-dir={profile}",
              "--virtual-time-budget=4000",
              f"--print-to-pdf={out.resolve()}", page.resolve().as_uri()])
    return "headless-browser"


def pdf_cairosvg(svg: Path, out: Path, dpi: int):
    import cairosvg  # type: ignore

    cairosvg.svg2pdf(url=str(svg), write_to=str(out), dpi=dpi)
    return "cairosvg"


def pdf_fitz(svg: Path, out: Path, dpi: int):
    """MuPDF exports SVG at 1 pt per px; rescale to a 96 dpi page so the PDF is
    a normal print size instead of a 28-inch sheet."""
    import fitz  # type: ignore

    src = fitz.open(str(svg))
    raw = fitz.open("pdf", src.convert_to_pdf())
    scale = 0.75  # 96 px -> 72 pt
    w, h = svg_dimensions(svg)
    dst = fitz.open()
    page = dst.new_page(width=w * scale, height=h * scale)
    page.show_pdf_page(page.rect, raw, 0)
    dst.save(str(out))
    dst.close()
    raw.close()
    src.close()
    return "pymupdf"


def pdf_svglib(svg: Path, out: Path, dpi: int):
    from reportlab.graphics import renderPDF  # type: ignore
    from svglib.svglib import svg2rlg  # type: ignore

    drawing = svg2rlg(str(svg))
    if drawing is None:
        raise RuntimeError("svglib could not parse the SVG")
    renderPDF.drawToFile(drawing, str(out))
    return "svglib+reportlab"


PNG_CHAIN = (png_resvg_py, png_resvg_cli, png_cairosvg, png_inkscape,
             png_rsvg, png_fitz, png_browser)
PDF_CHAIN = (pdf_inkscape, pdf_rsvg, pdf_browser, pdf_cairosvg, pdf_fitz, pdf_svglib)


def attempt(chain, svg: Path, out: Path, dpi: int):
    issues = []
    for fn in chain:
        try:
            used = fn(svg, out, dpi)
            if out.is_file() and out.stat().st_size > 0:
                return used, issues
            issues.append(f"{fn.__name__}: produced no bytes")
        except Exception as exc:  # keep trying the next renderer
            text = str(exc).strip()
            msg = text.splitlines()[0] if text else exc.__class__.__name__
            issues.append(f"{fn.__name__}: {msg}")
            try:
                if out.exists():
                    out.unlink()
            except OSError:
                pass
    raise RuntimeError("; ".join(issues) if issues else "no renderer available")


# ----------------------------------------------------------------------- checks
def inspect_png(path: Path):
    info = {"file": path.name, "bytes": path.stat().st_size}
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            info["pixels"] = f"{im.width}x{im.height}"
            info["mode"] = im.mode
            hist = im.convert("L").histogram()
            info["ink_ratio"] = round(sum(hist[:245]) / (im.width * im.height), 4)
            info["dpi_reported"] = im.info.get("dpi")
    except Exception as exc:  # optional dependency
        info["error"] = f"PIL unavailable or unreadable: {exc}"
    return info


def inspect_pdf(path: Path):
    info = {"file": path.name, "bytes": path.stat().st_size}
    try:
        import fitz  # type: ignore

        doc = fitz.open(str(path))
        info["pages"] = doc.page_count
        page = doc[0]
        info["page_size_pt"] = f"{page.rect.width:.1f}x{page.rect.height:.1f}"
        info["text_characters"] = len((page.get_text("text") or "").strip())
        try:
            info["fonts"] = sorted({f[3] for f in page.get_fonts()})
        except Exception:
            info["fonts"] = []
        doc.close()
    except Exception as exc:
        info["error"] = f"PyMuPDF unavailable or unreadable: {exc}"
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("svg", type=Path)
    ap.add_argument("--png", type=Path)
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--check", action="store_true", help="inspect the produced files")
    ap.add_argument("--report", type=Path, help="write a JSON report")
    a = ap.parse_args()
    if not a.png and not a.pdf:
        ap.error("specify --png and/or --pdf")
    if not 72 <= a.dpi <= 1200:
        ap.error("--dpi must be between 72 and 1200")
    if not a.svg.is_file():
        print(f"ERROR: SVG input does not exist: {a.svg}", file=sys.stderr)
        return 2
    for out in (a.png, a.pdf):
        if out:
            out.parent.mkdir(parents=True, exist_ok=True)

    report = {"svg": str(a.svg), "dpi": a.dpi, "renders": {}, "failures": {}}
    try:
        if a.png:
            used, issues = attempt(PNG_CHAIN, a.svg, a.png, a.dpi)
            report["renders"]["png"] = {"renderer": used, "issues": issues, "file": str(a.png)}
            print(f"PNG: {a.png} ({a.png.stat().st_size} bytes) via {used}")
            if issues:
                print(f"  note: {len(issues)} renderer(s) unavailable or failing before {used}")
        if a.pdf:
            used, issues = attempt(PDF_CHAIN, a.svg, a.pdf, a.dpi)
            report["renders"]["pdf"] = {"renderer": used, "issues": issues, "file": str(a.pdf)}
            print(f"PDF: {a.pdf} ({a.pdf.stat().st_size} bytes) via {used}")
            if issues:
                print(f"  note: {len(issues)} renderer(s) unavailable or failing before {used}")
    except Exception as exc:
        print(f"ERROR: render failed: {exc}", file=sys.stderr)
        report["failures"]["render"] = str(exc)
        if a.report:
            a.report.parent.mkdir(parents=True, exist_ok=True)
            a.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 1

    if a.check:
        if a.png and a.png.is_file():
            report["png_check"] = inspect_png(a.png)
            print(f"PNG check: {report['png_check'].get('pixels')} px, "
                  f"ink_ratio={report['png_check'].get('ink_ratio')}")
        if a.pdf and a.pdf.is_file():
            report["pdf_check"] = inspect_pdf(a.pdf)
            pc = report["pdf_check"]
            print(f"PDF check: pages={pc.get('pages')}, size_pt={pc.get('page_size_pt')}, "
                  f"text_chars={pc.get('text_characters')}, fonts={pc.get('fonts')}")
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PASS: requested exports written by a real renderer")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
