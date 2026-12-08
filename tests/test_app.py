"""Tests for the ``app.py`` entry point: argument handling, reset, and error exit codes.

``vsched.server.run`` is always patched, so no server starts and no port is bound.
"""

from __future__ import annotations

import errno
import io
import os
import re
import socket
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

import app
from tests import helpers
from vsched import db, signups
from vsched import server as vsched_server


class _WinError(OSError):
    """OSError carrying a Windows ``winerror`` code, as the Windows socket errors do."""

    winerror = 10048


ENVIRONMENT_NAMES = (
    "VSCHED_DB", "VSCHED_TZ", "VSCHED_ALLOWED_HOSTS", "VSCHED_DEMO_MODE", "DATABASE_URL",
    "VERCEL", "VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL",
)


class _FakeOSError:
    """Stand-in exposing only the attributes ``_is_address_in_use`` reads."""

    def __init__(self, errno_value: int | None, winerror: int | None) -> None:
        self.errno = errno_value
        self.winerror = winerror


class _AppTestCase(unittest.TestCase):
    def setUp(self) -> None:
        env_patch = mock.patch.dict(os.environ)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        for name in ENVIRONMENT_NAMES:
            os.environ.pop(name, None)

        stdio_patch = mock.patch.object(app, "_reconfigure_stdio")
        stdio_patch.start()
        self.addCleanup(stdio_patch.stop)

        run_patch = mock.patch("vsched.server.run")
        self.run = run_patch.start()
        self.addCleanup(run_patch.stop)

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmp_path = Path(self.tmp.name)

    def invoke(self, argv: list[str]) -> tuple[int, str, str]:
        """Run ``app.main`` with output captured. Returns (exit_code, stdout, stderr).

        ``SystemExit`` from argparse is converted to its exit code.
        """
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = app.main(argv)
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()


class MainArgumentTests(_AppTestCase):
    def test_defaults_use_localhost_8000_and_default_db(self) -> None:
        code = app.main([])

        self.assertEqual(code, 0)
        self.run.assert_called_once_with(
            "127.0.0.1", 8000, app.ROOT / "var/volunteer.db", open_browser=False, reset=False,
            allowed_hosts=(), demo_mode=False,
        )

    def test_env_var_vsched_db_changes_default_db(self) -> None:
        os.environ["VSCHED_DB"] = str(self.tmp_path / "env.db")

        app.main([])

        self.run.assert_called_once_with(
            "127.0.0.1", 8000, self.tmp_path / "env.db", open_browser=False, reset=False,
            allowed_hosts=(), demo_mode=False,
        )

    def test_host_port_and_open_are_passed_through(self) -> None:
        code = app.main(["--host", "0.0.0.0", "--port", "9001", "--open"])

        self.assertEqual(code, 0)
        self.run.assert_called_once_with(
            "0.0.0.0", 9001, app.ROOT / "var/volunteer.db", open_browser=True, reset=False,
            allowed_hosts=(), demo_mode=False,
        )

    def test_absolute_db_path_is_kept_as_given(self) -> None:
        db = self.tmp_path / "abs.db"

        app.main(["--db", str(db)])

        self.run.assert_called_once_with(
            "127.0.0.1", 8000, db, open_browser=False, reset=False, allowed_hosts=(), demo_mode=False,
        )

    def test_relative_db_path_resolves_under_root(self) -> None:
        app.main(["--db", "rel/x.db"])

        self.run.assert_called_once_with(
            "127.0.0.1", 8000, app.ROOT / "rel/x.db", open_browser=False, reset=False,
            allowed_hosts=(), demo_mode=False,
        )

    def test_port_above_range_is_bad_arguments(self) -> None:
        code, _, err = self.invoke(["--port", "70000"])

        self.assertEqual(code, 2)
        self.assertIn("65535", err)
        self.run.assert_not_called()

    def test_negative_port_is_bad_arguments(self) -> None:
        code, _, _ = self.invoke(["--port", "-1"])

        self.assertEqual(code, 2)
        self.run.assert_not_called()


