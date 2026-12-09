"""Tests for the Vercel entry point ``api/index.py``.

Covers: the shim is a pure re-export of ``app.app``; it loads when the working directory and
``sys.path`` do not contain the repository root; loading it has no side effects; a WSGI call
through it serves the app; ``api/`` holds exactly one Python file, because Vercel makes every
``.py`` in ``api/`` a separate Function.

Nothing here touches ``var/volunteer.db``. Databases are in temp directories. The working
directory, ``sys.path``, the ``app``/``api``/``vsched*`` entries in ``sys.modules`` and
``os.environ`` are restored after each test.
"""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_wsgi import call, error_code

ROOT = Path(__file__).resolve().parent.parent
API_DIR = ROOT / "api"
SHIM = API_DIR / "index.py"
SHIM_MODULE_NAME = "vercel_api_index_under_test"

# Environment variables that change how the app is configured. Tests remove them so that a
# developer's shell settings cannot change the result.
CONFIG_VARIABLES = (
    "VERCEL", "VERCEL_URL", "DATABASE_URL", "VSCHED_TZ",
    "VSCHED_ALLOWED_HOSTS", "VSCHED_DEMO_MODE",
)


def _is_app_module(name: str) -> bool:
    return name in ("app", "api") or name.startswith("vsched") or name.startswith("api.")


def _same_directory(entry: str, target: Path) -> bool:
    try:
        return Path(entry or ".").resolve() == target
    except OSError:
        return False


@contextlib.contextmanager
def _isolated_imports():
    """Give the body a fresh import state, and restore the old state on exit.

    On entry the ``app``, ``api`` and ``vsched*`` modules are removed from ``sys.modules``, so
    the next import runs the code again. On exit the working directory and ``sys.path`` are
    restored, and ``sys.modules`` gets back the original module objects.
    """
    saved_cwd = os.getcwd()
    saved_path = list(sys.path)
    saved_modules = {name: mod for name, mod in sys.modules.items() if _is_app_module(name)}
    for name in list(sys.modules):
        if _is_app_module(name):
            del sys.modules[name]
    try:
        yield
    finally:
        os.chdir(saved_cwd)
        sys.path[:] = saved_path
        for name in list(sys.modules):
            if _is_app_module(name):
                del sys.modules[name]
        sys.modules.update(saved_modules)


def _load_shim():
    """Load ``api/index.py`` by file path, without writing bytecode into ``api/``."""
    spec = importlib.util.spec_from_file_location(SHIM_MODULE_NAME, SHIM)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, "dont_write_bytecode", True):
        spec.loader.exec_module(module)
    return module


def _strip_repository_root() -> None:
    """Remove every ``sys.path`` entry that resolves to the repository root."""
    for entry in list(sys.path):
        if _same_directory(entry, ROOT):
            sys.path.remove(entry)


class ShimContractTests(unittest.TestCase):
    def test_api_folder_holds_exactly_one_python_file_named_index(self):
        # Vercel treats every .py file in api/ as a separate Function.
        names = sorted(p.name for p in API_DIR.rglob("*.py"))
        self.assertEqual(names, ["index.py"])

    def test_api_folder_holds_no_file_besides_the_shim_and_bytecode_caches(self):
        files = sorted(
            p.relative_to(API_DIR).as_posix()
            for p in API_DIR.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        )
        self.assertEqual(files, ["index.py"])

    def test_shim_is_a_short_pure_re_export(self):
        source = SHIM.read_text(encoding="utf-8")
        tree = ast.parse(source)

        self.assertLess(len(source.splitlines()), 30)
        self.assertEqual(
            [type(node).__name__ for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))],
            [],
            "the shim must not define functions or classes",
        )
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        self.assertNotIn("handler", names, "the shim must not define a BaseHTTPRequestHandler")
        self.assertTrue(ast.get_docstring(tree), "the shim must explain why it exists")

    def test_shim_names_the_framework_free_reason_in_its_docstring(self):
        self.assertIn("framework", ast.get_docstring(ast.parse(SHIM.read_text(encoding="utf-8"))))


class ImportFromForeignDirectoryTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(_isolated_imports())
        os.chdir(tmp)
        _strip_repository_root()

    def test_exposes_app_and_application_as_one_callable(self) -> None:
        self.assertFalse(any(_same_directory(e, ROOT) for e in sys.path))

        shim = _load_shim()

        self.assertTrue(callable(shim.app))
        self.assertIs(shim.app, shim.application)

    def test_app_is_the_app_module_callable(self) -> None:
        shim = _load_shim()

        self.assertIs(shim.app, sys.modules["app"].app)

    def test_loading_puts_the_repository_root_on_sys_path(self) -> None:
        _load_shim()

        self.assertIn(str(ROOT), sys.path)

    def test_loading_twice_gives_the_same_callable(self) -> None:
        first = _load_shim()
        second = _load_shim()

        self.assertIs(first.app, second.app)


class ImportHasNoSideEffectsTests(unittest.TestCase):
    def test_loading_the_shim_does_no_file_system_or_database_write(self) -> None:
        guards = {
            "os.makedirs": "makedirs", "os.mkdir": "mkdir", "os.replace": "replace",
            "pathlib.Path.mkdir": "Path.mkdir", "sqlite3.connect": "connect",
        }
        with _isolated_imports(), contextlib.ExitStack() as stack:
            mocks = {
                target: stack.enter_context(
                    mock.patch(target, side_effect=AssertionError(label)))
                for target, label in guards.items()
            }
            _strip_repository_root()
            shim = _load_shim()

        for target in guards:
            with self.subTest(target=target):
                mocks[target].assert_not_called()
        self.assertTrue(callable(shim.app))


class ServesThroughShimTests(unittest.TestCase):
    """WSGI calls through the shim with a temp database.

    The working directory is a temp dir that is not the repository, so the request path
    does not depend on the current directory.
    """

    def setUp(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db_file = tmp / "volunteer.db"
        self.enterContext(_isolated_imports())
        os.chdir(tmp)
        _strip_repository_root()
        self.enterContext(mock.patch.dict(os.environ, {"VSCHED_DB": str(self.db_file)}))
        for name in CONFIG_VARIABLES:
            os.environ.pop(name, None)
        self.shim = _load_shim()

    def test_root_path_serves_the_html_index(self) -> None:
        status, headers, body = call(self.shim.app, "GET", "/")

        self.assertEqual(status, 200)
        self.assertTrue(dict(headers)["Content-Type"].startswith("text/html"))
        self.assertIn(b"<!DOCTYPE html>", body)

    def test_api_identities_serves_the_seeded_roster_from_the_temp_database(self) -> None:
        status, _, body = call(self.shim.app, "GET", "/api/identities")

        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(len(data["volunteers"]), 30)
        self.assertIs(data["demo_mode"], False)
        self.assertTrue(self.db_file.exists(), "VSCHED_DB must be the database that was created")

    def test_api_index_is_not_a_route_of_the_app(self) -> None:
        # The rewrite in vercel.json sends /anything to /api/index. This test pins that the app
        # does not serve /api/index itself: PATH_INFO must keep the original path after the
        # rewrite. Whether Vercel does that is UNVERIFIED (see decisions.md).
        status, _, body = call(self.shim.app, "GET", "/api/index")

        self.assertEqual(status, 404)
        self.assertEqual(error_code(body), "NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
