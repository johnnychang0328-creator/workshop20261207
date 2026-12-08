"""Tests for vsched.config: environment parsing, host normalisation, demo mode, guards.

Every test passes an explicit mapping. Nothing here mutates `os.environ` or touches
the file system (one test asserts that by making the file-system calls fail).
"""

from __future__ import annotations

import dataclasses
import os
import unittest
from pathlib import Path
from unittest import mock

from vsched import clock, config
from vsched.config import Config, ConfigError

FAKE_ROOT = Path("fake-root")
LOCAL_DB = str(FAKE_ROOT / "var" / "volunteer.db")


def cfg(env: dict[str, str]) -> Config:
    """Build a Config from an explicit mapping using the fake root."""
    return config.config_from_environ(env, root=FAKE_ROOT)


class DefaultsTests(unittest.TestCase):
    """Defaults for local development and for Vercel."""

    def test_local_defaults(self) -> None:
        result = cfg({})
        self.assertEqual(result.db_path, LOCAL_DB)
        self.assertEqual(result.tz_name, "Asia/Taipei")
        self.assertEqual(result.allowed_hosts, ())
        self.assertFalse(result.demo_mode)
        self.assertFalse(result.on_vercel)
        self.assertIsNone(result.database_url)

    def test_default_root_is_repository_root(self) -> None:
        result = config.config_from_environ({})
        self.assertEqual(Path(result.db_path), config.ROOT / "var" / "volunteer.db")

    def test_vercel_defaults_to_tmp_database(self) -> None:
        result = cfg({"VERCEL": "1"})
        self.assertEqual(result.db_path, "/tmp/volunteer.db")
        self.assertTrue(result.on_vercel)

    def test_vsched_db_overrides_local_default(self) -> None:
        result = cfg({"VSCHED_DB": "data/custom.db"})
        self.assertEqual(result.db_path, "data/custom.db")

    def test_vsched_db_overrides_vercel_default(self) -> None:
        result = cfg({"VERCEL": "1", "VSCHED_DB": "/data/x.db"})
        self.assertEqual(result.db_path, "/data/x.db")

    def test_blank_vsched_db_is_treated_as_unset(self) -> None:
        self.assertEqual(cfg({"VSCHED_DB": "  "}).db_path, LOCAL_DB)

    def test_vsched_tz_override(self) -> None:
        self.assertEqual(cfg({"VSCHED_TZ": "UTC"}).tz_name, "UTC")

    def test_blank_vsched_tz_uses_default(self) -> None:
        self.assertEqual(cfg({"VSCHED_TZ": ""}).tz_name, "Asia/Taipei")

    def test_empty_vercel_variable_is_not_on_vercel(self) -> None:
        result = cfg({"VERCEL": "   "})
        self.assertFalse(result.on_vercel)
        self.assertEqual(result.db_path, LOCAL_DB)

    def test_blank_database_url_is_none(self) -> None:
        self.assertIsNone(cfg({"DATABASE_URL": " "}).database_url)


