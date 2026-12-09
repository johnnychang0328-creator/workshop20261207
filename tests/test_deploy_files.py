"""Static checks for the Vercel deployment files (vercel.json, requirements.txt,
.python-version, .vercelignore, .gitignore).

The checks read local files only: no network, no Vercel CLI, no clock.
They encode the rules from docs/vercel-deployment-analysis.md and
.kiro/specs/2026-12-08-vercel-wsgi/decisions.md. Whether Vercel routes and
bundles the app as expected can only be confirmed by a real deployment.
"""

import fnmatch
import json
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Keys documented for the vercel.json top level and for a functions entry
# (https://vercel.com/docs/project-configuration/vercel-json).
DOCUMENTED_TOP_KEYS = {"$schema", "functions", "rewrites"}
DOCUMENTED_FUNCTION_KEYS = {"includeFiles", "excludeFiles", "maxDuration"}
# Python versions listed in
# https://vercel.com/docs/functions/runtimes/python/python-version
DOCUMENTED_PYTHON_VERSIONS = {"3.12", "3.13", "3.14"}

PRIVATE_PATTERNS = [
    "acceptance/", "tools/", "tests/", "issues/", "docs/", ".kiro/",
    ".tmp-verify/", "var/", "signups.csv", "*.pdf", "pm回覆.txt",
    "產出驗收文件.txt", "需求文檔.txt", "cortex*", "*.bak-*",
    "*.db", "*.db-wal", "*.db-shm",
]

# Patterns that must already be in .gitignore before this task.
GITIGNORE_EXISTING = [
    "var/", ".tmp-verify/", "__pycache__/", "*.pyc", "*.db", "*.db-wal",
    "*.db-shm", "*.bak-*", ".kiro/archive/", ".kiro/logs/",
    "acceptance/html/", "acceptance/preview/",
]

# The function entry file. Vercel bundles it as the entrypoint, so it is not
# listed in includeFiles.
ENTRY_FILE = "api/index.py"

# includeFiles must list exactly these. app.py and vsched/ are the code that
# api/index.py imports (by name, through the sys.path insert in the shim).
# static/ and data/ are opened by path at runtime, so the bundler cannot see them.
RUNTIME_INCLUDE = ["app.py", "vsched/**", "static/**", "data/**"]

# Personal or delivery files. No includeFiles pattern may match any of them.
PERSONAL_OR_DELIVERY_NAMES = {"signups.csv", "pm回覆.txt", "產出驗收文件.txt", "需求文檔.txt"}
PERSONAL_OR_DELIVERY_PREFIXES = ("acceptance/", "issues/", ".kiro/", "var/", "tests/", "tools/", "docs/")
PERSONAL_OR_DELIVERY_SEGMENT_GLOBS = ("*.pdf", "cortex*")

# Directories the repository walk does not enter. __pycache__ holds bytecode that
# Python writes on import; excludeFiles and .vercelignore drop it on purpose, so it
# is not a file the include list should reach.
WALK_SKIP_DIRS = {".git", ".tmp-verify", "node_modules", "__pycache__"}


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def _vercel_json():
    return json.loads(_read("vercel.json"))


def _brace_items(glob_group):
    """Split a glob group such as '{a/**,b/**}' into ['a/**', 'b/**']."""
    inner = glob_group.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1]
    return [item.strip() for item in inner.split(",") if item.strip()]


def _vercelignore_patterns():
    lines = _read(".vercelignore").splitlines()
    return [line.strip() for line in lines
            if line.strip() and not line.lstrip().startswith("#")]


def _glob_match(rel, pattern):
    """Match a posix path against a Vercel-style glob, one path segment at a time.

    `**` matches zero or more whole segments. Any other segment uses fnmatch,
    so `*` and `?` never cross a `/`.
    """
    return _match_segments(rel.split("/"), pattern.split("/"))


def _match_segments(path, pattern):
    if not pattern:
        return not path
    head, rest = pattern[0], pattern[1:]
    if head == "**":
        return any(_match_segments(path[i:], rest) for i in range(len(path) + 1))
    if not path:
        return False
    return fnmatch.fnmatchcase(path[0], head) and _match_segments(path[1:], rest)


def _matches_any(rel, globs):
    return any(_glob_match(rel, glob) for glob in globs)


def _is_personal_or_delivery(rel):
    if rel in PERSONAL_OR_DELIVERY_NAMES or rel.startswith(PERSONAL_OR_DELIVERY_PREFIXES):
        return True
    parts = rel.split("/")
    return any(fnmatch.fnmatchcase(part, glob)
               for part in parts for glob in PERSONAL_OR_DELIVERY_SEGMENT_GLOBS)


