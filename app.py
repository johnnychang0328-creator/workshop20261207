"""Start the volunteer scheduling web server, or serve it as a WSGI application.

Local use:  python app.py [--host HOST] [--port PORT] [--db PATH] [--open] [--reset]
Hosting:    the top-level ``app`` (also ``application``) is a WSGI callable for Vercel and
            other WSGI hosts. Importing this module does no I/O. The first request builds
            the real application from the environment and caches it.

``--reset`` binds the port first. Only after the bind succeeds does it rename the
existing database, and its -wal/-shm files, to ``<name>.bak-<timestamp>`` backups, then
creates a fresh database with sample data. Nothing is deleted. Never use ``--reset``
while another running instance uses the same database file.
"""

from __future__ import annotations

import argparse
import errno
import os
import sqlite3
import sys
import threading
import traceback
from pathlib import Path
from typing import Any, Callable, Optional

from vsched import clock, config, wsgi
from vsched.config import ConfigError
from vsched.routes import INTERNAL_MESSAGE

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = "var/volunteer.db"
WINDOWS_ADDRESS_IN_USE = 10048
# Shown to visitors when the configuration is refused. The reason code in detail says which
# class of error it is; the variable values stay in the server log.
CONFIG_MESSAGE = "伺服器設定錯誤，請檢查環境變數設定"