class ResetTests(_AppTestCase):
    """``--reset`` is passed through to ``server.run``. ``app.main`` no longer deletes files.

    This replaces the old contract, which deleted the database before the bind (F4.2, W3).
    The backup, refusal and bind-first behaviour is tested against the real ``make_server``
    in ``ResetServerTests``.
    """

    def test_reset_flag_is_passed_to_run_and_app_deletes_nothing(self) -> None:
        db = self.tmp_path / "v.db"
        siblings = [db, Path(str(db) + "-wal"), Path(str(db) + "-shm")]
        for path in siblings:
            path.write_bytes(b"x")

        code, _, _ = self.invoke(["--db", str(db), "--reset"])

        self.assertEqual(code, 0)
        self.run.assert_called_once_with(
            "127.0.0.1", 8000, db, open_browser=False, reset=True, allowed_hosts=(), demo_mode=False,
        )
        for path in siblings:
            self.assertEqual(path.read_bytes(), b"x", f"{path.name} must not be touched by main")

    def test_refused_reset_returns_1_and_prints_the_message(self) -> None:
        self.run.side_effect = vsched_server.ResetRefused("拒絕重設測試訊息")

        code, _, err = self.invoke(["--reset"])

        self.assertEqual(code, 1)
        self.assertIn("拒絕重設測試訊息", err)
        self.run.assert_called_once()


BAK_MAIN_RE = re.compile(r"volunteer\.db\.bak-\d{8}-\d{6}(?:-\d+)?")


def _count_rows(path: Path, table: str) -> int:
    conn = sqlite3.connect(str(path))
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


