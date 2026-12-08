"""Tests for tools/acceptance/facts_guard.py and the facts.json rule of run_capture.py (task 2.7).

The guard is tested with a stub counter, so the expected numbers do not change when tests are added.
Only the CLI tests call build_pdfs.main, with the counter patched. No browser, no node, no real capture.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "tools" / "acceptance"))

import facts_guard as fg  # noqa: E402
import run_capture as rc  # noqa: E402
from tests.test_acceptance_builder import Tree, run_main  # noqa: E402
FRESH_FACTS = {
    "tests_total": 3,
    "tests_ok": 3,
    "tests_failed": 0,
    "tests_skipped": 0,
    "suite_status": "OK",
    "tests_by_module": {"tests.test_a": 2, "tests.test_b": 1},
}
REPO_FRESH = (3, {"tests.test_a": 2, "tests.test_b": 1})
RUN_HINT = "python -X utf8 tools/acceptance/run_capture.py"


class FactsGuardTests(unittest.TestCase):
    """facts_guard.check with a stub counter, so the expected counts never depend on the real suite."""

    def _tree(self, facts) -> Tree:
        tree = Tree(self)
        tree.write("tests/__init__.py", "")
        if facts is not None:
            tree.write("acceptance/facts.json", json.dumps(facts, ensure_ascii=False))
        return tree

    def _check(self, facts, repo, **kwargs):
        tree = self._tree(facts)
        calls = []

        def counter(root):
            calls.append(root)
            return repo

        return fg.check(tree.dir, count=counter, **kwargs), calls

    def test_fresh_facts_pass(self) -> None:
        findings, calls = self._check(FRESH_FACTS, REPO_FRESH)
        self.assertEqual(findings, [])
        self.assertEqual(len(calls), 1)

    def test_stale_total_fails_with_the_exact_message(self) -> None:
        findings, _ = self._check(dict(FRESH_FACTS, tests_total=2), REPO_FRESH)
        self.assertEqual(findings, [(
            "error", "acceptance/facts.json",
            "facts.json is stale: it says 2 tests, the repository has 3 (modules that differ: none). "
            f"Run: {RUN_HINT}",
        )])

    def test_differing_module_is_named_with_both_counts(self) -> None:
        facts = dict(FRESH_FACTS, tests_by_module={"tests.test_a": 2, "tests.test_b": 1})
        repo = (3, {"tests.test_a": 2, "tests.test_c": 1})
        findings, _ = self._check(facts, repo)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0][2], (
            "facts.json is stale: it says 3 tests, the repository has 3 (modules that differ: "
            "tests.test_b (facts 1, repo not listed); tests.test_c (facts not listed, repo 1)). "
            f"Run: {RUN_HINT}"
        ))

    def test_failed_suite_status_fails_even_when_counts_match(self) -> None:
        findings, _ = self._check(dict(FRESH_FACTS, suite_status="FAILED", tests_failed=1), REPO_FRESH)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0][0], "error")
        self.assertIn("records a failing suite (suite_status: 'FAILED', tests_failed: 1)", findings[0][2])
        self.assertIn(RUN_HINT, findings[0][2])

    def test_passing_status_with_failed_tests_still_fails(self) -> None:
        findings, _ = self._check(dict(FRESH_FACTS, tests_failed=2), REPO_FRESH)
        self.assertEqual(len(findings), 1)
        self.assertIn("tests_failed: 2", findings[0][2])

    def test_allow_stale_bypasses_every_check(self) -> None:
        facts = dict(FRESH_FACTS, tests_total=9, suite_status="FAILED", tests_failed=4)
        findings, calls = self._check(facts, REPO_FRESH, allow_stale=True)
        self.assertEqual([level for level, _, _ in findings], ["warning"])
        self.assertIn("allow_stale_facts", findings[0][2])
        self.assertEqual(calls, [])

    def test_message_does_not_depend_on_dict_order(self) -> None:
        repo_a = (3, {"tests.test_c": 1, "tests.test_a": 2})
        repo_b = (3, {"tests.test_a": 2, "tests.test_c": 1})
        facts_a = dict(FRESH_FACTS, tests_by_module={"tests.test_b": 1, "tests.test_a": 2})
        facts_b = dict(FRESH_FACTS, tests_by_module={"tests.test_a": 2, "tests.test_b": 1})
        first, _ = self._check(facts_a, repo_a)
        second, _ = self._check(facts_b, repo_b)
        again, _ = self._check(facts_a, repo_a)
        self.assertEqual(first, second)
        self.assertEqual(first, again)
        self.assertLess(first[0][2].index("tests.test_b"), first[0][2].index("tests.test_c"))

    def test_tree_without_tests_directory_is_an_error_not_a_skip(self) -> None:
        tree = Tree(self)
        tree.write("acceptance/facts.json", json.dumps(dict(FRESH_FACTS, tests_total=99)))
        calls = []

        def counter(root):
            calls.append(root)
            return REPO_FRESH

        findings = fg.check(tree.dir, count=counter)
        self.assertEqual(findings, [(
            "error", "tests", "no tests/ directory under the root, so facts.json freshness cannot be checked",
        )])
        self.assertEqual(calls, [])

    def test_missing_facts_file_is_an_error(self) -> None:
        findings, calls = self._check(None, REPO_FRESH)
        self.assertEqual(findings, [("error", "acceptance/facts.json", f"facts.json is missing. Run: {RUN_HINT}")])
        self.assertEqual(calls, [])

    def test_discovery_failure_is_reported_not_raised(self) -> None:
        tree = self._tree(FRESH_FACTS)

        def broken(root):
            raise RuntimeError("boom")

        self.assertEqual(fg.check(tree.dir, count=broken), [(
            "error", "acceptance/facts.json",
            "cannot load the test suite for the freshness check: boom",
        )])

    def test_cli_check_fails_on_stale_facts(self) -> None:
        tree = self._tree(dict(FRESH_FACTS, tests_total=2))
        tree.fragments()
        tree.shots(facts=False)
        with mock.patch.object(fg, "count_repository_tests", return_value=REPO_FRESH):
            code, _, err = run_main("--root", str(tree.dir), "--check")
        self.assertEqual(code, 1)
        self.assertIn("facts.json is stale: it says 2 tests, the repository has 3", err)
        self.assertIn("Nothing was written.", err)

    def test_cli_build_with_stale_facts_exits_1_and_writes_nothing(self) -> None:
        tree = self._tree(dict(FRESH_FACTS, tests_total=2))
        tree.fragments()
        tree.shots(facts=False)
        with mock.patch.object(fg, "count_repository_tests", return_value=REPO_FRESH):
            code, out, err = run_main("--root", str(tree.dir))
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("facts.json is stale", err)
        self.assertFalse((tree.dir / "acceptance" / "html").exists())

    def test_python_api_allow_stale_facts_still_builds_documents(self) -> None:
        tree = self._tree(dict(FRESH_FACTS, tests_total=2))
        tree.fragments()
        tree.shots(facts=False)
        with mock.patch.object(fg, "count_repository_tests", return_value=REPO_FRESH) as counter:
            code, _, err = run_main("--root", str(tree.dir), allow_stale_facts=True)
        self.assertEqual(code, 0, err)
        self.assertEqual(counter.call_count, 0)
        self.assertEqual(len(list((tree.dir / "acceptance" / "html").glob("*.html"))), 7)

    def test_cli_passes_with_fresh_facts(self) -> None:
        tree = self._tree(FRESH_FACTS)
        tree.fragments()
        tree.shots(facts=False)
        with mock.patch.object(fg, "count_repository_tests", return_value=REPO_FRESH):
            code, out, err = run_main("--root", str(tree.dir), "--check")
        self.assertEqual(code, 0, err)
        self.assertIn("OK: 7 document(s) valid", out)


class RunCaptureFactsTests(unittest.TestCase):
    """The launcher writes facts.json only after a passing suite. Capture, suite and counts are stubbed."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="acc-facts-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.facts = self.tmp / "facts.json"

    def _run(self, status: str, failed: int) -> tuple[int, str]:
        suite = {"tests_ran": 3, "tests_ok": 3 - failed, "tests_failed": failed,
                 "tests_skipped": 0, "suite_status": status}
        stderr = io.StringIO()
        with mock.patch.object(rc, "FACTS_PATH", self.facts), \
                mock.patch.object(rc, "PROJECT_ROOT", self.tmp), \
                mock.patch.object(rc, "reconfigure_stdio"), \
                mock.patch.object(rc, "_capture", return_value=0), \
                mock.patch.object(rc, "_run_suite", return_value=suite), \
                mock.patch.object(rc, "count_repository_tests", return_value=(3, {"tests.test_a": 3})), \
                mock.patch.object(rc, "_commit", return_value="abc1234"), \
                mock.patch.object(rc, "_sample_import", return_value={}), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
            code = rc.main()
        return code, stderr.getvalue()

    def test_failed_suite_removes_the_old_facts_file_and_exits_1(self) -> None:
        self.facts.write_text("{}", encoding="utf-8")
        code, err = self._run("FAILED", 1)
        self.assertEqual(code, 1)
        self.assertFalse(self.facts.exists())
        self.assertIn("facts.json removed and not written", err)

    def test_failed_suite_without_an_old_file_writes_nothing(self) -> None:
        code, _ = self._run("FAILED", 2)
        self.assertEqual(code, 1)
        self.assertFalse(self.facts.exists())

    def test_passing_suite_writes_facts(self) -> None:
        code, _ = self._run("OK", 0)
        self.assertEqual(code, 0)
        written = json.loads(self.facts.read_text(encoding="utf-8"))
        self.assertEqual(written["suite_status"], "OK")
        self.assertEqual(written["tests_total"], 3)
        self.assertEqual(written["tests_by_module"], {"tests.test_a": 3})


if __name__ == "__main__":
    unittest.main()
