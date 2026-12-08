"""Tests for tools/acceptance/build_pdfs.py: symbols, placeholders, path guard and CLI.

Temporary project trees come from tempfile. The real repository is read only by the
drift-guard tests at the end. No browser and no network are used.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = PROJECT_ROOT / "tools" / "acceptance" / "build_pdfs.py"


def _load_builder():
    sys.path.insert(0, str(BUILDER_PATH.parent))  # build_pdfs imports layout.py from the same folder
    spec = importlib.util.spec_from_file_location("build_pdfs", BUILDER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_pdfs"] = module
    spec.loader.exec_module(module)
    return module


bp = _load_builder()
lay = sys.modules["layout"]

PY_FIXTURE = '''"""Module docstring."""
import functools


def plain(x):
    """Doc line."""
    return x + 1


@functools.lru_cache(maxsize=None)
def decorated(x):
    return x * 2


class Shop:
    """Class docstring."""

    def total(self):
        def inner():
            return 0
        return inner()

    async def fetch(self):
        return None


async def load():
    def hidden():
        return 1
    return hidden
'''

JS_FIXTURE = """'use strict';

function tricky(items) {
  // a closing brace in a comment } must not end the block
  const open = '{';
  /* a block comment with { braces } */
  const tpl = `value: ${items.map((x) => `[${x}]`).join('}')} done {`;
  const re = /[{}]+/g;
  return tpl.replace(re, '') + open;
}

const pick = (items) => items.filter((x) => x > 0);

async function loadAll(list) {
  return list.map((s) => `${s.id}}`);
}