class ResetServerTests(unittest.TestCase):
    """``--reset`` through the real ``make_server``, on temp-dir databases.

    Each test binds only 127.0.0.1 sockets in this process. Every server and socket is
    closed in a cleanup.
    """

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "volunteer.db"

    def make(self, db=None, port=0, reset=False):
        """Call ``make_server`` with the real seed data. Returns (server, captured stdout)."""
        out = io.StringIO()
        with redirect_stdout(out):
            server = vsched_server.make_server(
                "127.0.0.1", port, db or self.db, data_dir=helpers.DATA_DIR, reset=reset
            )
        self.addCleanup(server.server_close)
        return server, out.getvalue()

    def free_port(self) -> int:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind(("127.0.0.1", 0))
            return probe.getsockname()[1]
        finally:
            probe.close()

    def main_backups(self) -> list[str]:
        return sorted(p.name for p in self.dir.iterdir() if BAK_MAIN_RE.fullmatch(p.name))

    def test_reset_backs_up_seeded_db_and_leaves_fresh_db_without_signups(self) -> None:
        first, _ = self.make()
        first.server_close()
        conn = db.connect(self.db)
        try:
            volunteer_id = conn.execute("SELECT id FROM volunteers ORDER BY id LIMIT 1").fetchone()[0]
            shift_id = conn.execute("SELECT id FROM shifts ORDER BY id LIMIT 1").fetchone()[0]
            signups.sign_up(conn, volunteer_id, shift_id, source="captain")
        finally:
            conn.close()
        self.assertEqual(_count_rows(self.db, "signups"), 1)

        _, out = self.make(reset=True)

        backups = self.main_backups()
        self.assertEqual(len(backups), 1)
        backup = self.dir / backups[0]
        self.assertEqual(_count_rows(backup, "volunteers"), 30)
        self.assertEqual(_count_rows(backup, "signups"), 1)
        self.assertEqual(_count_rows(self.db, "volunteers"), 30)
        self.assertEqual(_count_rows(self.db, "signups"), 0)
        self.assertIn(backups[0], out)

    def test_busy_port_raises_before_any_file_is_touched(self) -> None:
        self.make()
        before = self.db.read_bytes()
        listing = sorted(os.listdir(self.dir))
        busy = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(busy.close)
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]

        with self.assertRaises(OSError):
            self.make(port=port, reset=True)

        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(sorted(os.listdir(self.dir)), listing)
        self.assertEqual(self.main_backups(), [])

    def test_non_sqlite_file_is_refused_untouched_and_port_is_released(self) -> None:
        target = self.dir / "x.db"
        target.write_bytes(b"hello")
        port = self.free_port()

        with self.assertRaises(vsched_server.ResetRefused) as ctx:
            self.make(db=target, port=port, reset=True)

        self.assertIn("SQLite", str(ctx.exception))
        self.assertEqual(target.read_bytes(), b"hello")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["x.db"])
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(probe.close)
        probe.bind(("127.0.0.1", port))  # raises if the refused start left the port bound

    def test_reset_without_existing_db_creates_one_and_backs_up_nothing(self) -> None:
        self.assertFalse(self.db.exists())

        _, out = self.make(reset=True)

        self.assertTrue(self.db.exists())
        self.assertEqual(self.main_backups(), [])
        self.assertIn("找不到既有資料庫", out)
        self.assertEqual(_count_rows(self.db, "volunteers"), 30)

    def test_wal_and_shm_are_moved_with_the_same_backup_suffix(self) -> None:
        first, _ = self.make()
        first.server_close()
        wal = Path(str(self.db) + "-wal")
        shm = Path(str(self.db) + "-shm")
        wal.write_bytes(b"wal-bytes")
        shm.write_bytes(b"shm-bytes")

        self.make(reset=True)

        backups = self.main_backups()
        self.assertEqual(len(backups), 1)
        self.assertEqual((self.dir / (backups[0] + "-wal")).read_bytes(), b"wal-bytes")
        self.assertEqual((self.dir / (backups[0] + "-shm")).read_bytes(), b"shm-bytes")
        if wal.exists():
            self.assertNotEqual(wal.read_bytes(), b"wal-bytes")
        if shm.exists():
            self.assertNotEqual(shm.read_bytes(), b"shm-bytes")

    def test_failed_sibling_rename_restores_the_files_already_moved(self) -> None:
        first, _ = self.make()
        first.server_close()
        wal = Path(str(self.db) + "-wal")
        wal.write_bytes(b"wal-bytes")
        before = self.db.read_bytes()
        real_replace = os.replace
        calls: list[str] = []

        def fail_second_move(src, dst):
            calls.append(str(src))
            if len(calls) == 2:
                raise PermissionError(errno.EACCES, "locked by another program")
            return real_replace(src, dst)

        with mock.patch("vsched.server.os.replace", new=fail_second_move):
            with self.assertRaises(vsched_server.ResetRefused) as ctx:
                self.make(reset=True)

        self.assertIn("locked by another program", str(ctx.exception))
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(wal.read_bytes(), b"wal-bytes")
        self.assertEqual(self.main_backups(), [])

    def test_directory_target_is_refused_untouched_and_port_is_released(self) -> None:
        target = self.dir / "volunteer-folder.db"
        target.mkdir()
        (target / "keep.txt").write_bytes(b"keep")
        port = self.free_port()

        with self.assertRaises(vsched_server.ResetRefused) as ctx:
            self.make(db=target, port=port, reset=True)

        self.assertIn("不是一般檔案", str(ctx.exception))
        self.assertTrue(target.is_dir())
        self.assertEqual((target / "keep.txt").read_bytes(), b"keep")
        # Nothing else in the temp dir: no .bak- sibling was created.
        self.assertEqual([p.name for p in self.dir.iterdir()], ["volunteer-folder.db"])
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(probe.close)
        probe.bind(("127.0.0.1", port))  # raises if the refused start left the port bound

    def test_two_resets_in_the_same_second_get_dash_1_suffix(self) -> None:
        first, _ = self.make()
        first.server_close()
        with mock.patch("vsched.clock.now", return_value=datetime(2026, 12, 7, 9, 30, 0)):
            self.make(reset=True)
            self.make(reset=True)

        self.assertEqual(
            self.main_backups(),
            ["volunteer.db.bak-20261207-093000", "volunteer.db.bak-20261207-093000-1"],
        )


