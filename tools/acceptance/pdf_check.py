"""Page-break check for the printed acceptance PDFs (stdlib + pdftotext).

For every page break of every PDF it reports:
  orphan-intro   the last text line of a page is a heading (`4 程式碼`, `3.1 模組對照`) or a
                 sentence ending with ： or 。, and the next page starts with a code-block header
                 (`…（第 a–b 行）`) or a figure caption (`圖 N：`). These are the pairs that must not split.
  heading-bottom the last text line of a page is a heading (whatever starts the next page).

Usage: python -X utf8 tools/acceptance/pdf_check.py [PDF ...]
  Default: every acceptance/*.pdf of the project. Exit 1 when any orphan-intro is found.
pdftotext is read from C:\\Program Files\\Git\\mingw64\\bin unless PDFTOTEXT is set; its output goes to
the system temp directory, not into the repository.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PDFTOTEXT = Path(r"C:\Program Files\Git\mingw64\bin\pdftotext.exe")
CODE_HEADER = re.compile(r"（第 \d+–\d+ 行）\s*$")
FIGURE_CAPTION = re.compile(r"^\s*圖 \d+：")
# A heading has exactly one space between its number and its text. Code lines have a right-aligned
# line-number gutter, so they have several spaces there and are not matched.
HEADING = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s\S")
INTRO_END = re.compile(r"[：。]\s*$")
HEADING_MAX_CHARS = 40
TIMEOUT_SECONDS = 60


def pdftotext_path() -> Path:
    return Path(os.environ.get("PDFTOTEXT", DEFAULT_PDFTOTEXT))


def extract_pages(pdf: Path) -> list[list[str]]:
    """Return the lines of each page in order, with blank lines kept as "" to mark paragraph breaks."""
    tool = pdftotext_path()
    if not tool.is_file():
        raise SystemExit(f"pdftotext not found at {tool}; set PDFTOTEXT")
    with tempfile.TemporaryDirectory(prefix="pdfcheck-") as tmp:
        out = Path(tmp) / "out.txt"
        subprocess.run(
            [str(tool), "-layout", "-enc", "UTF-8", str(pdf), str(out)],
            check=True, timeout=TIMEOUT_SECONDS, capture_output=True,
        )
        text = out.read_text(encoding="utf-8")
    pages = []
    for raw in text.split("\f"):
        lines = [line.strip() for line in raw.splitlines()]
        while lines and not lines[0]:
            lines.pop(0)
        while lines and not lines[-1]:
            lines.pop()
        if lines:
            pages.append(lines)
    return pages


def last_paragraph_first_line(page: list[str]) -> str:
    """First line of the contiguous text block that ends the page (a paragraph or a caption)."""
    index = len(page) - 1
    while index > 0 and page[index - 1]:
        index -= 1
    return page[index]


def is_heading(line: str) -> bool:
    return len(line) <= HEADING_MAX_CHARS and HEADING.match(line) is not None and not INTRO_END.search(line)


def is_intro(line: str) -> bool:
    return INTRO_END.search(line) is not None and not is_heading(line)


def check_pdf(pdf: Path) -> tuple[int, list[str]]:
    """Return (page count, findings) for one PDF."""
    pages = extract_pages(pdf)
    findings: list[str] = []
    for index in range(len(pages) - 1):
        page = pages[index]
        last = page[-1]
        nxt = next(line for line in pages[index + 1] if line)
        where = f"page {index + 1}->{index + 2}"
        block_first = last_paragraph_first_line(page)
        # A caption that wraps onto a second line is not an intro sentence.
        is_caption = FIGURE_CAPTION.match(block_first) is not None
        if is_heading(last):
            findings.append(f"heading-bottom {where}: 「{last}」")
        if CODE_HEADER.search(last):
            findings.append(f"code-head-bottom {where}: 「{last}」")
        intro = (is_heading(last) or (is_intro(last) and not is_caption))
        if intro and (CODE_HEADER.search(nxt) or FIGURE_CAPTION.match(nxt)):
            kind = "orphan-intro" if not is_heading(last) else "orphan-heading"
            findings.append(f"{kind} {where}: 「{last}」 | next starts 「{nxt}」")
    return len(pages), findings


def main(argv: list[str]) -> int:
    pdfs = [Path(a) for a in argv] or sorted((PROJECT_ROOT / "acceptance").glob("*.pdf"))
    bad = 0
    for pdf in pdfs:
        pages, findings = check_pdf(pdf)
        orphans = [f for f in findings if f.startswith(("orphan-intro", "orphan-heading", "code-head-bottom"))]
        bad += len(orphans)
        print(f"{pdf.name}: {pages} page(s), {len(orphans)} orphan(s) (incl. code-head-bottom), "
              f"{len(findings) - len(orphans)} other heading-bottom")
        for finding in findings:
            print(f"  {finding}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