const make = function (n) {
  return n;
};
"""

SAMPLE_CODE = 'if a < b and c == "x":\n    return "&"\n'

DEFAULT_BODY = "<h2>1 使用者故事</h2>\n<p>內容</p>\n"

FACTS = {
    "commit": "abc1234",
    "generated_at": "2026-12-09 10:00:00",
    "tests_total": 250,
    "tests_ok": 250,
    "tests_by_module": {"test_signups": 40, "test_rules": 12},
}


def _line_of(text: str, prefix: str) -> int:
    for number, line in enumerate(text.split("\n"), start=1):
        if line.startswith(prefix):
            return number
    raise AssertionError(f"no line starts with {prefix!r}")


class Tree:
    """A temporary project root with the folders the builder reads."""

    def __init__(self, test: unittest.TestCase) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="acc-test-")).resolve()
        test.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def write(self, rel: str, text: str) -> Path:
        path = self.dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def fragments(self, **overrides: str) -> None:
        for stem in ("00-overview", "us-1", "us-2", "us-3", "us-4", "us-5", "us-6"):
            self.write(f"acceptance/content/{stem}.html", overrides.get(stem, DEFAULT_BODY))

    def shots(self, shots=(), missing=(), facts=True) -> None:
        for name, caption in shots:
            self.write(f"acceptance/shots/{name}.png", "")
        manifest = {
            "shots": [{"name": n, "file": f"{n}.png", "us": "US-1", "caption": c} for n, c in shots],
            "missing": [{"name": n, "reason": r} for n, r in missing],
        }
        import json
        self.write("acceptance/shots/manifest.json", json.dumps(manifest, ensure_ascii=False))
        if facts:
            self.write("acceptance/facts.json", json.dumps(FACTS, ensure_ascii=False))

    def builder(self):
        return bp.Builder(self.dir)


def run_main(*argv: str, **kwargs) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = bp.main(list(argv), **kwargs)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class PythonSymbolTests(unittest.TestCase):
    def test_top_level_function_class_and_method_ranges(self) -> None:
        first, last = bp.python_symbol_range(PY_FIXTURE, "plain")
        self.assertEqual(first, _line_of(PY_FIXTURE, "def plain"))
        self.assertEqual(last, _line_of(PY_FIXTURE, "    return x + 1"))
        first, last = bp.python_symbol_range(PY_FIXTURE, "Shop.fetch")
        self.assertEqual(first, _line_of(PY_FIXTURE, "    async def fetch"))
        self.assertEqual(last, _line_of(PY_FIXTURE, "        return None"))
        first, last = bp.python_symbol_range(PY_FIXTURE, "Shop")
        self.assertEqual(first, _line_of(PY_FIXTURE, "class Shop"))
        self.assertEqual(last, _line_of(PY_FIXTURE, "        return None"))

    def test_decorator_is_part_of_the_range(self) -> None:
        first, last = bp.python_symbol_range(PY_FIXTURE, "decorated")
        self.assertEqual(first, _line_of(PY_FIXTURE, "@functools.lru_cache"))
        self.assertEqual(last, _line_of(PY_FIXTURE, "    return x * 2"))

    def test_nested_def_is_not_a_top_level_symbol(self) -> None:
        with self.assertRaisesRegex(bp.BuildError, "not found"):
            bp.python_symbol_range(PY_FIXTURE, "inner")
        with self.assertRaisesRegex(bp.BuildError, "not found"):
            bp.python_symbol_range(PY_FIXTURE, "hidden")

    def test_duplicate_top_level_name_is_ambiguous(self) -> None:
        text = "def same():\n    return 1\n\n\ndef same():\n    return 2\n"
        with self.assertRaisesRegex(bp.BuildError, "ambiguous"):
            bp.python_symbol_range(text, "same")


class JavaScriptSymbolTests(unittest.TestCase):
    def test_braces_in_strings_templates_comments_and_regex_are_ignored(self) -> None:
        first, last = bp.js_symbol_range(JS_FIXTURE, "tricky")
        self.assertEqual(first, _line_of(JS_FIXTURE, "function tricky"))
        self.assertEqual(last, _line_of(JS_FIXTURE, "}") )

    def test_arrow_async_and_function_expression_forms_resolve(self) -> None:
        first, last = bp.js_symbol_range(JS_FIXTURE, "pick")
        self.assertEqual((first, last), (_line_of(JS_FIXTURE, "const pick"), _line_of(JS_FIXTURE, "const pick")))
        first, last = bp.js_symbol_range(JS_FIXTURE, "loadAll")
        self.assertEqual(first, _line_of(JS_FIXTURE, "async function loadAll"))
        self.assertEqual(last, _line_of(JS_FIXTURE, "async function loadAll") + 2)
        first, last = bp.js_symbol_range(JS_FIXTURE, "make")
        self.assertEqual(first, _line_of(JS_FIXTURE, "const make"))
        self.assertEqual(last, _line_of(JS_FIXTURE, "const make") + 2)

    def test_unbalanced_block_is_an_error(self) -> None:
        broken = "function broken() {\n  return 1;\n"
        with self.assertRaises(bp.BuildError):
            bp.js_symbol_range(broken, "broken")

    def test_missing_symbol_names_the_symbol(self) -> None:
        with self.assertRaisesRegex(bp.BuildError, "'nowhere'"):
            bp.js_symbol_range(JS_FIXTURE, "nowhere")


class PlaceholderTests(unittest.TestCase):
    def test_data_lines_header_and_real_line_numbers(self) -> None:
        tree = Tree(self)
        tree.write("vsched/sample.py", "a = 1\nb = 2\nc = 3\n")
        tree.fragments(**{"us-1": '<pre data-src="vsched/sample.py" data-lines="2-3"></pre>'})
        tree.shots()
        builder = tree.builder()
        page = builder.build(only="US-1")["US-1-班表與報名"]
        self.assertIn("vsched/sample.py（第 2–3 行）", page)
        self.assertIn('<span class="ln">2</span>b = 2', page)
        self.assertIn('<span class="ln">3</span>c = 3', page)
        self.assertNotIn("a = 1", page)
        self.assertEqual(builder.problems, [])

    def test_data_lines_outside_file_is_an_error(self) -> None:
        tree = Tree(self)
        tree.write("vsched/sample.py", "a = 1\n")
        tree.fragments(**{"us-1": '<pre data-src="vsched/sample.py" data-lines="1-9"></pre>'})
        tree.shots()
        builder = tree.builder()
        builder.build(only="US-1")
        self.assertTrue(any(p.level == "error" and "outside" in p.message for p in builder.problems))

    def test_code_is_html_escaped(self) -> None:
        tree = Tree(self)
        tree.write("vsched/sample.py", SAMPLE_CODE)
        tree.fragments(**{"us-1": '<pre data-src="vsched/sample.py" data-lines="1-2"></pre>'})
        tree.shots()
        page = tree.builder().build(only="US-1")["US-1-班表與報名"]
        self.assertIn("a &lt; b and c == &quot;x&quot;:", page)
        self.assertIn("return &quot;&amp;&quot;", page)
        self.assertNotIn('"x":', page)

    def test_python_symbol_placeholder_renders_the_definition(self) -> None:
        tree = Tree(self)
        tree.write("vsched/mod.py", PY_FIXTURE)
        tree.fragments(**{"us-1": '<pre data-src="vsched/mod.py" data-symbol="plain"></pre>'})
        tree.shots()
        page = tree.builder().build(only="US-1")["US-1-班表與報名"]
        self.assertIn(f"vsched/mod.py（第 {_line_of(PY_FIXTURE, 'def plain')}–", page)
        self.assertIn("def plain(x):", page)

    def test_figure_numbering_resets_per_document(self) -> None:
        tree = Tree(self)
        tree.fragments(
            **{
                "us-1": '<figure data-shot="a"></figure><figure data-shot="b"></figure>',
                "us-2": '<figure data-shot="b"></figure>',
            }
        )
        tree.shots(shots=[("a", "第一張"), ("b", "第二張")])
        outputs = tree.builder().build()
        self.assertIn("圖 1：第一張", outputs["US-1-班表與報名"])
        self.assertIn("圖 2：第二張", outputs["US-1-班表與報名"])
        self.assertIn("圖 1：第二張", outputs["US-2-取消與候補"])
        self.assertNotIn("圖 2", outputs["US-2-取消與候補"])

    def test_missing_shot_becomes_visible_note_and_is_counted(self) -> None:
        tree = Tree(self)
        tree.fragments(**{"us-1": '<figure data-shot="gone"></figure>'})
        tree.shots(missing=[("gone", "瀏覽器未啟動")])
        builder = tree.builder()
        page = builder.build(only="US-1")["US-1-班表與報名"]
        self.assertIn("（此畫面未能擷取：瀏覽器未啟動）", page)
        self.assertEqual(builder.missing_refs, 1)
        self.assertEqual([p.level for p in builder.problems], ["warning"])

    def test_missing_shot_keeps_check_exit_zero(self) -> None:
        tree = Tree(self)
        tree.fragments(**{"us-1": '<figure data-shot="gone"></figure>'})
        tree.shots(missing=[("gone", "無控制項")])
        code, out, err = run_main("--root", str(tree.dir), "--check", allow_stale_facts=True)
        self.assertEqual(code, 0)
        self.assertIn("WARNING", err)
        self.assertIn("1 missing shot", out)

    def test_shot_in_neither_manifest_list_is_an_error(self) -> None:
        tree = Tree(self)
        tree.fragments(**{"us-1": '<figure data-shot="ghost"></figure>'})
        tree.shots()
        builder = tree.builder()
        builder.build(only="US-1")
        self.assertTrue(any(p.level == "error" and "ghost" in p.message for p in builder.problems))

    def test_fact_values_are_resolved(self) -> None:
        tree = Tree(self)
        tree.fragments(
            **{"us-1": '<span data-fact="tests_total"></span> / <span data-fact="tests_module:test_signups"></span>'}
        )
        tree.shots()
        page = tree.builder().build(only="US-1")["US-1-班表與報名"]
        self.assertIn('<span class="fact">250</span> / <span class="fact">40</span>', page)
        self.assertIn("產生日期：2026-12-09 10:00:00", page)
        self.assertIn("commit：abc1234", page)

    def test_unknown_fact_is_an_error(self) -> None:
        tree = Tree(self)
        tree.fragments(**{"us-1": '<span data-fact="tests_nonexistent"></span>'})
        tree.shots()
        builder = tree.builder()
        builder.build(only="US-1")
        self.assertTrue(any("unknown fact" in p.message for p in builder.problems))

    def test_unknown_placeholder_attribute_is_an_error(self) -> None:
        tree = Tree(self)
        tree.fragments(**{"us-1": '<pre data-src="vsched/x.py" data-bogus="1"></pre>'})
        tree.shots()
        builder = tree.builder()
        builder.build(only="US-1")
        self.assertTrue(any("data-bogus" in p.message for p in builder.problems))

    def test_text_placeholder_reads_shot_text_without_bom(self) -> None:
        tree = Tree(self)
        tree.write("acceptance/shots/out.txt", "\ufeff編號,姓名\nV001,虛構甲\n", )
        tree.fragments(**{"us-1": '<pre data-text="shots/out.txt"></pre>'})
        tree.shots()
        page = tree.builder().build(only="US-1")["US-1-班表與報名"]
        self.assertIn("編號,姓名\nV001,虛構甲", page)
        self.assertNotIn("\ufeff", page)

    def test_text_placeholder_must_stay_inside_shots(self) -> None:
        tree = Tree(self)
        tree.write("acceptance/notes.txt", "x")
        tree.fragments(**{"us-1": '<pre data-text="notes.txt"></pre>'})
        tree.shots()
        builder = tree.builder()
        builder.build(only="US-1")
        self.assertTrue(any("must stay inside" in p.message for p in builder.problems))

    def test_output_has_no_external_urls(self) -> None:
        tree = Tree(self)
        tree.fragments(**{"us-1": "<p>見 https://example.com</p>"})
        tree.shots()
        builder = tree.builder()
        outputs = builder.build(only="US-1")
        self.assertEqual(outputs, {})
        self.assertTrue(any("http(s)://" in p.message for p in builder.problems))

    def test_clean_output_contains_no_http_text(self) -> None:
        tree = Tree(self)
        tree.write("vsched/sample.py", SAMPLE_CODE)
        tree.fragments(**{"us-1": '<pre data-src="vsched/sample.py" data-lines="1-2"></pre>'})
        tree.shots()
        outputs = tree.builder().build()
        self.assertEqual(len(outputs), 7)
        for page in outputs.values():
            self.assertNotIn("http://", page)
            self.assertNotIn("https://", page)


class PathGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tree = Tree(self)
        self.tree.write("vsched/ok.py", "x = 1\n")
        self.builder = self.tree.builder()

    def assertRejected(self, raw: str, pattern: str = "") -> None:
        with self.assertRaises(bp.BuildError) as ctx:
            self.builder.source_text(raw)
        if pattern:
            self.assertRegex(ctx.exception.message, pattern)

    def test_parent_traversal_is_rejected(self) -> None:
        self.assertRejected("../x.py", "'..'")
        self.assertRejected("vsched/../ok.py", "'..'")

    def test_absolute_path_outside_root_is_rejected(self) -> None:
        outside = Path(tempfile.mkdtemp(prefix="acc-outside-"))
        self.addCleanup(shutil.rmtree, outside, True)
        target = outside / "secret.py"
        target.write_text("x = 1\n", encoding="utf-8")
        self.assertRejected(target.as_posix(), "outside")

    def test_protected_locations_are_rejected(self) -> None:
        self.tree.write("var/volunteer.db", "x")
        self.tree.write(".git/config", "x")
        self.tree.write(".tmp-verify/x.py", "x")
        self.tree.write("node_modules/x/index.js", "x")
        self.tree.write("vsched/__pycache__/m.py", "x")
        for raw in ("var/volunteer.db", ".git/config", ".tmp-verify/x.py",
                    "node_modules/x/index.js", "vsched/__pycache__/m.py"):
            self.assertRejected(raw, "protected")

    def test_backslash_drive_nul_and_unknown_extension_are_rejected(self) -> None:
        self.tree.write("vsched/data.exe", "x")
        self.tree.write("vsched/.env", "SECRET=1")
        self.assertRejected("vsched\\ok.py", "backslash")
        self.assertRejected("D:ok.py", "drive")
        self.assertRejected("vsched/ok.py\x00", "NUL")
        self.assertRejected("vsched/data.exe", "file type")
        self.assertRejected("vsched/.env", "file type")

    def test_file_over_300_kb_is_rejected(self) -> None:
        self.tree.write("vsched/big.py", "x = 1\n" * (80 * 1024))
        self.assertRejected("vsched/big.py", "larger than")

    def test_symlink_escaping_root_is_rejected(self) -> None:
        outside = Path(tempfile.mkdtemp(prefix="acc-link-"))
        self.addCleanup(shutil.rmtree, outside, True)
        (outside / "target.py").write_text("x = 1\n", encoding="utf-8")
        link = self.tree.dir / "vsched" / "link.py"
        try:
            os.symlink(outside / "target.py", link)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"cannot create symlinks here: {exc}")
        self.assertRejected("vsched/link.py", "outside")


class CliAndBuildTests(unittest.TestCase):
    def test_check_exit_codes_for_clean_and_broken_trees(self) -> None:
        clean = Tree(self)
        clean.fragments()
        clean.shots()
        code, out, _ = run_main("--root", str(clean.dir), "--check", allow_stale_facts=True)
        self.assertEqual(code, 0)
        self.assertIn("OK: 7 document(s) valid", out)
        self.assertFalse((clean.dir / "acceptance" / "html").exists())

        broken = Tree(self)
        broken.fragments(**{"us-1": '<figure data-shot="ghost"></figure>'})
        broken.shots()
        code, _, err = run_main("--root", str(broken.dir), "--check")
        self.assertEqual(code, 1)
        self.assertIn("FAILED", err)
        self.assertFalse((broken.dir / "acceptance" / "html").exists())

    def test_missing_fragment_is_an_error(self) -> None:
        tree = Tree(self)
        tree.fragments()
        (tree.dir / "acceptance" / "content" / "us-6.html").unlink()
        tree.shots()
        code, _, err = run_main("--root", str(tree.dir), "--check", allow_stale_facts=True)
        self.assertEqual(code, 1)
        self.assertIn("us-6.html", err)

    def test_build_writes_identical_bytes_twice(self) -> None:
        tree = Tree(self)
        tree.write("vsched/mod.py", PY_FIXTURE)
        tree.fragments(**{"us-1": '<pre data-src="vsched/mod.py" data-symbol="Shop.fetch"></pre>'})
        tree.shots(shots=[("a", "畫面")])
        code, _, _ = run_main("--root", str(tree.dir), allow_stale_facts=True)
        self.assertEqual(code, 0)
        html_dir = tree.dir / "acceptance" / "html"
        first = {p.name: p.read_bytes() for p in sorted(html_dir.glob("*.html"))}
        self.assertEqual(len(first), 7)
        code, _, _ = run_main("--root", str(tree.dir), allow_stale_facts=True)
        second = {p.name: p.read_bytes() for p in sorted(html_dir.glob("*.html"))}
        self.assertEqual(first, second)

    def test_only_option_selects_one_document(self) -> None:
        tree = Tree(self)
        tree.fragments()
        tree.shots()
        code, _, _ = run_main("--root", str(tree.dir), "--only", "US-4", allow_stale_facts=True)
        self.assertEqual(code, 0)
        written = sorted(p.name for p in (tree.dir / "acceptance" / "html").glob("*.html"))
        self.assertEqual(written, ["US-4-紙本報名匯入.html"])

    def test_help_exits_zero(self) -> None:
        code, out, _ = run_main("--help")
        self.assertEqual(code, 0)
        self.assertIn("--check", out)

    def test_allow_stale_facts_flag_is_rejected_by_argparse(self) -> None:
        tree = Tree(self)
        tree.fragments()
        tree.shots(facts=False)
        code, _, err = run_main("--root", str(tree.dir), "--allow-stale-facts")
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments: --allow-stale-facts", err)
        self.assertFalse((tree.dir / "acceptance" / "html").exists())

    def test_help_does_not_mention_the_stale_facts_bypass(self) -> None:
        code, out, _ = run_main("--help")
        self.assertEqual(code, 0)
        self.assertNotIn("allow-stale", out)
        self.assertNotIn("allow_stale", out)

    def test_css_is_inlined_with_a4_print_rules(self) -> None:
        tree = Tree(self)
        tree.fragments()
        tree.shots()
        page = tree.builder().build(only="US-1")["US-1-班表與報名"]
        self.assertIn("<style>", page)
        self.assertIn("@page { size: A4; margin: 16mm 14mm; }", page)
        self.assertIn('<meta charset="utf-8">', page)
        self.assertIn("Microsoft JhengHei", page)

    def test_cover_warns_when_facts_are_missing(self) -> None:
        tree = Tree(self)
        tree.fragments()
        tree.shots(facts=False)
        builder = tree.builder()
        page = builder.build(only="US-1")["US-1-班表與報名"]
        self.assertIn("產生日期：未知", page)
        self.assertTrue(any("facts.json not found" in p.message for p in builder.problems))


class ColumnLayoutTests(unittest.TestCase):
    """Colgroup widths computed by tools/acceptance/layout.py, and the CSS/print rules that depend on them."""

    @staticmethod
    def _table(rows: list[list[str]], head: bool = True) -> str:
        parts = ["<table>"]
        for number, row in enumerate(rows):
            tag = "th" if head and number == 0 else "td"
            parts.append("<tr>" + "".join(f"<{tag}>{cell}</{tag}>" for cell in row) + "</tr>")
        parts.append("</table>")
        return "".join(parts)

    @staticmethod
    def _widths(table_html: str) -> list[float]:
        return [float(w) for w in re.findall(r'<col style="width: ([0-9.]+)%">', table_html)]

    def test_colgroup_is_inserted_as_first_child_and_sums_to_100(self) -> None:
        table = self._table([["編號", "驗收條件", "證據"], ["AC-1", "使用者可以報名班表", "tests/test_signups.py"]])
        out, notes = lay.add_colgroups(table)
        self.assertEqual(notes, [])
        self.assertTrue(out.startswith("<table><colgroup>"))
        widths = self._widths(out)
        self.assertEqual(len(widths), 3)
        self.assertAlmostEqual(sum(widths), 100.0, places=2)

    def test_identifier_first_column_gets_the_narrow_band(self) -> None:
        rows = [["編號", "驗收條件", "證據"]]
        rows += [[f"AC-{i}", "使用者可以在班表上完成報名、取消並看到候補順序與剩餘名額", f"test_case_{i}"] for i in range(1, 8)]
        widths = self._widths(lay.add_colgroups(self._table(rows))[0])
        self.assertGreaterEqual(widths[0], lay.ID_MIN_PCT)
        self.assertLessEqual(widths[0], lay.ID_MAX_PCT)

    def test_every_column_keeps_at_least_the_minimum_width(self) -> None:
        rows = [["A", "B", "C", "D", "E", "F"], ["x", "y", "z", "w", "v", "u"], ["1", "2", "3", "4", "5", "6"]]
        widths = self._widths(lay.add_colgroups(self._table(rows))[0])
        self.assertEqual(len(widths), 6)
        self.assertTrue(all(w >= lay.MIN_PCT for w in widths), widths)
        self.assertAlmostEqual(sum(widths), 100.0, places=2)

    def test_column_with_the_longest_cells_gets_the_largest_share(self) -> None:
        long_evidence = "tests/test_rebalance.py::RebalanceTests::test_waitlist_promotion_after_demotion"
        rows = [["編號", "驗收條件", "證據"]]
        rows += [[f"AC-{i}", "報名", long_evidence] for i in range(1, 5)]
        widths = self._widths(lay.add_colgroups(self._table(rows))[0])
        self.assertEqual(max(range(3), key=lambda i: widths[i]), 2, widths)
        self.assertGreater(widths[2], widths[1])

    def test_table_with_its_own_colgroup_is_left_untouched(self) -> None:
        table = ('<table><colgroup><col style="width: 30%"><col style="width: 70%"></colgroup>'
                 "<tr><td>a</td><td>b</td></tr></table>")
        self.assertEqual(lay.add_colgroups(table), (table, []))

    def test_widths_are_deterministic(self) -> None:
        rows = [["順序", "代碼", "HTTP", "條件與訊息"], ["1", "DUPLICATE_SIGNUP", "409", "已報名此班別"],
                ["2", "SLOT_CONFLICT", "409", "同一時段已有其他班別"]]
        first = lay.add_colgroups(self._table(rows))
        self.assertEqual(first, lay.add_colgroups(self._table(rows)))
        self.assertEqual(lay.column_percentages(rows, True), lay.column_percentages(rows, True))

    def test_table_that_cannot_fit_is_reported_and_left_as_written(self) -> None:
        table = self._table([[f"c{i}" for i in range(15)]])
        out, notes = lay.add_colgroups(table)
        self.assertEqual(out, table)
        self.assertEqual(len(notes), 1)
        self.assertIn("cannot each get the minimum", notes[0])

    def test_cjk_counts_double_and_ascii_counts_single(self) -> None:
        self.assertEqual(lay.display_units("報名"), 4.0)
        self.assertAlmostEqual(lay.display_units("AB"), 2.2)

    def test_builder_puts_colgroup_into_the_document(self) -> None:
        tree = Tree(self)
        tree.fragments(**{"us-1": "<table><tr><th>編號</th><th>驗收條件</th></tr>"
                                  "<tr><td>AC-1</td><td>可以報名</td></tr></table>"})
        tree.shots()
        builder = tree.builder()
        page = builder.build(only="US-1")["US-1-班表與報名"]
        self.assertEqual(page.count("<colgroup>"), 1)
        self.assertEqual(builder.problems, [])

    def test_builder_reports_an_unfit_table_as_an_error(self) -> None:
        tree = Tree(self)
        tree.fragments(**{"us-1": "<table><tr>" + "".join(f"<th>c{i}</th>" for i in range(15)) + "</tr></table>"})
        tree.shots()
        code, _, err = run_main("--root", str(tree.dir), "--check", allow_stale_facts=True)
        self.assertEqual(code, 1)
        self.assertIn("cannot be laid out", err)

    def test_stylesheet_uses_fixed_tables_and_no_blanket_rules(self) -> None:
        css = (PROJECT_ROOT / "tools" / "acceptance" / "style.css").read_text(encoding="utf-8")
        self.assertIn("table-layout: fixed", css)
        self.assertNotIn("td:first-child", css)
        cell_rule = re.search(r"th, td \{(.*?)\}", css, re.DOTALL)
        self.assertIsNotNone(cell_rule)
        self.assertIn("overflow-wrap: break-word", cell_rule.group(1))
        self.assertIn("word-break: normal", cell_rule.group(1))
        self.assertNotIn("overflow-wrap: anywhere", cell_rule.group(1))

    def test_builder_module_stays_under_700_lines(self) -> None:
        lines = BUILDER_PATH.read_text(encoding="utf-8").count("\n")
        self.assertLess(lines, 700)

    def test_print_script_has_print_media_slices_and_audit_kinds(self) -> None:
        script = (PROJECT_ROOT / "tools" / "acceptance" / "print.mjs").read_text(encoding="utf-8")
        audit = (PROJECT_ROOT / "tools" / "acceptance" / "audit.mjs").read_text(encoding="utf-8")
        self.assertIn("media: 'print'", script)
        self.assertIn("SLICE_HEIGHT = 1123", script)
        self.assertIn("PREVIEW_WIDTH = 794", script)
        self.assertIn("from './audit.mjs'", script)
        for kind in ("overflow", "narrow-cell", "cjk-single-line", "image-overflow", "external-url"):
            self.assertIn(f"'{kind}'", audit)
        self.assertIn("FAILING_KINDS.has(f.kind)", script)

    def test_audit_selftest_documents_its_command_and_stays_out_of_unittest(self) -> None:
        selftest = (PROJECT_ROOT / "tools" / "acceptance" / "audit_selftest.mjs").read_text(encoding="utf-8")
        self.assertIn("node tools/acceptance/audit_selftest.mjs", selftest[:800])
        self.assertIn("os.tmpdir()", selftest)
        self.assertNotIn("tests/", selftest)


class RepositoryDriftGuardTests(unittest.TestCase):
    """These read the real repository files, so a rename breaks the documents early."""

    def setUp(self) -> None:
        self.builder = bp.Builder(PROJECT_ROOT)

    def test_signups_sign_up_and_cancel_resolve(self) -> None:
        for name in ("sign_up", "cancel"):
            first, last = self.builder.symbol_lines("vsched/signups.py", name)
            self.assertLess(first, last, name)

    def test_ui_js_table_resolves(self) -> None:
        first, last = self.builder.symbol_lines("static/ui.js", "table")
        self.assertIn("function table(", self.builder.source_text("static/ui.js")[1].split("\n")[first - 1])

    def test_reports_parse_slot_hours_resolves(self) -> None:
        first, last = self.builder.symbol_lines("vsched/reports.py", "parse_slot_hours")
        self.assertLess(first, last)


if __name__ == "__main__":
    unittest.main()