class ServerErrorTests(_AppTestCase):
    def test_address_in_use_returns_1_and_names_the_port(self) -> None:
        self.run.side_effect = OSError(errno.EADDRINUSE, "in use")

        code, _, err = self.invoke(["--port", "9001"])

        self.assertEqual(code, 1)
        self.assertIn("9001", err)
        self.assertIn("已被其他程式使用", err)

    def test_windows_address_in_use_is_recognised(self) -> None:
        self.run.side_effect = _WinError("address in use")

        code, _, err = self.invoke(["--port", "9002"])

        self.assertEqual(code, 1)
        self.assertIn("9002", err)
        self.assertIn("已被其他程式使用", err)

    def test_permission_error_returns_1_with_generic_message(self) -> None:
        self.run.side_effect = OSError(errno.EACCES, "denied")

        code, _, err = self.invoke([])

        self.assertEqual(code, 1)
        self.assertIn("無法啟動伺服器", err)
        self.assertIn("denied", err)
        self.assertNotIn("已被其他程式使用", err)

    def test_sqlite_error_returns_1_and_mentions_database(self) -> None:
        self.run.side_effect = sqlite3.OperationalError("x")

        code, _, err = self.invoke([])

        self.assertEqual(code, 1)
        self.assertIn("資料庫", err)

    def test_clean_return_from_server_gives_0(self) -> None:
        self.run.return_value = None

        code, _, err = self.invoke([])

        self.assertEqual(code, 0)
        self.assertEqual(err, "")


class IsAddressInUseTests(unittest.TestCase):
    def test_eaddrinuse_is_true(self) -> None:
        self.assertTrue(app._is_address_in_use(OSError(errno.EADDRINUSE, "in use")))

    def test_windows_code_as_errno_is_true(self) -> None:
        self.assertTrue(app._is_address_in_use(OSError(10048, "in use")))

    def test_windows_winerror_is_true(self) -> None:
        self.assertTrue(app._is_address_in_use(_FakeOSError(None, 10048)))

    def test_other_errno_is_false(self) -> None:
        self.assertFalse(app._is_address_in_use(OSError(errno.EACCES, "denied")))

    def test_other_winerror_is_false(self) -> None:
        self.assertFalse(app._is_address_in_use(_FakeOSError(None, 10013)))

    def test_no_codes_is_false(self) -> None:
        self.assertFalse(app._is_address_in_use(_FakeOSError(None, None)))


