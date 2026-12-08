"""Local clock for stored timestamps: Asia/Taipei by default (standard library only).

Stored values are naive local strings (``YYYY-MM-DD HH:MM:SS``). Code that needs
"now" calls this module instead of ``datetime.now()``, which reads the server zone
(UTC on Vercel).

Zone resolution: ``zoneinfo.ZoneInfo(name)``. When the zone data is missing and the
name is ``Asia/Taipei``, a fixed UTC+08:00 zone is used instead. Taiwan has had no
daylight saving time since 1979, so both give the same local time. Any other missing
zone raises ``ConfigError``. Results are cached per zone name.
"""

from __future__ import annotations

import datetime
import os
import threading
import zoneinfo
from typing import Callable, Mapping, Optional

from vsched.config import DEFAULT_TZ, REASON_TIMEZONE, ConfigError

STR_FORMAT = "%Y-%m-%d %H:%M:%S"
TAIPEI_FALLBACK = datetime.timezone(datetime.timedelta(hours=8), DEFAULT_TZ)

_CACHE: dict[str, datetime.tzinfo] = {}
_CACHE_LOCK = threading.Lock()


def _default_utcnow() -> datetime.datetime:
    """Return the current time as an aware UTC datetime."""
    return datetime.datetime.now(datetime.timezone.utc)


def _resolve_name(name: Optional[str], environ: Optional[Mapping[str, str]]) -> str:
    """Return the zone name to use: the argument, else ``VSCHED_TZ``, else the default."""
    if name is None:
        env: Mapping[str, str] = os.environ if environ is None else environ
        name = env.get("VSCHED_TZ", "")
    return name.strip() or DEFAULT_TZ


def _load_zone(name: str) -> datetime.tzinfo:
    """Load a zone by name, applying the Asia/Taipei fallback when the data is missing.

    Raises:
        ConfigError: If the name is not a valid zone, or the data is missing for a
            zone other than Asia/Taipei.
    """
    try:
        return zoneinfo.ZoneInfo(name)
    except zoneinfo.ZoneInfoNotFoundError:
        if name == DEFAULT_TZ:
            return TAIPEI_FALLBACK
        raise ConfigError(
            f"找不到時區 {name!r} 的資料，請確認 VSCHED_TZ 是有效的 IANA 時區名稱。",
            reason=REASON_TIMEZONE,
        ) from None
    except ValueError:
        raise ConfigError(
            f"時區名稱 {name!r} 格式無效，請確認 VSCHED_TZ 是有效的 IANA 時區名稱。",
            reason=REASON_TIMEZONE,
        ) from None


def get_zone(name: Optional[str] = None, environ: Optional[Mapping[str, str]] = None) -> datetime.tzinfo:
    """Return the tzinfo for the configured zone.

    Args:
        name: Zone name. None means read ``VSCHED_TZ`` from ``environ``.
        environ: Mapping to read when ``name`` is None. None means ``os.environ``.

    Returns:
        A ``zoneinfo.ZoneInfo``, or the fixed Asia/Taipei fallback. The result is
        cached per resolved name. Failed lookups are not cached.

    Raises:
        ConfigError: If the zone is unknown or its data is missing (other than Asia/Taipei).
    """
    resolved = _resolve_name(name, environ)
    with _CACHE_LOCK:
        zone = _CACHE.get(resolved)
        if zone is None:
            zone = _load_zone(resolved)
            _CACHE[resolved] = zone
    return zone


def now(
    environ: Optional[Mapping[str, str]] = None,
    _utcnow: Optional[Callable[[], datetime.datetime]] = None,
) -> datetime.datetime:
    """Return the current time as an aware datetime in the configured zone.

    Args:
        environ: Mapping used to read ``VSCHED_TZ``. None means ``os.environ``.
        _utcnow: Test hook. A callable returning an aware UTC datetime. None means
            the real clock.

    Returns:
        An aware datetime converted to the configured zone.

    Raises:
        ValueError: If ``_utcnow`` returns a naive datetime.
        ConfigError: If the configured zone cannot be loaded.
    """
    utc_now = _default_utcnow() if _utcnow is None else _utcnow()
    if utc_now.utcoffset() is None:
        raise ValueError("_utcnow must return an aware datetime")
    return utc_now.astimezone(get_zone(environ=environ))


def now_str(
    environ: Optional[Mapping[str, str]] = None,
    _utcnow: Optional[Callable[[], datetime.datetime]] = None,
) -> str:
    """Return the current local time as ``YYYY-MM-DD HH:MM:SS`` with no zone suffix.

    Args:
        environ: Mapping used to read ``VSCHED_TZ``. None means ``os.environ``.
        _utcnow: Test hook, see ``now``.

    Returns:
        The local time string, for example ``"2026-12-14 08:30:00"``.
    """
    return now(environ=environ, _utcnow=_utcnow).strftime(STR_FORMAT)


def _reset_cache() -> None:
    """Clear the zone cache. Intended for tests that patch the zone loader."""
    with _CACHE_LOCK:
        _CACHE.clear()