def _repo_files():
    """Every file in the repository as a posix path, found by os.walk (no git)."""
    found = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in WALK_SKIP_DIRS]
        for name in filenames:
            found.append((Path(dirpath) / name).relative_to(ROOT).as_posix())
    return sorted(found)


def _shim_chain_files():
    """app.py and every top-level vsched/*.py, as posix paths relative to ROOT."""
    paths = [ROOT / "app.py", *(ROOT / "vsched").glob("*.py")]
    return sorted(p.relative_to(ROOT).as_posix() for p in paths)


def _runtime_files():
    """Files the function reads at runtime (not the entry file), as posix paths."""
    paths = []
    for folder in ("static", "data"):
        paths.extend(p for p in (ROOT / folder).rglob("*") if p.is_file())
    return _shim_chain_files() + sorted(p.relative_to(ROOT).as_posix() for p in paths)


def _is_ignored_by_vercelignore(rel, patterns):
    """Approximate gitignore matching for the simple patterns used here.

    A pattern without a slash matches a path component at any depth (so `__pycache__/`
    ignores `api/__pycache__/x.pyc`). A pattern with a slash matches from the root.
    """
    parts = rel.split("/")
    for raw in patterns:
        pattern = raw.lstrip("/").rstrip("/")
        if rel == pattern or rel.startswith(pattern + "/"):
            return True
        if fnmatch.fnmatchcase(rel, pattern):
            return True
        if "/" not in pattern and any(fnmatch.fnmatchcase(part, pattern) for part in parts):
            return True
    return False


class VercelJsonTests(unittest.TestCase):
    def test_parses_and_declares_schema(self):
        config = _vercel_json()
        self.assertEqual(config["$schema"], "https://openapi.vercel.sh/vercel.json")

    def test_uses_only_documented_top_level_keys(self):
        self.assertLessEqual(set(_vercel_json()), DOCUMENTED_TOP_KEYS)

    def test_functions_entry_targets_api_index_with_documented_keys(self):
        functions = _vercel_json()["functions"]
        self.assertEqual(list(functions), ["api/index.py"])
        self.assertLessEqual(set(functions["api/index.py"]), DOCUMENTED_FUNCTION_KEYS)

    def test_functions_key_names_an_existing_file_under_api(self):
        # Vercel reports an unused function pattern as an error (first real deploy, 2026-12-08).
        for key in _vercel_json()["functions"]:
            with self.subTest(key=key):
                self.assertTrue((ROOT / key).is_file())
                self.assertEqual(Path(key).parts[0], "api")

    def test_max_duration_is_a_positive_integer_of_30_seconds(self):
        max_duration = _vercel_json()["functions"]["api/index.py"]["maxDuration"]
        self.assertIsInstance(max_duration, int)
        self.assertEqual(max_duration, 30)

    def test_include_files_are_exactly_the_runtime_paths(self):
        # app.py and vsched/ are listed explicitly so the bundle does not depend on
        # how Vercel follows the shim's import of app.
        include = _brace_items(_vercel_json()["functions"]["api/index.py"]["includeFiles"])
        self.assertCountEqual(include, RUNTIME_INCLUDE)

    def test_runtime_files_are_included_and_not_excluded_or_ignored(self):
        functions = _vercel_json()["functions"]["api/index.py"]
        include = _brace_items(functions["includeFiles"])
        exclude = _brace_items(functions["excludeFiles"])
        patterns = _vercelignore_patterns()
        for rel in _runtime_files():
            with self.subTest(file=rel):
                self.assertTrue(_matches_any(rel, include),
                                f"{rel} is not matched by includeFiles")
                self.assertFalse(_matches_any(rel, exclude),
                                 f"{rel} is matched by excludeFiles")
                self.assertFalse(_is_ignored_by_vercelignore(rel, patterns),
                                 f"{rel} is ignored by .vercelignore")

    def test_entry_shim_is_not_excluded_or_ignored(self):
        functions = _vercel_json()["functions"]["api/index.py"]
        exclude = _brace_items(functions["excludeFiles"])
        self.assertTrue((ROOT / ENTRY_FILE).is_file())
        self.assertFalse(_matches_any(ENTRY_FILE, exclude),
                         f"{ENTRY_FILE} is matched by excludeFiles")
        self.assertFalse(_is_ignored_by_vercelignore(ENTRY_FILE, _vercelignore_patterns()),
                         f"{ENTRY_FILE} is ignored by .vercelignore")

    def test_no_included_file_is_excluded(self):
        functions = _vercel_json()["functions"]["api/index.py"]
        include = _brace_items(functions["includeFiles"])
        exclude = _brace_items(functions["excludeFiles"])
        included = [rel for rel in _repo_files() if _matches_any(rel, include)]
        self.assertIn("app.py", included)
        self.assertIn("data/paper_signups.csv", included)
        self.assertEqual([rel for rel in included if _matches_any(rel, exclude)], [])

    def test_include_files_do_not_match_personal_or_delivery_files(self):
        include = _brace_items(_vercel_json()["functions"]["api/index.py"]["includeFiles"])
        included = [rel for rel in _repo_files() if _matches_any(rel, include)]
        self.assertIn("app.py", included)
        self.assertEqual([rel for rel in included if _is_personal_or_delivery(rel)], [])

    def test_exclude_files_cover_private_and_non_runtime_paths(self):
        exclude = _brace_items(_vercel_json()["functions"]["api/index.py"]["excludeFiles"])
        for group in ["tests/**", "acceptance/**", "tools/**", "issues/**",
                      "docs/**", ".kiro/**", ".tmp-verify/**", "var/**",
                      "**/__pycache__/**"]:
            with self.subTest(group=group):
                self.assertIn(group, exclude)

    def test_rewrite_sends_every_path_to_api_index(self):
        self.assertEqual(_vercel_json()["rewrites"],
                         [{"source": "/(.*)", "destination": "/api/index"}])


