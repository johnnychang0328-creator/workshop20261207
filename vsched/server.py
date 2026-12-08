"""Local HTTP server for the volunteer scheduling app (standard library only).

The request pipeline, routes and error bodies live in `vsched.wsgi` and `vsched.routes`.
This module serves that WSGI callable with `wsgiref.simple_server` on threads, runs the
`--reset` backup, and writes one access line per request.
"""

from __future__ import annotations

import os
import socketserver
import sys
import webbrowser
from pathlib import Path
from typing import Callable, Iterable, Optional, Union
from wsgiref.simple_server import ServerHandler, WSGIRequestHandler, WSGIServer

from vsched import clock as vclock
from vsched import db
from vsched.routes import DEFAULT_DATA_DIR, MAX_BODY_BYTES  # noqa: F401 (MAX_BODY_BYTES: re-exported)
from vsched.wsgi import create_app

_SQLITE_HEADER = b"SQLite format 3\x00"
_SIBLING_SUFFIXES = ("", "-wal", "-shm")
_CONTROL_CHARS = {chr(code) for code in range(0x20)} | {"\x7f"}


class ResetRefused(Exception):
    """Raised by ``--reset`` before the database is changed. The message is shown to the user."""


def _loggable_path(raw_target: str) -> str:
    """Return the path part of a request target, without query string or control characters.

    The path is logged as the client sent it (percent-encoded), never decoded.
    """
    path = raw_target.split("?", 1)[0]
    return "".join(ch for ch in path if ch not in _CONTROL_CHARS)


class _LocalServerHandler(ServerHandler):
    """wsgiref's ServerHandler with the `Server` response header set to `vsched`.

    `ServerHandler.server_software` is the class attribute that writes the `Server` header on
    responses from the app. Its stdlib value includes the Python version, so it is replaced.
    """

    server_software = "vsched"


class _LocalHandler(WSGIRequestHandler):
    """Request handler for the local server. Writes one access line per request.

    The line has the form ``METHOD path status``. Query strings, headers and bodies are
    never written. `log_message` is silenced, so messages that quote a raw request line
    (for example parse errors) never reach stderr.

    The `Server` header is `vsched`, as the pre-WSGI handler sent it. `wsgiref` gets it from
    two places, and both are overridden: `server_software` on `_LocalServerHandler` for app
    responses, and `version_string()` for errors that `http.server` sends itself. `handle`
    is the stdlib `WSGIRequestHandler.handle` with `_LocalServerHandler` in place of
    `ServerHandler`, because the stdlib code names its handler class directly.
    """

    server_version = "vsched"
    sys_version = ""

    def version_string(self) -> str:
        """Return the `Server` header value for responses that `http.server` writes itself."""
        return self.server_version

    def handle(self) -> None:
        """Handle one request. Same steps as the stdlib handler, with the `Server` override."""
        self.raw_requestline = self.rfile.readline(65537)
        if len(self.raw_requestline) > 65536:
            self.requestline = ""
            self.request_version = ""
            self.command = ""
            self.send_error(414)
            return
        if not self.parse_request():
            return
        handler = _LocalServerHandler(
            self.rfile, self.wfile, self.get_stderr(), self.get_environ(), multithread=False,
        )
        handler.request_handler = self
        handler.run(self.server.get_app())

    def log_request(self, code="-", size="-") -> None:
        """Write ``METHOD path status`` for the request. Called by wsgiref after each reply.

        `self.path` is missing when parsing fails before the request line is split (for
        example an unsupported HTTP version), so it defaults to an empty target. Without
        this the access log would raise and the client would get no reply.
        """
        target = getattr(self, "path", "") or ""
        line = f"{self.command or '-'} {_loggable_path(target)} {code}\n"
        try:
            sys.stderr.write(line)
            sys.stderr.flush()
        except (AttributeError, OSError, ValueError):
            pass  # no stderr (pythonw) or a closed stream: the access line is optional

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        """Silence all other log messages (see the class docstring)."""


class _LocalServer(socketserver.ThreadingMixIn, WSGIServer):
    """Threaded WSGI server bound to one address. Serves the callable given to `set_app`."""

    daemon_threads = True
    # On Windows, SO_REUSEADDR lets a second process bind a port that is already in use.
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        """Bind the socket without the reverse DNS lookup that `HTTPServer` performs.

        `socket.getfqdn` can wait a long time without DNS. The server name is set to the
        host string instead; nothing in the app reads it.
        """
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = port
        self.setup_environ()

    def handle_error(self, request, client_address) -> None:
        """Ignore a client that disconnects early. Report any other error as before."""
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def _check_reset_target(db_file: Path) -> None:
    """Refuse to reset a target that exists but is not a regular SQLite database file.

    A missing path passes. An existing path that is not a regular file (a directory,
    a device, and so on) is refused. A zero-byte regular file passes. Any other
    regular file must start with the SQLite header. Only the main file is checked.

    Raises:
        ResetRefused: the target is not a regular file, or it has content and is not SQLite.
    """
    if not db_file.exists():
        return
    if not db_file.is_file():
        raise ResetRefused(
            f"--reset 已停止：{db_file} 不是一般檔案（可能是資料夾或裝置），為避免誤刪，未做任何變更。"
            "請確認 --db 路徑是否正確。"
        )
    if db_file.stat().st_size == 0:
        return
    with db_file.open("rb") as fh:
        header = fh.read(len(_SQLITE_HEADER))
    if header != _SQLITE_HEADER:
        raise ResetRefused(
            f"--reset 已停止：{db_file} 不是 SQLite 資料庫檔案，為避免誤刪，未做任何變更。"
            "請確認 --db 路徑是否正確。"
        )


