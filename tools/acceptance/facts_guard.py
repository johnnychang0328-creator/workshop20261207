"""Freshness guard for acceptance/facts.json (task 2.7).

facts.json holds the test totals that the acceptance documents print. Before the builder writes
anything, this guard compares those totals with the repository:

- the per-module and total test counts, from unittest discovery of tests/ (loading only; no test runs);
- the recorded suite result, which must be `suite_status` OK with `tests_failed` 0.

A mismatch is an error with a message that names the stale modules and the command that fixes it.
A root without a tests/ directory is an error too: freshness cannot be checked there. The only way
past the guard is `allow_stale=True`, which the builder exposes as the keyword-only Python argument
`allow_stale_facts` of `build_pdfs.main`. There is no command-line flag for it.

Findings are plain tuples `(level, project-relative file, message)`; the builder turns them into
its own problem records.
"""

from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path
from typing import Callable

RUN_COMMAND = "python -X utf8 tools/acceptance/run_capture.py"
FACTS_RELATIVE = "acceptance/facts.json"

Finding = tuple[str, str, str]
CountFn = Callable[[Path], tuple[int, dict[str, int]]]


def _flatten(suite: unittest.TestSuite):
    """Yield every TestCase in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def count_repository_tests(root: Path) -> tuple[int, dict[str, int]]:
    """Discover tests/ under `root` without running anything.

    Returns (total, {module: count}) where a module is the dotted name such as "tests.test_signups".
    Raises RuntimeError when a file under tests/ does not import (unittest reports it as a failed test).
    """
    root = Path(root).resolve()
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), top_level_dir=str(root))
    by_module: Counter = Counter()
    total = 0
    for test in _flatten(suite):
        dotted = test.id()
        if not dotted.startswith("tests."):
            raise RuntimeError(f"test did not load from tests/: {dotted}")
        by_module[".".join(dotted.split(".")[:2])] += 1
        total += 1
    return total, dict(sorted(by_module.items()))


def _shown(count: int | None) -> str:
    return "not listed" if count is None else str(count)


def check(root: Path, *, allow_stale: bool = False, count: CountFn | None = None) -> list[Finding]:
    """Return the guard's findings for the project at `root`. An empty list means the facts are fresh."""
    root = Path(root)
    if allow_stale:
        return [("warning", FACTS_RELATIVE, "facts freshness guard bypassed (allow_stale_facts=True, Python API for unit tests only)")]
    if not (root / "tests").is_dir():
        return [("error", "tests", "no tests/ directory under the root, so facts.json freshness cannot be checked")]
    facts_path = root / FACTS_RELATIVE
    if not facts_path.is_file():
        return [("error", FACTS_RELATIVE, f"facts.json is missing. Run: {RUN_COMMAND}")]
    try:
        facts = json.loads(facts_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [("error", FACTS_RELATIVE, f"facts.json cannot be read ({exc}). Run: {RUN_COMMAND}")]
    if not isinstance(facts, dict):
        return [("error", FACTS_RELATIVE, f"facts.json must be a JSON object. Run: {RUN_COMMAND}")]

    findings: list[Finding] = []
    status = facts.get("suite_status")
    failed = facts.get("tests_failed", 0)
    if status != "OK" or not isinstance(failed, int) or failed > 0:
        findings.append((
            "error", FACTS_RELATIVE,
            f"facts.json records a failing suite (suite_status: {status!r}, tests_failed: {failed!r}). "
            f"The acceptance pack needs a passing suite. Run: {RUN_COMMAND}",
        ))

    try:
        total, by_module = (count or _repository_counter())(root)
    except Exception as exc:  # discovery errors are reported as findings, not raised
        findings.append(("error", FACTS_RELATIVE, f"cannot load the test suite for the freshness check: {exc}"))
        return findings

    recorded_total = facts.get("tests_total")
    recorded = facts.get("tests_by_module")
    recorded = recorded if isinstance(recorded, dict) else {}
    differing = sorted(m for m in set(recorded) | set(by_module) if recorded.get(m) != by_module.get(m))
    if recorded_total != total or differing:
        names = "; ".join(
            f"{module} (facts {_shown(recorded.get(module))}, repo {_shown(by_module.get(module))})"
            for module in differing
        ) or "none"
        findings.append((
            "error", FACTS_RELATIVE,
            f"facts.json is stale: it says {recorded_total} tests, the repository has {total} "
            f"(modules that differ: {names}). Run: {RUN_COMMAND}",
        ))
    return findings


def _repository_counter() -> CountFn:
    # Looked up at call time, so a test can patch `count_repository_tests` in this module.
    return count_repository_tests