_ENVIRONMENT_HELP = """環境變數（皆為選用）：
  VSCHED_DB             資料庫路徑（預設 var/volunteer.db；Vercel 上預設 /tmp/volunteer.db）
  VSCHED_TZ             時區（預設 Asia/Taipei）
  VSCHED_ALLOWED_HOSTS  額外允許的 Host 網域，逗號分隔，不含通配字元 *
  VSCHED_DEMO_MODE      展示模式：1/0、true/false、yes/no、on/off
  DATABASE_URL          保留給未來的資料庫；設定後程式拒絕啟動
"""


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser for ``app.py``.

    The ``--db`` default is read from the ``VSCHED_DB`` environment variable
    when it is set, otherwise ``var/volunteer.db``. The environment is read
    at call time, not at import time.

    Returns:
        An ``argparse.ArgumentParser`` with the options ``--host``, ``--port``,
        ``--db``, ``--open`` and ``--reset``, and an epilog that lists the
        environment variables.
    """
    parser = argparse.ArgumentParser(
        description="志工排班系統：啟動網頁伺服器。",
        epilog=_ENVIRONMENT_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--host", default="127.0.0.1", help="監聽位址（預設 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8000, help="監聽埠號（預設 8000）")
    parser.add_argument(
        "--db",
        default=os.environ.get("VSCHED_DB", DEFAULT_DB),
        help="SQLite 資料庫路徑，相對路徑以專案根目錄為準（預設讀取環境變數 VSCHED_DB，否則 var/volunteer.db）",
    )
    parser.add_argument("--open", action="store_true", help="啟動後以預設瀏覽器開啟首頁")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="綁定埠號成功後，將既有資料庫改名為 .bak- 備份（不刪除）再重新建立並載入示範資料；"
        "請勿在另一個執行中的伺服器使用同一資料庫時使用",
    )
    return parser


def _reconfigure_stdio() -> None:
    """Force UTF-8 output on stdout and stderr so Chinese messages print correctly.

    Delegates to ``vsched.server.reconfigure_stdio``, which skips any stream
    that is ``None`` or lacks ``reconfigure`` (``pythonw.exe``, ``io.StringIO``).
    Takes no parameters and returns nothing.
    """
    from vsched import server

    server.reconfigure_stdio()


def _is_address_in_use(exc: OSError) -> bool:
    """Return True if ``exc`` means the listening address or port is already taken.

    Checks ``errno.EADDRINUSE`` (Linux/macOS) and ``WINDOWS_ADDRESS_IN_USE``
    (10048, Windows), either as ``errno`` or as ``winerror``.

    Args:
        exc: The ``OSError`` raised while starting the server.

    Returns:
        True for an address-in-use error on either platform, otherwise False.
    """
    return exc.errno in (errno.EADDRINUSE, WINDOWS_ADDRESS_IN_USE) or (
        getattr(exc, "winerror", None) == WINDOWS_ADDRESS_IN_USE
    )


def _load_config() -> config.Config:
    """Read the application configuration from ``os.environ``. Tests replace this function."""
    return config.config_from_environ(os.environ, root=ROOT)


def _validate(cfg: config.Config) -> None:
    """Refuse configurations this version cannot run: ``DATABASE_URL`` and unknown time zones.

    Raises:
        ConfigError: ``DATABASE_URL`` is set, or ``VSCHED_TZ`` names no usable zone.
    """
    config.ensure_supported(cfg)
    clock.get_zone(cfg.tz_name)


def _resolve_db_path(text: str) -> Path:
    """Return the database path. A relative path is taken from the repository root."""
    path = Path(text)
    return path if path.anchor else ROOT / path


def _build_app() -> wsgi.VSchedApp:
    """Build the real WSGI application from the environment (schema and seed included).

    Raises:
        ConfigError: the configuration is refused (see ``_validate``).
        sqlite3.Error, OSError: the database cannot be created or seeded.
    """
    cfg = _load_config()
    _validate(cfg)
    return wsgi.create_app(
        _resolve_db_path(cfg.db_path),
        None,
        None,
        cfg.allowed_hosts,
        cfg.demo_mode,
        init=True,
    )


def _error_stream(environ: dict) -> Any:
    """Return the stream for server-side error output: ``wsgi.errors``, else stderr."""
    return environ.get("wsgi.errors") or sys.stderr


class _LazyApp:
    """WSGI callable that builds the real application on the first request.

    The build runs under a lock and is cached on success. A failed build is not cached, so
    the next request tries again.

    A ``ConfigError`` gives a 500 response with code ``CONFIG``. Its body holds only the fixed
    ``CONFIG_MESSAGE`` and ``detail.reason``, a stable code from ``vsched.config``. The full
    exception text, which may echo operator-supplied values, goes to ``wsgi.errors`` only.
    Any other exception gives the generic ``INTERNAL`` response, and its traceback goes to
    ``wsgi.errors``.
    """

    def __init__(self, builder: Optional[Callable[[], wsgi.VSchedApp]] = None) -> None:
        self._builder = builder
        self._inner: Optional[wsgi.VSchedApp] = None
        self._lock = threading.Lock()

    def __call__(self, environ: dict, start_response: Callable[..., Any]) -> list[bytes]:
        """Serve one request. Implements the WSGI application interface (PEP 3333)."""
        method = environ.get("REQUEST_METHOD", "GET")
        inner = self._inner
        if inner is None:
            try:
                inner = self._ensure_built()
            except ConfigError as exc:
                print(f"CONFIG [{exc.reason}]: {exc}", file=_error_stream(environ))
                return wsgi.error_response(
                    start_response,
                    method,
                    500,
                    "CONFIG",
                    CONFIG_MESSAGE,
                    {"reason": exc.reason},
                )
            except Exception:
                traceback.print_exc(file=_error_stream(environ))
                return wsgi.error_response(
                    start_response, method, 500, "INTERNAL", INTERNAL_MESSAGE
                )
        return inner(environ, start_response)

    def _ensure_built(self) -> wsgi.VSchedApp:
        """Return the cached application, building it once under the lock."""
        with self._lock:
            if self._inner is None:
                builder = self._builder if self._builder is not None else _build_app
                self._inner = builder()
            return self._inner


app = _LazyApp()
application = app


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, check the environment, optionally reset the database, and run the server.

    Steps: parse options, validate ``--port`` (0-65535), read the environment (``DATABASE_URL``
    guard, time zone check), resolve ``--db`` against ``ROOT`` if relative, then call
    ``vsched.server.run`` with the Host allow-list and demo mode from the environment.
    ``--reset`` is passed through. The server module is imported here so that importing
    ``app`` stays cheap.

    Args:
        argv: Arguments without the program name. ``None`` reads ``sys.argv[1:]``.

    Returns:
        Process exit code:
        - 0: the server ran and returned normally.
        - 1: startup failed. This covers a configuration error (``ConfigError``: an invalid
          ``VSCHED_ALLOWED_HOSTS`` or ``VSCHED_DEMO_MODE``, an unknown ``VSCHED_TZ``, or
          ``DATABASE_URL`` set), a ``--reset`` refused because the file is not SQLite or the
          backup rename failed (``ResetRefused``), an address/port already in use, another
          ``OSError`` while starting, or a ``sqlite3.Error`` during database setup. The
          message is printed to stderr.
        - 2: bad arguments. Raised by argparse as ``SystemExit(2)``, which
          ``main`` does not catch. The same code is used for ``--port`` out
          of range, via ``parser.error``.
    """
    _reconfigure_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port 必須介於 0 與 65535 之間")

    try:
        cfg = _load_config()
        _validate(cfg)
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = ROOT / db_path

    from vsched import server

    try:
        server.run(
            args.host,
            args.port,
            db_path,
            open_browser=args.open,
            reset=args.reset,
            allowed_hosts=cfg.allowed_hosts,
            demo_mode=cfg.demo_mode,
        )
    except server.ResetRefused as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except OSError as exc:
        if _is_address_in_use(exc):
            print(
                f"埠號 {args.port} 已被其他程式使用，請關閉該程式或改用其他埠號"
                f"（例如 --port {args.port + 1}）。",
                file=sys.stderr,
            )
        else:
            print(f"無法啟動伺服器：{exc.strerror or exc}", file=sys.stderr)
        return 1
    except sqlite3.Error as exc:
        print(f"資料庫初始化失敗：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
