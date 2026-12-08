"""Environment configuration for the volunteer scheduling app (standard library only).

``config_from_environ`` is pure: it reads the mapping it is given, never touches the
file system and never mutates ``os.environ``. Every variable is optional.

| Variable | Default | Meaning |
|---|---|---|
| ``VSCHED_DB`` | ``<root>/var/volunteer.db``; ``/tmp/volunteer.db`` on Vercel | SQLite file path, used as given |
| ``VSCHED_TZ`` | ``Asia/Taipei`` | IANA zone for stored times (validated by ``vsched.clock``) |
| ``VSCHED_ALLOWED_HOSTS`` | empty | Extra allowed Host names, comma separated |
| ``VSCHED_DEMO_MODE`` | on when on Vercel and no ``DATABASE_URL`` | Explicit boolean override |
| ``VERCEL`` | unset | Any non-empty value means "running on Vercel" |
| ``VERCEL_URL``, ``VERCEL_BRANCH_URL``, ``VERCEL_PROJECT_PRODUCTION_URL`` | unset | Added to the allow-list on Vercel |
| ``DATABASE_URL`` | unset | Reserved for a future database; ``ensure_supported`` refuses it |
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional, Union

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TZ = "Asia/Taipei"
LOCAL_DB_PARTS = ("var", "volunteer.db")
VERCEL_DB = "/tmp/volunteer.db"
VERCEL_HOST_VARS = ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL")
DATABASE_URL_MESSAGE = "尚未支援 DATABASE_URL（資料庫遷移待確認），請移除此環境變數。"

# Stable reason codes for ConfigError. app.py sends the code (not the text) to clients.
REASON_INVALID = "invalid_config"
REASON_DATABASE_URL = "database_url_unsupported"
REASON_TIMEZONE = "invalid_timezone"
REASON_ALLOWED_HOSTS = "invalid_allowed_hosts"
REASON_DEMO_MODE = "invalid_demo_mode"

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})
_HOST_NAME_RE = re.compile(r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)*")
_IPV6_LITERAL_RE = re.compile(r"\[[0-9a-f:.]+\]")
_URL_TAIL_RE = re.compile(r"[/?#]")


class ConfigError(Exception):
    """Invalid environment configuration.

    The message names the variable and may echo the operator's value. It is for the server
    log and the operator's own terminal only, never for an HTTP response. ``reason`` is a
    stable code (one of the ``REASON_*`` constants) that is safe to send to clients.
    """

    def __init__(self, message: str, *, reason: str = REASON_INVALID) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class Config:
    """Resolved application configuration.

    Attributes:
        db_path: SQLite file path, as given or derived (not created here).
        tz_name: IANA zone name for stored times.
        allowed_hosts: Lowercase host names accepted in the Host header, in order, no duplicates.
        demo_mode: True when the site runs as a demonstration (data not kept).
        on_vercel: True when the ``VERCEL`` variable is set.
        database_url: Raw ``DATABASE_URL`` value, or None. Never print it.
    """

    db_path: str
    tz_name: str
    allowed_hosts: tuple[str, ...]
    demo_mode: bool
    on_vercel: bool
    database_url: Optional[str]


def normalise_host(entry: str, source: str = "VSCHED_ALLOWED_HOSTS") -> str:
    """Reduce one allowed-host entry to a bare lowercase host name.

    Accepts a plain host name or a pasted URL. A scheme is removed together with the
    path, query and fragment after it. A port and one trailing dot are removed.
    Bracketed IPv6 literals keep their brackets.

    Args:
        entry: The raw entry, for example ``"https://My-Site.vercel.app/"``.
        source: Variable name used in the error message.

    Returns:
        The normalised host, for example ``"my-site.vercel.app"``.

    Raises:
        ConfigError: If the entry contains whitespace or ``*`` anywhere (including in a
            pasted URL's path), is empty, or is not a valid host name once the scheme,
            path, port and trailing dot are removed.
    """
    text = entry.strip().lower()
    if any(ch.isspace() for ch in text) or "*" in text:
        raise _invalid_entry(entry, source)
    if "://" in text:
        text = _URL_TAIL_RE.split(text.split("://", 1)[1], maxsplit=1)[0]
    host = _strip_port(text, entry, source)
    if len(host) > 1 and host.endswith("."):
        host = host[:-1]
    if not (_HOST_NAME_RE.fullmatch(host) or _IPV6_LITERAL_RE.fullmatch(host)):
        raise _invalid_entry(entry, source)
    return host


def parse_host_list(raw: Optional[str], source: str = "VSCHED_ALLOWED_HOSTS") -> tuple[str, ...]:
    """Parse a comma-separated host list into normalised, unique host names.

    Empty pieces are dropped. The first occurrence of each host keeps its position.

    Args:
        raw: The variable value, or None when unset.
        source: Variable name used in error messages.

    Returns:
        A tuple of normalised host names. Empty when ``raw`` is None or blank.

    Raises:
        ConfigError: If any non-empty piece is invalid (see ``normalise_host``).
    """
    if raw is None:
        return ()
    hosts: list[str] = []
    for piece in raw.split(","):
        if not piece.strip():
            continue
        host = normalise_host(piece, source)
        if host not in hosts:
            hosts.append(host)
    return tuple(hosts)


def config_from_environ(
    environ: Optional[Mapping[str, str]] = None,
    root: Optional[Union[str, Path]] = None,
) -> Config:
    """Build the application configuration from environment variables.

    Args:
        environ: Mapping to read. None means ``os.environ``. The mapping is only read.
        root: Repository root used for the local default database path. None means
            the repository root that contains this package.

    Returns:
        A frozen ``Config``.

    Raises:
        ConfigError: If ``VSCHED_ALLOWED_HOSTS`` or ``VSCHED_DEMO_MODE`` is invalid.
    """
    env: Mapping[str, str] = os.environ if environ is None else environ
    base = ROOT if root is None else Path(root)
    on_vercel = _value(env, "VERCEL") is not None

    db_path = _value(env, "VSCHED_DB")
    if db_path is None:
        db_path = VERCEL_DB if on_vercel else str(base.joinpath(*LOCAL_DB_PARTS))

    database_url = _value(env, "DATABASE_URL")

    hosts = list(parse_host_list(env.get("VSCHED_ALLOWED_HOSTS"), "VSCHED_ALLOWED_HOSTS"))
    if on_vercel:
        for var in VERCEL_HOST_VARS:
            value = _value(env, var)
            if value is not None:
                hosts.append(normalise_host(value, var))
    allowed_hosts = tuple(dict.fromkeys(hosts))

    explicit_demo = _parse_bool(env.get("VSCHED_DEMO_MODE"), "VSCHED_DEMO_MODE")
    if explicit_demo is not None:
        demo_mode = explicit_demo
    else:
        demo_mode = on_vercel and database_url is None

    return Config(
        db_path=db_path,
        tz_name=_value(env, "VSCHED_TZ") or DEFAULT_TZ,
        allowed_hosts=allowed_hosts,
        demo_mode=demo_mode,
        on_vercel=on_vercel,
        database_url=database_url,
    )


def ensure_supported(config: Config) -> None:
    """Refuse configurations that need features this version does not have.

    Args:
        config: The configuration to check.

    Raises:
        ConfigError: If ``DATABASE_URL`` is set. The URL itself is not included in
            the message because it may contain credentials.
    """
    if config.database_url is not None:
        raise ConfigError(DATABASE_URL_MESSAGE, reason=REASON_DATABASE_URL)


def _value(env: Mapping[str, str], name: str) -> Optional[str]:
    """Return the stripped value of ``name``, or None when unset or blank."""
    raw = env.get(name)
    if raw is None:
        return None
    return raw.strip() or None


def _parse_bool(raw: Optional[str], name: str) -> Optional[bool]:
    """Parse a boolean flag. Returns None when unset or blank, raises on unknown text."""
    value = None if raw is None else raw.strip().lower()
    if not value:
        return None
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    raise ConfigError(
        f"{name} 只接受 1/0、true/false、yes/no、on/off（不分大小寫）。", reason=REASON_DEMO_MODE
    )


def _strip_port(text: str, entry: str, source: str) -> str:
    """Remove a trailing ``:port`` from a host string, validating the port digits."""
    if text.startswith("["):
        end = text.find("]")
        if end == -1:
            raise _invalid_entry(entry, source)
        host, rest = text[: end + 1], text[end + 1 :]
        if not rest:
            return host
        if not rest.startswith(":"):
            raise _invalid_entry(entry, source)
        port = rest[1:]
    else:
        if text.count(":") > 1:
            raise _invalid_entry(entry, source)
        host, separator, port = text.partition(":")
        if not separator:
            return host
    if not (port.isascii() and port.isdigit()):
        raise _invalid_entry(entry, source)
    return host


def _invalid_entry(entry: str, source: str) -> ConfigError:
    """Build the error for an invalid allowed-host entry. Names the offending entry."""
    return ConfigError(
        f"{source} 的項目無效：{entry.strip()!r}。請填寫網域名稱（例如 my-site.vercel.app），"
        "不可含空白、萬用字元 * 或路徑。",
        reason=REASON_ALLOWED_HOSTS,
    )