class GlobMatcherTests(unittest.TestCase):
    def test_double_star_matches_any_depth_including_none(self):
        self.assertTrue(_glob_match("vsched/wsgi.py", "vsched/**"))
        self.assertTrue(_glob_match("static/a/b/c.js", "static/**"))
        self.assertTrue(_glob_match("vsched/__pycache__/x.pyc", "**/__pycache__/**"))
        self.assertTrue(_glob_match("__pycache__/x.pyc", "**/__pycache__/**"))

    def test_segments_do_not_match_across_slashes_or_prefixes(self):
        self.assertFalse(_glob_match("vsched2/x.py", "vsched/**"))
        self.assertFalse(_glob_match("sub/app.py", "app.py"))
        self.assertFalse(_glob_match("static/a/b.js", "static/*.js"))
        self.assertTrue(_glob_match("static/b.js", "static/*.js"))

    def test_brace_group_items_are_split_without_braces(self):
        self.assertEqual(_brace_items("{app.py,vsched/**}"), ["app.py", "vsched/**"])


class RequirementsAndPythonVersionTests(unittest.TestCase):
    def test_requirements_txt_has_no_runtime_dependency(self):
        lines = [line.strip() for line in _read("requirements.txt").splitlines()]
        packages = [line for line in lines if line and not line.startswith("#")]
        self.assertEqual(packages, [])

    def test_python_version_is_a_version_documented_for_vercel(self):
        version = _read(".python-version").strip()
        self.assertEqual(version, "3.12")
        self.assertIn(version, DOCUMENTED_PYTHON_VERSIONS)


class VercelIgnoreTests(unittest.TestCase):
    def test_lists_every_private_and_delivery_pattern(self):
        patterns = _vercelignore_patterns()
        for pattern in PRIVATE_PATTERNS:
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, patterns)

    def test_pycache_folders_are_ignored_at_any_depth(self):
        # Python writes api/__pycache__ when the shim is imported by the tests.
        patterns = _vercelignore_patterns()
        self.assertIn("__pycache__/", patterns)
        self.assertTrue(_is_ignored_by_vercelignore("api/__pycache__/index.cpython-312.pyc", patterns))
        self.assertTrue(_is_ignored_by_vercelignore("vsched/__pycache__/wsgi.cpython-314.pyc", patterns))
        self.assertFalse(_is_ignored_by_vercelignore("api/index.py", patterns))

    def test_does_not_ignore_files_the_function_needs(self):
        patterns = _vercelignore_patterns()
        for rel in _runtime_files() + [ENTRY_FILE]:
            with self.subTest(file=rel):
                self.assertFalse(_is_ignored_by_vercelignore(rel, patterns),
                                 f"{rel} would be ignored by .vercelignore")

    def test_does_not_use_negation_or_root_wildcards(self):
        # Negated or root-wildcard lines would change the ignore semantics
        # in ways the static checks above do not model.
        for pattern in _vercelignore_patterns():
            with self.subTest(pattern=pattern):
                self.assertFalse(pattern.startswith("!"))
                self.assertNotEqual(pattern, "/*")


class RootEntrypointTests(unittest.TestCase):
    def test_app_py_exists_at_repo_root(self):
        self.assertTrue((ROOT / "app.py").is_file())

    def test_no_root_package_json_so_python_is_the_only_runtime(self):
        self.assertFalse((ROOT / "package.json").exists())


class GitignoreTests(unittest.TestCase):
    def test_keeps_every_existing_pattern_and_ignores_vercel_state(self):
        lines = [line.strip() for line in _read(".gitignore").splitlines()]
        for pattern in GITIGNORE_EXISTING + [".vercel/"]:
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, lines)


if __name__ == "__main__":
    unittest.main()
