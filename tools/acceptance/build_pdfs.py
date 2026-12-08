"""Build the acceptance-pack HTML documents from content fragments.

Reads `acceptance/content/*.html`, `acceptance/shots/manifest.json`, `acceptance/facts.json`
and the repository files named by `data-src`, and writes one self-contained HTML per document
to `acceptance/html/`. Source files are read as text and never executed.

Placeholders (empty elements in a fragment): `<figure data-shot="NAME">`,
`<pre data-src="PATH" data-symbol="NAME">`, `<pre data-src="PATH" data-lines="a-b">`,
`<pre data-text="shots/FILE.txt">`, `<span data-fact="KEY">`.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
import facts_guard
import layout
from source_symbols import BuildError, js_symbol_range, python_symbol_range

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CSS_PATH = Path(__file__).resolve().with_name("style.css")
OUTPUT_DIR = Path("acceptance") / "html"
MAX_SOURCE_BYTES = 300 * 1024
ALLOWED_SUFFIXES = frozenset({".py", ".js", ".css", ".html", ".json", ".md", ".txt", ".csv"})
FORBIDDEN_PARTS = frozenset({"var", ".tmp-verify", ".git", "node_modules", "__pycache__"})
KNOWN_DATA_ATTRS = frozenset({"data-shot", "data-src", "data-symbol", "data-lines", "data-text", "data-fact"})
FACT_KEYS = frozenset({"tests_total", "tests_ok", "commit", "generated_at"})
SHORT_BLOCK_LINES = 40

# (fragment file stem, output file stem, cover label, heading)
DOCUMENTS = (
    ("00-overview", "00-整體說明", "總覽", "整體說明"),
    ("us-1", "US-1-班表與報名", "US-1", "班表與報名"),
    ("us-2", "US-2-取消與候補", "US-2", "取消與候補"),
    ("us-3", "US-3-隊長總覽與匯出", "US-3", "隊長總覽與匯出"),
    ("us-4", "US-4-紙本報名匯入", "US-4", "紙本報名匯入"),
    ("us-5", "US-5-出勤與停權", "US-5", "出勤與停權"),
    ("us-6", "US-6-服務時數報表", "US-6", "服務時數報表"),
)

_EMPTY_ELEMENT = re.compile(r"<(figure|pre|span)((?:\s[^<>]*)?)>\s*</\1\s*>")
_ATTR = re.compile(r"""([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'<>=`]+))""")
_LEFTOVER = re.compile(r"data-(?:shot|src|symbol|lines|text|fact)\s*=")
_SHOT_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
_LINES = re.compile(r"(\d+)-(\d+)")
_EXTERNAL = re.compile(r"https?://", re.IGNORECASE)


@dataclass(frozen=True)
class Problem:
    level: str  # "error" or "warning"
    where: str  # project-relative file, with ":line" when known
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper()} {self.where}: {self.message}"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)



# ---------- Placeholder parsing helpers ----------

def _parse_attrs(raw: str | None) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for m in _ATTR.finditer(raw or ""):
        value = next(v for v in (m.group(2), m.group(3), m.group(4)) if v is not None)
        attrs[m.group(1).lower()] = value
    return attrs


def _field(entry: object, key: str) -> str:
    value = entry.get(key) if isinstance(entry, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise BuildError(f"manifest entry needs a non-empty string {key!r}: {entry!r}")
    return value


# ---------- Builder ----------

class Builder:
    """Renders the documents of one project root and collects problems instead of stopping."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.acceptance = self.root / "acceptance"
        self.content_dir = self.acceptance / "content"
        self.shots_dir = self.acceptance / "shots"
        self.problems: list[Problem] = []
        self.shots: dict[str, dict[str, str]] = {}
        self.missing: dict[str, str] = {}
        self.facts: dict = {}
        self.facts_loaded = False
        self.figure_total = 0
        self.missing_refs = 0
        self._figure_no = 0
        self._cache: dict[Path, str] = {}
        self._css = CSS_PATH.read_text(encoding="utf-8")

    # -- problems and paths

    def _rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def _problem(self, level: str, where: str, message: str) -> None:
        self.problems.append(Problem(level, where, message))

    def guard_path(
        self,
        raw: str,
        base: Path,
        *,
        under: Path | None = None,
        suffixes: frozenset[str] = ALLOWED_SUFFIXES,
        max_bytes: int | None = MAX_SOURCE_BYTES,
    ) -> Path:
        """Resolve `raw` against `base` and return it only if it is a readable file that is allowed to be included."""
        if not isinstance(raw, str) or raw.strip() == "":
            raise BuildError("empty path")
        if "\x00" in raw:
            raise BuildError("path contains a NUL byte")
        if "\\" in raw:
            raise BuildError(f"backslash not allowed in path {raw!r}")
        if ":" in raw:
            raise BuildError(f"drive or stream syntax not allowed in path {raw!r}")
        segments = raw.split("/")
        if ".." in segments:
            raise BuildError(f"'..' not allowed in path {raw!r}")
        if any(seg.lower() in FORBIDDEN_PARTS for seg in segments):
            raise BuildError(f"protected location in path {raw!r}")
        try:
            resolved = (base / raw).resolve()
        except (OSError, RuntimeError) as exc:
            raise BuildError(f"cannot resolve path {raw!r}: {exc}") from exc
        if not resolved.is_relative_to(self.root):
            raise BuildError(f"path {raw!r} resolves outside the project root")
        if any(part.lower() in FORBIDDEN_PARTS for part in resolved.relative_to(self.root).parts):
            raise BuildError(f"path {raw!r} resolves into a protected location")
        if under is not None and not resolved.is_relative_to(under.resolve()):
            raise BuildError(f"path {raw!r} must stay inside {self._rel(under)}/")
        if resolved.suffix.lower() not in suffixes:
            raise BuildError(f"file type not allowed: {raw!r}")
        if not resolved.is_file():
            raise BuildError(f"file not found: {raw!r}")
        if max_bytes is not None and resolved.stat().st_size > max_bytes:
            raise BuildError(f"file is larger than {max_bytes} bytes: {raw!r}")
        return resolved

    def source_text(self, raw: str) -> tuple[Path, str]:
        path = self.guard_path(raw, self.root, under=self.root)
        if path not in self._cache:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise BuildError(f"{raw!r} is not UTF-8 text") from exc
            self._cache[path] = text.replace("\r\n", "\n")
        return path, self._cache[path]

    def symbol_lines(self, raw: str, name: str) -> tuple[int, int]:
        """Return the 1-based (first, last) lines of `name` in `raw` (.py or .js)."""
        path, text = self.source_text(raw)
        if path.suffix.lower() == ".py":
            return python_symbol_range(text, name)
        if path.suffix.lower() == ".js":
            return js_symbol_range(text, name)
        raise BuildError("data-symbol is supported for .py and .js files only")

    # -- manifest and facts

    def load_manifest(self) -> None:
        path = self.shots_dir / "manifest.json"
        where = self._rel(path)
        if not path.is_file():
            self._problem("warning", where, "manifest.json not found; every shot reference will fail")
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self._problem("error", where, f"cannot read manifest: {exc}")
            return
        shots = data.get("shots", []) if isinstance(data, dict) else None
        missing = data.get("missing", []) if isinstance(data, dict) else None
        if not isinstance(shots, list) or not isinstance(missing, list):
            self._problem("error", where, "manifest must be an object with list fields shots and missing")
            return
        for entry in shots:
            try:
                name = _field(entry, "name")
                caption = _field(entry, "caption")
                file_name = _field(entry, "file")
                if not _SHOT_NAME.fullmatch(name):
                    raise BuildError(f"invalid shot name {name!r}")
                if name in self.shots:
                    raise BuildError(f"duplicate shot {name!r}")
                self.guard_path(file_name, self.shots_dir, under=self.shots_dir,
                                suffixes=frozenset({".png"}), max_bytes=None)
            except BuildError as exc:
                self._problem("error", where, exc.message)
                continue
            self.shots[name] = {"file": file_name, "caption": caption}
        for entry in missing:
            try:
                name = _field(entry, "name")
                reason = _field(entry, "reason")
            except BuildError as exc:
                self._problem("error", where, exc.message)
                continue
            self.missing[name] = reason
        for name in sorted(set(self.shots) & set(self.missing)):
            self._problem("error", where, f"shot {name!r} is listed in both shots and missing")

    def load_facts(self) -> None:
        path = self.acceptance / "facts.json"
        where = self._rel(path)
        if not path.is_file():
            self._problem("warning", where, "facts.json not found; fact placeholders will fail and the cover shows 未知")
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self._problem("error", where, f"cannot read facts: {exc}")
            return
        if not isinstance(data, dict) or not isinstance(data.get("tests_by_module", {}), dict):
            self._problem("error", where, "facts.json must be an object (tests_by_module must be an object)")
            return
        self.facts = data
        self.facts_loaded = True

    # -- placeholders

    def _fact(self, key: str) -> str:
        if not self.facts_loaded:
            raise BuildError(f"fact {key!r} cannot be resolved: facts.json is missing")
        if key.startswith("tests_module:"):
            module = key.split(":", 1)[1]
            table = self.facts.get("tests_by_module", {})
            if module not in table:
                raise BuildError(f"unknown fact {key!r} (no module {module!r} in tests_by_module)")
            value = table[module]
        elif key in FACT_KEYS:
            if key not in self.facts:
                raise BuildError(f"fact {key!r} is missing from facts.json")
            value = self.facts[key]
        else:
            raise BuildError(f"unknown fact {key!r}")
        return f'<span class="fact">{esc(value)}</span>'

    def _figure(self, name: str, where: str) -> str:
        if not _SHOT_NAME.fullmatch(name):
            raise BuildError(f"invalid shot name {name!r}")
        self._figure_no += 1
        self.figure_total += 1
        number = self._figure_no
        if name in self.shots:
            entry = self.shots[name]
            body = f'<img src="../shots/{esc(entry["file"])}" alt="{esc(entry["caption"])}">'
            caption, css = entry["caption"], "shot"
        elif name in self.missing:
            reason = self.missing[name]
            self.missing_refs += 1
            self._problem("warning", where, f"shot {name!r} is missing: {reason}")
            body = f'<div class="missing-note">（此畫面未能擷取：{esc(reason)}）</div>'
            caption, css = f"未能擷取的畫面（{name}）", "shot missing"
        else:
            raise BuildError(f"shot {name!r} is in neither manifest shots nor missing")
        return f'<figure class="{css}">{body}<figcaption>圖 {number}：{esc(caption)}</figcaption></figure>'

    def _text_block(self, rel: str) -> str:
        path = self.guard_path(rel, self.acceptance, under=self.shots_dir, suffixes=frozenset({".txt"}))
        try:
            text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").rstrip("\n")
        except UnicodeDecodeError as exc:
            raise BuildError(f"{rel!r} is not UTF-8 text") from exc
        return (f'<div class="code"><div class="code-head">{esc(rel)}</div>'
                f'<pre class="textout">{esc(text)}</pre></div>')

    def _code_block(self, raw: str, symbol: str | None, lines_spec: str | None) -> str:
        _, text = self.source_text(raw)
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        if symbol is not None:
            first, last = self.symbol_lines(raw, symbol)
        else:
            match = _LINES.fullmatch(lines_spec or "")
            if not match:
                raise BuildError(f"data-lines must look like a-b, got {lines_spec!r}")
            first, last = int(match.group(1)), int(match.group(2))
            if not 1 <= first <= last <= len(lines):
                raise BuildError(f"data-lines {lines_spec} is outside 1-{len(lines)} of {raw}")
        width = len(str(last))
        rows = "".join(
            f'<span class="cl"><span class="ln">{n:>{width}}</span>{esc(lines[n - 1])}</span>'
            for n in range(first, last + 1)
        )
        css = "code short" if last - first + 1 <= SHORT_BLOCK_LINES else "code"
        return (f'<div class="{css}"><div class="code-head">{esc(raw)}（第 {first}–{last} 行）</div>'
                f'<pre class="code-body">{rows}</pre></div>')

    def _placeholder(self, tag: str, attrs: dict[str, str], where: str) -> str:
        keys = {k for k in attrs if k.startswith("data-")}
        unknown = sorted(keys - KNOWN_DATA_ATTRS)
        if unknown:
            raise BuildError(f"unknown placeholder attribute {unknown[0]!r} on <{tag}>")
        if tag == "figure":
            if keys != {"data-shot"}:
                raise BuildError('<figure> placeholder must be <figure data-shot="NAME"></figure>')
            return self._figure(attrs["data-shot"], where)
        if tag == "span":
            if keys != {"data-fact"}:
                raise BuildError('<span> placeholder must be <span data-fact="KEY"></span>')
            return self._fact(attrs["data-fact"])
        if keys == {"data-text"}:
            return self._text_block(attrs["data-text"])
        selectors = keys & {"data-symbol", "data-lines"}
        if "data-src" not in keys or not keys <= {"data-src", "data-symbol", "data-lines"} or len(selectors) != 1:
            raise BuildError('<pre> placeholder needs data-src with exactly one of data-symbol or data-lines, or data-text alone')
        if "data-symbol" in keys:
            return self._code_block(attrs["data-src"], attrs["data-symbol"], None)
        return self._code_block(attrs["data-src"], None, attrs["data-lines"])

    def render_fragment(self, where: str, text: str) -> str:
        """Replace every placeholder in one fragment. Errors are recorded with file and line."""
        self._figure_no = 0
        spans: list[tuple[int, int]] = []
        parts: list[str] = []
        pos = 0
        for match in _EMPTY_ELEMENT.finditer(text):
            if "data-" not in (match.group(2) or ""):
                continue
            line = text.count("\n", 0, match.start()) + 1
            spans.append((match.start(), match.end()))
            parts.append(text[pos:match.start()])
            try:
                attrs = _parse_attrs(match.group(2))
                parts.append(self._placeholder(match.group(1), attrs, f"{where}:{line}"))
            except BuildError as exc:
                self._problem("error", f"{where}:{line}", exc.message)
            pos = match.end()
        parts.append(text[pos:])
        for match in _LEFTOVER.finditer(text):
            if not any(start <= match.start() < end for start, end in spans):
                line = text.count("\n", 0, match.start()) + 1
                self._problem("error", f"{where}:{line}",
                              'data-* placeholder is not valid here; use an empty <figure>, <pre> or <span> element')
        return "".join(parts)

    # -- documents

    def _page(self, label: str, heading: str, body: str) -> str:
        generated = str(self.facts.get("generated_at", "未知"))
        commit = str(self.facts.get("commit", "未知"))
        cover = (
            '<header class="cover">'
            f'<p class="cover-label">{esc(label)}</p>'
            f"<h1>{esc(heading)}</h1>"
            f'<p class="cover-meta">產生日期：{esc(generated)}　commit：{esc(commit)}</p>'
            '<p class="cover-meta">志工資料為虛構示範資料。</p>'
            "</header>"
        )
        return (
            '<!DOCTYPE html>\n<html lang="zh-Hant">\n<head>\n<meta charset="utf-8">\n'
            f"<title>{esc(heading)}</title>\n<style>\n{self._css}\n</style>\n</head>\n<body>\n"
            f"{cover}\n<main>\n{body}\n</main>\n</body>\n</html>\n"
        )

    def build_document(self, fragment_stem: str, label: str, heading: str) -> str | None:
        path = self.content_dir / f"{fragment_stem}.html"
        where = self._rel(path)
        if not path.is_file():
            self._problem("error", where, "content fragment not found")
            return None
        body, notes = layout.add_colgroups(self.render_fragment(where, path.read_text(encoding="utf-8")))
        self.problems.extend(Problem("error", where, note) for note in notes)
        page = self._page(label, heading, body)
        if _EXTERNAL.search(page):
            self._problem("error", where, "generated HTML contains an http(s):// URL; remove it from the text or code")
            return None
        return page

    def build(self, only: str | None = None) -> dict[str, str]:
        """Return {output stem: HTML} for the selected documents. Problems go to `self.problems`."""
        self.load_manifest()
        self.load_facts()
        selected = [
            doc for doc in DOCUMENTS
            if only is None or only.lower() in {doc[0].lower(), doc[1].lower(), doc[2].lower()}
        ]
        if only is not None and not selected:
            self._problem("error", "--only", f"no document matches {only!r}")
        outputs: dict[str, str] = {}
        for fragment_stem, out_stem, label, heading in selected:
            page = self.build_document(fragment_stem, label, heading)
            if page is not None:
                outputs[out_stem] = page
        return outputs

    def write(self, outputs: dict[str, str]) -> list[Path]:
        out_dir = self.root / OUTPUT_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = []
        for out_stem, page in outputs.items():
            paths.append(out_dir / f"{out_stem}.html")
            paths[-1].write_bytes(page.encode("utf-8"))
        return paths


def main(argv: list[str] | None = None, *, allow_stale_facts: bool = False) -> int:
    """Run the builder CLI. `allow_stale_facts` is a keyword-only Python API switch for unit tests
    that build from temporary trees with fake facts. It is deliberately not a command-line option,
    so a stale facts.json always fails the CLI."""
    parser = argparse.ArgumentParser(description="Build the acceptance-pack HTML documents from acceptance/content.")
    parser.add_argument("--check", action="store_true", help="validate every fragment and write nothing")
    parser.add_argument("--only", metavar="DOC",
                        help="build one document: US-4, us-4, the fragment name or the output name")
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT, metavar="PATH",
                        help="project root (default: the repository root)")
    args = parser.parse_args(argv)

    builder = Builder(args.root)
    builder.problems.extend(Problem(*f) for f in facts_guard.check(builder.root, allow_stale=allow_stale_facts))
    outputs = builder.build(only=args.only)
    for problem in builder.problems:
        print(problem, file=sys.stderr)
    errors = [p for p in builder.problems if p.level == "error"]
    warnings = len(builder.problems) - len(errors)
    if errors:
        print(f"FAILED: {len(errors)} error(s), {warnings} warning(s). Nothing was written.", file=sys.stderr)
        return 1
    if args.check:
        print(f"OK: {len(outputs)} document(s) valid; {builder.figure_total} figure reference(s), "
              f"{builder.missing_refs} missing shot(s) (warnings).")
        return 0
    paths = builder.write(outputs)
    for path in paths:
        print(f"wrote {builder._rel(path)}")
    print(f"{len(paths)} document(s) written, {warnings} warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