class ReconfigureStdioTests(unittest.TestCase):
    """Call the real ``_reconfigure_stdio`` (not patched) with replaced streams."""

    def _swap_streams(self, stdout, stderr) -> None:
        """Install ``stdout``/``stderr`` as sys streams; the originals are restored on cleanup."""
        for name, value in (("stdout", stdout), ("stderr", stderr)):
            patch = mock.patch.object(sys, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def _text_wrapper(self, encoding: str = "ascii") -> io.TextIOWrapper:
        wrapper = io.TextIOWrapper(io.BytesIO(), encoding=encoding)
        self.addCleanup(wrapper.close)
        return wrapper

    def test_stringio_streams_are_skipped_without_error(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        self._swap_streams(out, err)

        app._reconfigure_stdio()

        self.assertIs(sys.stdout, out)
        self.assertIs(sys.stderr, err)

    def test_none_streams_are_skipped_without_error(self) -> None:
        # pythonw.exe runs with sys.stdout and sys.stderr set to None.
        self._swap_streams(None, None)

        app._reconfigure_stdio()

        self.assertIsNone(sys.stdout)
        self.assertIsNone(sys.stderr)

    def test_text_wrapper_streams_are_reconfigured_to_utf8_replace(self) -> None:
        out, err = self._text_wrapper(), self._text_wrapper()
        self._swap_streams(out, err)

        app._reconfigure_stdio()

        for stream in (out, err):
            self.assertEqual(stream.encoding, "utf-8")
            self.assertEqual(stream.errors, "replace")

    def test_none_stdout_still_reconfigures_stderr(self) -> None:
        err = self._text_wrapper()
        self._swap_streams(None, err)

        app._reconfigure_stdio()

        self.assertEqual(err.encoding, "utf-8")
        self.assertEqual(err.errors, "replace")

    def test_stringio_stdout_still_reconfigures_stderr(self) -> None:
        err = self._text_wrapper()
        self._swap_streams(io.StringIO(), err)

        app._reconfigure_stdio()

        self.assertEqual(err.encoding, "utf-8")
        self.assertEqual(err.errors, "replace")

    def test_run_with_none_streams_does_not_raise(self) -> None:
        # Under pythonw, server.run must start without touching a missing stdout.
        self._swap_streams(None, None)
        fake_server = mock.Mock()
        fake_server.server_address = ("127.0.0.1", 8000)
        fake_server.serve_forever.side_effect = KeyboardInterrupt
        make_server = mock.patch("vsched.server.make_server", return_value=fake_server)
        make_server.start()
        self.addCleanup(make_server.stop)

        vsched_server.run("127.0.0.1", 8000, Path("unused.db"))

        fake_server.server_close.assert_called_once()


class CliEnvironmentTests(_AppTestCase):
    """The command line reads VSCHED_ALLOWED_HOSTS, VSCHED_DEMO_MODE, VSCHED_TZ and DATABASE_URL."""

    def test_allowed_hosts_are_normalised_and_passed_to_run(self) -> None:
        os.environ["VSCHED_ALLOWED_HOSTS"] = " Shop.Example:8443, other.example ,shop.example"

        code = app.main([])

        self.assertEqual(code, 0)
        self.run.assert_called_once_with(
            "127.0.0.1", 8000, app.ROOT / "var/volunteer.db", open_browser=False, reset=False,
            allowed_hosts=("shop.example", "other.example"), demo_mode=False,
        )

    def test_demo_mode_from_environment_is_passed_to_run(self) -> None:
        os.environ["VSCHED_DEMO_MODE"] = "yes"

        app.main([])

        self.assertIs(self.run.call_args.kwargs["demo_mode"], True)

    def test_invalid_allowed_hosts_exits_1_and_does_not_start(self) -> None:
        os.environ["VSCHED_ALLOWED_HOSTS"] = "*.example.com"

        code, _, err = self.invoke([])

        self.assertEqual(code, 1)
        self.assertIn("VSCHED_ALLOWED_HOSTS", err)
        self.run.assert_not_called()

    def test_database_url_refuses_to_start_and_does_not_echo_the_url(self) -> None:
        os.environ["DATABASE_URL"] = "postgres://u:p@h/db"

        code, _, err = self.invoke([])

        self.assertEqual(code, 1)
        self.assertIn("DATABASE_URL", err)
        for secret in ("postgres", "u:p", "h/db"):
            self.assertNotIn(secret, err)
        self.run.assert_not_called()

    def test_unknown_time_zone_exits_1_and_does_not_start(self) -> None:
        os.environ["VSCHED_TZ"] = "Mars/Phobos"

        code, _, err = self.invoke([])

        self.assertEqual(code, 1)
        self.assertIn("Mars/Phobos", err)
        self.run.assert_not_called()

    def test_help_lists_the_environment_variables(self) -> None:
        code, out, _ = self.invoke(["--help"])

        self.assertEqual(code, 0)
        for name in ("VSCHED_DB", "VSCHED_TZ", "VSCHED_ALLOWED_HOSTS", "VSCHED_DEMO_MODE", "DATABASE_URL"):
            self.assertIn(name, out)


if __name__ == "__main__":
    unittest.main()
