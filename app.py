"""Start the volunteer scheduling web server.

Usage: python app.py [--host HOST] [--port PORT] [--db PATH] [--open] [--reset]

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
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = "var/volunteer.db"
WINDOWS_ADDRESS_IN_USE = 10048


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser for ``app.py``.

    The ``--db`` default is read from the ``VSCHED_DB`` environment variable
    when it is set, otherwise ``var/volunteer.db``. The environment is read
    at call time, not at import time.

    Returns:
        An ``argparse.ArgumentParser`` with the options ``--host``, ``--port``,
        ``--db``, ``--open`` and ``--reset``.
    """
    parser = argparse.ArgumentParser(
        description="志工排班系統：啟動網頁伺服器。",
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


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, optionally reset the database, and run the web server.

    Steps: parse options, validate ``--port`` (0-65535), resolve ``--db``
    against ``ROOT`` if relative, then call ``vsched.server.run``, which passes
    ``--reset`` through. The server module is imported here so that importing
    ``app`` stays cheap.

    Args:
        argv: Arguments without the program name. ``None`` reads ``sys.argv[1:]``.

    Returns:
        Process exit code:
        - 0: the server ran and returned normally.
        - 1: startup failed. This covers a ``--reset`` refused because the file is
          not SQLite or the backup rename failed (``ResetRefused``), an address/port
          already in use, another ``OSError`` while starting, or a ``sqlite3.Error``
          during database setup.
        - 2: bad arguments. Raised by argparse as ``SystemExit(2)``, which
          ``main`` does not catch. The same code is used for ``--port`` out
          of range, via ``parser.error``.
    """
    _reconfigure_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port 必須介於 0 與 65535 之間")

    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = ROOT / db_path

    from vsched import server

    try:
        server.run(args.host, args.port, db_path, open_browser=args.open, reset=args.reset)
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
