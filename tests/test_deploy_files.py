"""Static checks for the Vercel deployment files (vercel.json, requirements.txt,
.python-version, .vercelignore, .gitignore).

The checks read local files only: no network, no Vercel CLI, no clock.
They encode the rules from docs/vercel-deployment-analysis.md and
.kiro/specs/2026-12-08-vercel-wsgi/decisions.md. Whether Vercel routes and
bundles the app as expected can only be confirmed by a real deployment.
"""

import fnmatch
import json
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


def _runtime_files():
    """Files the function needs at runtime, as posix paths relative to ROOT."""
    paths = [ROOT / "app.py"]
    for folder in ("static", "data"):
        paths.extend(p for p in (ROOT / folder).rglob("*") if p.is_file())
    return sorted(p.relative_to(ROOT).as_posix() for p in paths)


def _is_ignored_by_vercelignore(rel, patterns):
    """Approximate gitignore matching for the simple patterns used here."""
    name = rel.rsplit("/", 1)[-1]
    for raw in patterns:
        pattern = raw.lstrip("/").rstrip("/")
        if rel == pattern or rel.startswith(pattern + "/"):
            return True
        if fnmatch.fnmatchcase(rel, pattern):
            return True
        if "/" not in pattern and fnmatch.fnmatchcase(name, pattern):
            return True
    return False


class VercelJsonTests(unittest.TestCase):
    def test_parses_and_declares_schema(self):
        config = _vercel_json()
        self.assertEqual(config["$schema"], "https://openapi.vercel.sh/vercel.json")

    def test_uses_only_documented_top_level_keys(self):
        self.assertLessEqual(set(_vercel_json()), DOCUMENTED_TOP_KEYS)

    def test_functions_entry_targets_app_py_with_documented_keys(self):
        functions = _vercel_json()["functions"]
        self.assertEqual(list(functions), ["app.py"])
        self.assertLessEqual(set(functions["app.py"]), DOCUMENTED_FUNCTION_KEYS)

    def test_max_duration_is_a_positive_integer_of_30_seconds(self):
        max_duration = _vercel_json()["functions"]["app.py"]["maxDuration"]
        self.assertIsInstance(max_duration, int)
        self.assertEqual(max_duration, 30)

    def test_include_files_cover_static_and_data(self):
        include = _brace_items(_vercel_json()["functions"]["app.py"]["includeFiles"])
        self.assertIn("static/**", include)
        self.assertIn("data/**", include)

    def test_static_data_and_app_are_included_and_not_excluded(self):
        functions = _vercel_json()["functions"]["app.py"]
        include = _brace_items(functions["includeFiles"])
        exclude = _brace_items(functions["excludeFiles"])
        for rel in _runtime_files():
            with self.subTest(file=rel):
                # app.py is the entrypoint and is always bundled; only the
                # data folders need an includeFiles match.
                if rel != "app.py":
                    self.assertTrue(any(fnmatch.fnmatchcase(rel, g) for g in include),
                                    f"{rel} is not matched by includeFiles")
                self.assertFalse(any(fnmatch.fnmatchcase(rel, g) for g in exclude),
                                 f"{rel} is matched by excludeFiles")

    def test_exclude_files_cover_private_and_non_runtime_paths(self):
        exclude = _brace_items(_vercel_json()["functions"]["app.py"]["excludeFiles"])
        for group in ["tests/**", "acceptance/**", "tools/**", "issues/**",
                      "docs/**", ".kiro/**", ".tmp-verify/**", "var/**",
                      "**/__pycache__/**"]:
            with self.subTest(group=group):
                self.assertIn(group, exclude)

    def test_rewrite_sends_every_path_to_app(self):
        self.assertEqual(_vercel_json()["rewrites"],
                         [{"source": "/(.*)", "destination": "/app"}])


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

    def test_does_not_ignore_files_the_function_needs(self):
        patterns = _vercelignore_patterns()
        for rel in _runtime_files() + ["vsched/wsgi.py", "vsched/server.py"]:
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
