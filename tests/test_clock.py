"""Tests for vsched.clock (Asia/Taipei stored times) and db.now_str delegation.

All instants are injected through `_utcnow`; nothing reads the wall clock. The
zone loader is patched where the test needs the fallback or a missing zone, so the
results do not depend on whether this machine has IANA zone data.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import time
import unittest
import zoneinfo
from unittest import mock

from vsched import clock, db
from vsched.config import ConfigError

UTC = dt.timezone.utc
TAIPEI = "Asia/Taipei"
STR_RE = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")


def utc(*args: int) -> dt.datetime:
    """Return an aware UTC datetime built from (year, month, day, hour, minute, second)."""
    return dt.datetime(*args, tzinfo=UTC)


def fixed_utc(value: dt.datetime):
    """Return a `_utcnow` hook that always yields `value`."""
    return lambda: value


def _real_zone_available() -> bool:
    """Return True when this machine can load the real Asia/Taipei zone data."""
    try:
        zoneinfo.ZoneInfo(TAIPEI)
    except zoneinfo.ZoneInfoNotFoundError:
        return False
    return True


def _missing_zone(*_args, **_kwargs):
    """Stand-in for zoneinfo.ZoneInfo on a machine without zone data."""
    raise zoneinfo.ZoneInfoNotFoundError("no tz database")


class ClockTestCase(unittest.TestCase):
    """Clears the zone cache around each test so one test cannot leak a zone to another."""

    def setUp(self) -> None:
        clock._reset_cache()

    def tearDown(self) -> None:
        clock._reset_cache()


class ConversionTests(ClockTestCase):
    """Conversion from UTC to Taipei local time, including day boundaries."""

    def test_utc_0030_on_2026_12_14_is_0830_taipei(self) -> None:
        result = clock.now_str(environ={}, _utcnow=fixed_utc(utc(2026, 12, 14, 0, 30, 0)))
        self.assertEqual(result, "2026-12-14 08:30:00")

    def test_utc_1600_on_2026_12_13_rolls_over_to_midnight_taipei(self) -> None:
        result = clock.now_str(environ={}, _utcnow=fixed_utc(utc(2026, 12, 13, 16, 0, 0)))
        self.assertEqual(result, "2026-12-14 00:00:00")

    def test_utc_1559_59_on_2026_12_13_is_2359_59_previous_day_taipei(self) -> None:
        result = clock.now_str(environ={}, _utcnow=fixed_utc(utc(2026, 12, 13, 15, 59, 59)))
        self.assertEqual(result, "2026-12-13 23:59:59")

    def test_now_returns_aware_datetime_at_plus_eight_hours(self) -> None:
        result = clock.now(environ={}, _utcnow=fixed_utc(utc(2026, 12, 14, 0, 30, 0)))
        self.assertIsNotNone(result.utcoffset())
        self.assertEqual(result.utcoffset(), dt.timedelta(hours=8))

    def test_now_str_has_no_zone_suffix_and_matches_format(self) -> None:
        result = clock.now_str(environ={}, _utcnow=fixed_utc(utc(2026, 1, 2, 3, 4, 5)))
        self.assertRegex(result, rf"^{STR_RE.pattern}$")
        self.assertEqual(result, "2026-01-02 11:04:05")

    def test_now_str_is_the_formatted_now(self) -> None:
        instant = fixed_utc(utc(2026, 12, 14, 0, 30, 0))
        local = clock.now(environ={}, _utcnow=instant)
        self.assertEqual(
            clock.now_str(environ={}, _utcnow=instant), local.strftime("%Y-%m-%d %H:%M:%S")
        )

    def test_naive_utc_input_is_rejected(self) -> None:
        naive = dt.datetime(2026, 12, 14, 0, 30, 0)
        with self.assertRaises(ValueError):
            clock.now(environ={}, _utcnow=lambda: naive)


class ZoneDataTests(ClockTestCase):
    """Real zone data and the fixed Asia/Taipei fallback must agree."""

    INSTANTS = (
        utc(2026, 12, 14, 0, 30, 0),
        utc(2026, 12, 13, 15, 59, 59),
        utc(2026, 12, 13, 16, 0, 0),
        utc(2026, 7, 1, 12, 0, 0),
    )

    def test_missing_zone_data_falls_back_to_fixed_utc8(self) -> None:
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_missing_zone):
            result = clock.now_str(environ={}, _utcnow=fixed_utc(utc(2026, 12, 14, 0, 30, 0)))
            zone = clock.get_zone(environ={})
        self.assertEqual(result, "2026-12-14 08:30:00")
        self.assertIs(zone, clock.TAIPEI_FALLBACK)
        self.assertEqual(zone.utcoffset(None), dt.timedelta(hours=8))

    def test_real_zoneinfo_path_gives_taipei_time(self) -> None:
        if not _real_zone_available():
            self.skipTest("no IANA tz database on this machine; real ZoneInfo path not run")
        zone = clock.get_zone(environ={})
        self.assertIsInstance(zone, zoneinfo.ZoneInfo)
        result = clock.now_str(environ={}, _utcnow=fixed_utc(utc(2026, 12, 14, 0, 30, 0)))
        self.assertEqual(result, "2026-12-14 08:30:00")

    def test_fallback_and_real_zone_agree_on_several_instants(self) -> None:
        if not _real_zone_available():
            self.skipTest("no IANA tz database on this machine; comparison not run")
        real = [clock.now_str(environ={}, _utcnow=fixed_utc(i)) for i in self.INSTANTS]
        clock._reset_cache()
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_missing_zone):
            fallback = [clock.now_str(environ={}, _utcnow=fixed_utc(i)) for i in self.INSTANTS]
        self.assertEqual(real, fallback)

    def test_other_missing_zone_raises_config_error(self) -> None:
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_missing_zone):
            with self.assertRaises(ConfigError) as ctx:
                clock.get_zone(name="Europe/Paris")
        self.assertIn("Europe/Paris", str(ctx.exception))

    def test_invalid_zone_key_raises_config_error(self) -> None:
        with self.assertRaises(ConfigError):
            clock.get_zone(name="../etc/localtime")


class ZoneSelectionTests(ClockTestCase):
    """How the zone name is chosen and cached."""

    @staticmethod
    def _utc_only(name: str, *args, **kwargs):
        """Fake ZoneInfo that knows only UTC and raises for every other name."""
        if name == "UTC":
            return UTC
        raise zoneinfo.ZoneInfoNotFoundError(name)

    def test_vsched_tz_override_is_used(self) -> None:
        with mock.patch("zoneinfo.ZoneInfo", side_effect=self._utc_only):
            result = clock.now_str(
                environ={"VSCHED_TZ": "UTC"}, _utcnow=fixed_utc(utc(2026, 12, 14, 0, 30, 0))
            )
        self.assertEqual(result, "2026-12-14 00:30:00")

    def test_unset_vsched_tz_defaults_to_taipei(self) -> None:
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_missing_zone):
            zone = clock.get_zone(environ={})
        self.assertIs(zone, clock.TAIPEI_FALLBACK)

    def test_blank_vsched_tz_defaults_to_taipei(self) -> None:
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_missing_zone):
            zone = clock.get_zone(environ={"VSCHED_TZ": "   "})
        self.assertIs(zone, clock.TAIPEI_FALLBACK)

    def test_zone_is_resolved_once_per_name(self) -> None:
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_missing_zone) as loader:
            first = clock.get_zone(name=TAIPEI)
            second = clock.get_zone(name=TAIPEI)
        self.assertIs(first, second)
        self.assertEqual(loader.call_count, 1)

    def test_failed_lookup_is_not_cached(self) -> None:
        with mock.patch("zoneinfo.ZoneInfo", side_effect=_missing_zone) as loader:
            for _ in range(2):
                with self.assertRaises(ConfigError):
                    clock.get_zone(name="Europe/Paris")
        self.assertEqual(loader.call_count, 2)


class DbDelegationTests(ClockTestCase):
    """`db.now_str` keeps its signature and delegates to the clock."""

    def test_db_now_str_delegates_to_clock(self) -> None:
        with mock.patch.object(clock, "now_str", return_value="2026-12-14 08:30:00") as delegate:
            result = db.now_str()
        delegate.assert_called_once_with()
        self.assertEqual(result, "2026-12-14 08:30:00")

    def test_db_now_str_equals_clock_now_str_for_a_fixed_instant(self) -> None:
        # Pin both the instant and the zone so the test is independent of VSCHED_TZ in
        # the real environment.
        with mock.patch.object(clock, "_default_utcnow", return_value=utc(2026, 12, 14, 0, 30, 0)), \
                mock.patch.object(clock, "get_zone", return_value=clock.TAIPEI_FALLBACK):
            self.assertEqual(db.now_str(), clock.now_str())
            self.assertEqual(db.now_str(), "2026-12-14 08:30:00")

    def test_db_now_str_format_is_date_then_time_without_suffix(self) -> None:
        self.assertRegex(db.now_str(), rf"^{STR_RE.pattern}$")


class ProcessZoneTests(ClockTestCase):
    """The result must not depend on the zone of the running process."""

    def test_result_is_independent_of_process_timezone(self) -> None:
        if not hasattr(time, "tzset"):
            self.skipTest("time.tzset is not available on this platform (Windows)")
        original = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "America/Los_Angeles"
            time.tzset()
            result = clock.now_str(environ={}, _utcnow=fixed_utc(utc(2026, 12, 14, 0, 30, 0)))
        finally:
            if original is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = original
            time.tzset()
        self.assertEqual(result, "2026-12-14 08:30:00")


if __name__ == "__main__":
    unittest.main()