class HostNormalisationTests(unittest.TestCase):
    """Allowed-host parsing rules."""

    def test_comma_list_is_trimmed_and_lowercased(self) -> None:
        result = cfg({"VSCHED_ALLOWED_HOSTS": " A.example , B.Example "})
        self.assertEqual(result.allowed_hosts, ("a.example", "b.example"))

    def test_pasted_url_is_reduced_to_host(self) -> None:
        result = config.normalise_host("https://My-Site.vercel.app/")
        self.assertEqual(result, "my-site.vercel.app")

    def test_url_path_query_and_fragment_are_removed(self) -> None:
        self.assertEqual(config.normalise_host("https://x.example/a/b?c=1#d"), "x.example")

    def test_port_is_removed(self) -> None:
        self.assertEqual(config.normalise_host("my-site.vercel.app:443"), "my-site.vercel.app")

    def test_trailing_dot_is_removed(self) -> None:
        self.assertEqual(config.normalise_host("my-site.vercel.app."), "my-site.vercel.app")

    def test_bracketed_ipv6_literal_keeps_brackets(self) -> None:
        self.assertEqual(config.normalise_host("[::1]:8000"), "[::1]")

    def test_duplicates_are_removed_and_order_kept(self) -> None:
        result = cfg({"VSCHED_ALLOWED_HOSTS": "b.example,a.example,B.EXAMPLE:443,a.example"})
        self.assertEqual(result.allowed_hosts, ("b.example", "a.example"))

    def test_empty_pieces_are_dropped(self) -> None:
        result = cfg({"VSCHED_ALLOWED_HOSTS": ",, a.example ,,"})
        self.assertEqual(result.allowed_hosts, ("a.example",))

    def test_wildcard_is_rejected_and_named(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            cfg({"VSCHED_ALLOWED_HOSTS": "*.vercel.app"})
        self.assertIn("*.vercel.app", str(ctx.exception))

    def test_whitespace_inside_entry_is_rejected(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            cfg({"VSCHED_ALLOWED_HOSTS": "my site.example"})
        self.assertIn("my site.example", str(ctx.exception))

    def test_slash_without_scheme_is_rejected(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            cfg({"VSCHED_ALLOWED_HOSTS": "a.example/path"})
        self.assertIn("a.example/path", str(ctx.exception))

    def test_scheme_only_entry_is_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            config.normalise_host("https://")

    def test_disallowed_characters_are_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            config.normalise_host("exa$mple.com")

    def test_bare_ipv6_without_brackets_is_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            config.normalise_host("::1")

    def test_non_numeric_port_is_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            config.normalise_host("a.example:http")

    def test_dot_only_entry_is_rejected(self) -> None:
        with self.assertRaises(ConfigError):
            config.normalise_host("..")

    def test_vercel_host_variables_added_on_vercel(self) -> None:
        result = cfg({
            "VERCEL": "1",
            "VERCEL_URL": "proj-abc.vercel.app",
            "VERCEL_BRANCH_URL": "proj-git-main.vercel.app",
            "VERCEL_PROJECT_PRODUCTION_URL": "proj.vercel.app",
            "VSCHED_ALLOWED_HOSTS": "extra.example",
        })
        self.assertEqual(
            result.allowed_hosts,
            ("extra.example", "proj-abc.vercel.app", "proj-git-main.vercel.app", "proj.vercel.app"),
        )

    def test_vercel_host_variables_ignored_off_vercel(self) -> None:
        result = cfg({"VERCEL_URL": "proj.vercel.app"})
        self.assertEqual(result.allowed_hosts, ())

    def test_vercel_host_already_listed_is_not_duplicated(self) -> None:
        result = cfg({
            "VERCEL": "1",
            "VERCEL_URL": "proj.vercel.app",
            "VSCHED_ALLOWED_HOSTS": "https://PROJ.vercel.app/",
        })
        self.assertEqual(result.allowed_hosts, ("proj.vercel.app",))

    def test_invalid_vercel_host_variable_is_named(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            cfg({"VERCEL": "1", "VERCEL_URL": "bad host"})
        self.assertIn("VERCEL_URL", str(ctx.exception))


class DemoModeTests(unittest.TestCase):
    """Demo-mode matrix: explicit flag wins, otherwise Vercel without DATABASE_URL."""

    def test_explicit_true_values(self) -> None:
        for value in ("1", "true", "yes", "on", "TRUE", " On "):
            with self.subTest(value=value):
                self.assertTrue(cfg({"VSCHED_DEMO_MODE": value}).demo_mode)

    def test_explicit_false_values_win_over_vercel(self) -> None:
        for value in ("0", "false", "no", "off", "FALSE"):
            with self.subTest(value=value):
                self.assertFalse(cfg({"VERCEL": "1", "VSCHED_DEMO_MODE": value}).demo_mode)

    def test_invalid_flag_raises_and_names_variable(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            cfg({"VSCHED_DEMO_MODE": "maybe"})
        self.assertIn("VSCHED_DEMO_MODE", str(ctx.exception))

    def test_on_vercel_without_database_url_is_demo(self) -> None:
        self.assertTrue(cfg({"VERCEL": "1"}).demo_mode)

    def test_local_run_is_not_demo(self) -> None:
        self.assertFalse(cfg({}).demo_mode)

    def test_blank_flag_falls_back_to_default(self) -> None:
        self.assertTrue(cfg({"VERCEL": "1", "VSCHED_DEMO_MODE": ""}).demo_mode)

    def test_on_vercel_with_database_url_is_not_demo(self) -> None:
        result = cfg({"VERCEL": "1", "DATABASE_URL": "postgres://u:p@h/db"})
        self.assertFalse(result.demo_mode)
        self.assertEqual(result.database_url, "postgres://u:p@h/db")


class EnsureSupportedTests(unittest.TestCase):
    """The DATABASE_URL guard."""

    def test_database_url_raises_with_exact_message(self) -> None:
        result = cfg({"DATABASE_URL": "postgres://u:p@h/db"})
        with self.assertRaises(ConfigError) as ctx:
            config.ensure_supported(result)
        self.assertEqual(
            str(ctx.exception), "尚未支援 DATABASE_URL（資料庫遷移待確認），請移除此環境變數。"
        )

    def test_database_url_value_is_not_in_message(self) -> None:
        secret = "s3cr3t-value"
        result = cfg({"DATABASE_URL": f"postgres://user:{secret}@host/db"})
        with self.assertRaises(ConfigError) as ctx:
            config.ensure_supported(result)
        self.assertNotIn(secret, str(ctx.exception))

    def test_no_database_url_passes(self) -> None:
        self.assertIsNone(config.ensure_supported(cfg({})))


class ReasonCodeTests(unittest.TestCase):
    """Each ConfigError raise site carries the stable reason code that app.py sends to clients."""

    def test_default_reason_is_invalid_config(self) -> None:
        self.assertEqual(ConfigError("x").reason, "invalid_config")

    def test_demo_mode_value_gives_invalid_demo_mode(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            config.config_from_environ({"VSCHED_DEMO_MODE": "sekrit"}, root=FAKE_ROOT)
        self.assertEqual(ctx.exception.reason, "invalid_demo_mode")
        self.assertIn("VSCHED_DEMO_MODE", str(ctx.exception))

    def test_bad_allowed_host_gives_invalid_allowed_hosts_for_both_sources(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            config.config_from_environ({"VSCHED_ALLOWED_HOSTS": "https://secret.example/*"}, root=FAKE_ROOT)
        self.assertEqual(ctx.exception.reason, "invalid_allowed_hosts")
        with self.assertRaises(ConfigError) as ctx:
            config.config_from_environ({"VERCEL": "1", "VERCEL_URL": "bad host"}, root=FAKE_ROOT)
        self.assertEqual(ctx.exception.reason, "invalid_allowed_hosts")

    def test_wildcard_inside_a_pasted_url_path_is_rejected(self) -> None:
        # Before this check the path was stripped first, so `https://site.example/*` passed as
        # `site.example` and the wildcard was dropped without a message.
        with self.assertRaises(ConfigError):
            config.normalise_host("https://site.example/*")
        with self.assertRaises(ConfigError):
            config.normalise_host("site.example/*")

    def test_database_url_gives_database_url_unsupported(self) -> None:
        cfg = config.config_from_environ({"DATABASE_URL": "postgres://u:p@h/db"}, root=FAKE_ROOT)
        with self.assertRaises(ConfigError) as ctx:
            config.ensure_supported(cfg)
        self.assertEqual(ctx.exception.reason, "database_url_unsupported")
        self.assertNotIn("postgres", str(ctx.exception))

    def test_unknown_zone_gives_invalid_timezone(self) -> None:
        for name in ("Secret/Zone", "../escape"):
            with self.subTest(zone=name):
                with self.assertRaises(ConfigError) as ctx:
                    clock.get_zone(name)
                self.assertEqual(ctx.exception.reason, "invalid_timezone")


class PurityTests(unittest.TestCase):
    """The configuration reads its input and nothing else."""

    def test_environ_mapping_is_not_mutated(self) -> None:
        env = {"VERCEL": "1", "VSCHED_ALLOWED_HOSTS": "a.example", "VSCHED_DEMO_MODE": "on"}
        before = dict(env)
        cfg(env)
        self.assertEqual(env, before)

    def test_process_environment_is_not_mutated(self) -> None:
        before = dict(os.environ)
        cfg({"VERCEL": "1", "VSCHED_TZ": "UTC"})
        self.assertEqual(dict(os.environ), before)

    def test_same_input_gives_same_result(self) -> None:
        env = {"VERCEL": "1", "VSCHED_ALLOWED_HOSTS": "a.example,b.example"}
        self.assertEqual(cfg(env), cfg(dict(env)))

    def test_no_file_system_access(self) -> None:
        forbidden = AssertionError("file system access in config_from_environ")
        with mock.patch("pathlib.Path.mkdir", side_effect=forbidden), \
                mock.patch("os.makedirs", side_effect=forbidden), \
                mock.patch("builtins.open", side_effect=forbidden):
            cfg({})
            cfg({"VERCEL": "1"})

    def test_none_environ_reads_os_environ(self) -> None:
        with mock.patch.object(config.os, "environ", {"VSCHED_TZ": "UTC"}):
            self.assertEqual(config.config_from_environ(root=FAKE_ROOT).tz_name, "UTC")

    def test_config_is_frozen(self) -> None:
        result = cfg({})
        with self.assertRaises(dataclasses.FrozenInstanceError):
            result.demo_mode = True  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
