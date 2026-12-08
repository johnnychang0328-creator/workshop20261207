"""Table column widths for the acceptance documents.

`add_colgroups` inserts a `<colgroup>` with percentage widths into every `<table>` of a rendered
fragment that has none. Widths follow the content: each column gets a weight from the mean display
width of its cells (CJK characters count double), damped by a square root so one long column does
not take the page. The first column gets a narrow band when its cells are identifiers such as
`AC-1` or `US-1`. Output is deterministic: the same fragment always gives the same widths.

Stdlib only. Used by build_pdfs.py; the functions are pure and unit-tested in
tests/test_acceptance_builder.py.
"""

from __future__ import annotations

import html
import math
import re
import unicodedata

MIN_PCT = 7.0
MAX_PCT = 60.0
ID_MIN_PCT = 8.0
ID_MAX_PCT = 11.0
SAMPLE_CAP = 120.0  # display units; one very long cell must not dominate its column

_TABLE = re.compile(r"<table\b[^>]*>.*?</table>", re.DOTALL | re.IGNORECASE)
_OPEN = re.compile(r"<table\b[^>]*>", re.IGNORECASE)
_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.DOTALL | re.IGNORECASE)
_CELL = re.compile(r"<(th|td)\b[^>]*>(.*?)</\1\s*>", re.DOTALL | re.IGNORECASE)
_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_ID_TEXT = re.compile(r"[A-Za-z0-9_./-]{1,12}")


class LayoutError(ValueError):
    """A table has more columns than fit at the minimum width."""


def display_units(text: str) -> float:
    """Approximate width of `text` in half-em units: CJK and full-width 2.0, other printable 1.1."""
    units = 0.0
    for ch in text:
        if ch.isspace():
            units += 0.5
        elif unicodedata.east_asian_width(ch) in ("W", "F"):
            units += 2.0
        else:
            units += 1.1
    return units


def _split(weights: list[float], lows: list[float], highs: list[float]) -> list[float]:
    """Share 100 percent by weight, clamping each column to its band and sharing the rest."""
    if sum(lows) > 100 + 1e-9:
        raise LayoutError(f"{len(weights)} columns cannot each get the minimum {MIN_PCT:g} %")
    result: list[float | None] = [None] * len(weights)
    free = set(range(len(weights)))
    while free:
        room = 100 - sum(v for v in result if v is not None)
        total = sum(weights[i] for i in free)
        share = {i: room * weights[i] / total for i in free}
        outside = [i for i in free if not lows[i] <= share[i] <= highs[i]]
        if not outside:
            for i in free:
                result[i] = share[i]
            break
        for i in outside:
            result[i] = min(max(share[i], lows[i]), highs[i])
            free.discard(i)
    values = [round(v, 2) for v in result if v is not None]
    # Rounding and the case where every column hit a band leave a residue; the widest column absorbs it.
    residue = round(100 - sum(values), 2)
    widest = max(range(len(values)), key=lambda i: values[i])
    values[widest] = round(values[widest] + residue, 2)
    return values


def column_percentages(rows: list[list[str]], has_header: bool) -> list[float]:
    """Percentage widths (sum 100.00) for the columns of `rows`, given as cell texts.

    `rows[0]` is the header when `has_header` is true. Missing cells count as empty.
    """
    if not rows:
        raise LayoutError("table has no rows")
    ncols = max(len(row) for row in rows)
    if ncols == 0:
        raise LayoutError("table has no cells")
    body = rows[1:] if has_header else rows
    weights, lows, highs = [], [], []
    for col in range(ncols):
        samples = [row[col] for row in rows if col < len(row) and row[col]]
        if samples:
            score = sum(min(display_units(s), SAMPLE_CAP) for s in samples) / len(samples)
        else:
            score = 1.0
        weights.append(math.sqrt(max(score, 1.0)))
        ids = [row[col] for row in body if col < len(row) and row[col]]
        if col == 0 and ids and all(_ID_TEXT.fullmatch(t) for t in ids):
            lows.append(ID_MIN_PCT)
            highs.append(ID_MAX_PCT)
        else:
            lows.append(MIN_PCT)
            highs.append(MAX_PCT)
    return _split(weights, lows, highs)


def _cell_text(inner: str) -> str:
    text = _TAG.sub("", _BREAK.sub(" ", inner))
    return " ".join(html.unescape(text).split())


def _table_rows(table: str) -> tuple[list[list[str]], bool]:
    rows: list[list[str]] = []
    header = True
    for row_inner in _ROW.findall(table):
        cells = list(_CELL.finditer(row_inner))
        if not cells:
            continue
        if not rows:
            header = all(m.group(1).lower() == "th" for m in cells)
        rows.append([_cell_text(m.group(2)) for m in cells])
    return rows, header


def _with_colgroup(table: str) -> str:
    rows, has_header = _table_rows(table)
    if not rows:
        return table
    pcts = column_percentages(rows, has_header)
    group = "<colgroup>" + "".join(f'<col style="width: {p:.2f}%">' for p in pcts) + "</colgroup>"
    opening = _OPEN.match(table)
    return table[:opening.end()] + group + table[opening.end():]


def add_colgroups(fragment: str) -> tuple[str, list[str]]:
    """Return (fragment, notes). Tables that already have a `<colgroup>` are left alone.

    A table that cannot fit at the minimum width keeps its original markup and gets a note,
    which the builder reports as an error.
    """
    out: list[str] = []
    notes: list[str] = []
    pos = 0
    for match in _TABLE.finditer(fragment):
        table = match.group()
        out.append(fragment[pos:match.start()])
        if "<colgroup" in table.lower():
            out.append(table)
        else:
            try:
                out.append(_with_colgroup(table))
            except LayoutError as exc:
                notes.append(f"table cannot be laid out: {exc}")
                out.append(table)
        pos = match.end()
    out.append(fragment[pos:])
    return "".join(out), notes