def _backup_database(db_file: Path) -> None:
    """Rename the database and its -wal/-shm siblings to ``<name>.bak-<timestamp>``.

    Each sibling keeps its suffix on the new base name, so the WAL of
    ``x.db.bak-T`` is ``x.db.bak-T-wal``. SQLite finds it there and recovers any
    committed data that was not checkpointed. Nothing is deleted. If a rename fails,
    the renames already made are reversed before ``ResetRefused`` is raised. The
    timestamp is the configured local time (``vsched.clock.now``).

    Raises:
        ResetRefused: a rename failed, for example because another program has the file open.
    """
    sources = [
        (suffix, Path(str(db_file) + suffix))
        for suffix in _SIBLING_SUFFIXES
        if Path(str(db_file) + suffix).exists()
    ]
    if not sources:
        print("--reset：找不到既有資料庫，將建立新的資料庫。", flush=True)
        return

    stamp = vclock.now().strftime("%Y%m%d-%H%M%S")
    attempt = 0
    while True:
        tag = stamp if attempt == 0 else f"{stamp}-{attempt}"
        base = f"{db_file.name}.bak-{tag}"
        moves = [(src, db_file.with_name(base + suffix)) for suffix, src in sources]
        if not any(dst.exists() for _, dst in moves):
            break
        attempt += 1

    done: list[tuple[Path, Path]] = []
    try:
        for src, dst in moves:
            os.replace(src, dst)
            done.append((src, dst))
    except OSError as exc:
        unrestored = []
        for src, dst in reversed(done):
            try:
                os.replace(dst, src)
            except OSError:
                unrestored.append(dst.name)
        message = f"無法備份資料庫（可能正被其他程式使用）：{exc.strerror or exc}"
        if unrestored:
            message += f"；以下檔案無法還原，請手動處理：{', '.join(unrestored)}"
        raise ResetRefused(message) from exc
    names = ", ".join(dst.name for _, dst in moves)
    print(f"--reset：已將舊資料庫改名備份為 {names}，未刪除任何檔案。", flush=True)


def make_server(
    host: str,
    port: int,
    db_path: Union[str, Path],
    data_dir: Optional[Union[str, Path]] = None,
    reset: bool = False,
    clock: Optional[Callable[[], str]] = None,
    allowed_hosts: Iterable[str] = (),
    demo_mode: bool = False,
) -> _LocalServer:
    """Bind the port, then create the schema and seed, and return a bound (not yet serving) server.

    The port is bound first, so a busy port raises ``OSError`` before any file is touched.
    With ``reset=True``, the existing database is checked, renamed to a ``.bak-`` backup,
    and a fresh one is created and seeded. The app is built after the backup. If anything
    fails after the bind, the socket is closed and the exception is re-raised.

    `port=0` picks a free port; read it from `server.server_address[1]`.

    `clock` is a zero-argument callable returning "YYYY-MM-DD HH:MM:SS", used for the
    volunteer start-time rule and for timestamps. None means the real local clock
    (db.now_str). Tests pass a fixed clock; production never does.

    `allowed_hosts` adds exact host names to the Host allow-list, and `demo_mode` is reported
    by ``GET /api/identities``. Both are passed to ``vsched.wsgi.create_app``.

    Returns:
        A ``wsgiref`` threading server with ``db_path``, ``data_dir`` and ``clock``
        attributes, serving the WSGI app.

    Raises:
        OSError: the address or port cannot be bound, for example because it is in use.
        ResetRefused: ``reset=True`` and the file is not SQLite, or the backup failed.
    """
    data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    server = _LocalServer((host, port), _LocalHandler)
    try:
        if reset:
            db_file = Path(db_path)
            _check_reset_target(db_file)
            _backup_database(db_file)
        app = create_app(
            db_path, data_dir, clock, tuple(allowed_hosts), demo_mode, init=True
        )
    except BaseException:
        server.server_close()
        raise

    server.set_app(app)
    server.db_path = db_path
    server.data_dir = data_dir
    server.clock = clock if clock is not None else db.now_str
    return server


def reconfigure_stdio() -> None:
    """Switch stdout and stderr to UTF-8 with replacement on encoding errors.

    Each stream is handled on its own. A stream that is ``None`` (under
    ``pythonw.exe``) or has no callable ``reconfigure`` (for example an
    ``io.StringIO``) is skipped without an error. Takes no parameters and
    returns nothing.
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def run(
    host: str,
    port: int,
    db_path,
    open_browser: bool = False,
    reset: bool = False,
    allowed_hosts: Iterable[str] = (),
    demo_mode: bool = False,
) -> None:
    """Serve until Ctrl+C. Opens the browser only when `open_browser` is true.

    With ``reset=True`` the existing database is renamed to a ``.bak-`` backup first
    (see ``make_server``). ``allowed_hosts`` and ``demo_mode`` are passed through to the
    app; the command-line entry point reads them from the environment. Raises
    ``ResetRefused`` or ``OSError`` before serving starts.
    """
    reconfigure_stdio()

    server = make_server(
        host, port, db_path, reset=reset, allowed_hosts=allowed_hosts, demo_mode=demo_mode
    )
    url = f"http://{host}:{server.server_address[1]}/"
    print(f"志工排班系統已啟動：{url}", flush=True)
    print("按 Ctrl+C 結束", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器已停止", flush=True)
    finally:
        server.server_close()
