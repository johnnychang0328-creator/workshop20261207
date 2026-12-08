"""Unit tests for the Host check in ``vsched.routes._host_is_local``.

The check is pure: no sockets, no database, no clock. The default call (no allow-list)
must keep the loopback-only behaviour. ``allowed_hosts`` adds exact host names only.
"""

from __future__ import annotations

import unittest

from vsched.routes import _host_is_local


class LoopbackDefaultTests(unittest.TestCase):
    def test_localhost_and_ip_literals_are_accepted_without_an_allow_list(self) -> None:
        for host in ("localhost", "localhost:8000", "LOCALHOST.", "127.0.0.1:8000", "[::1]:8000"):
            with self.subTest(host=host):
                self.assertTrue(_host_is_local([host]))

    def test_other_names_are_rejected_without_an_allow_list(self) -> None:
        self.assertFalse(_host_is_local(["shop.example"]))
        self.assertFalse(_host_is_local(["shop.example"], allowed_hosts=()))

    def test_empty_entries_in_an_allow_list_match_nothing(self) -> None:
        # An empty or dot-only entry must not match the empty host of a bare ":8000".
        self.assertFalse(_host_is_local([""], allowed_hosts=("", ".")))
        self.assertFalse(_host_is_local([":8000"], allowed_hosts=("", ".")))

    def test_duplicate_host_is_rejected_even_when_listed(self) -> None:
        self.assertFalse(_host_is_local(["shop.example", "shop.example"], allowed_hosts=("shop.example",)))
        self.assertFalse(_host_is_local(["localhost", "localhost"]))

    def test_missing_host_is_rejected_even_with_an_allow_list(self) -> None:
        self.assertFalse(_host_is_local([], allowed_hosts=("shop.example",)))


class AllowListTests(unittest.TestCase):
    def test_listed_name_is_accepted(self) -> None:
        # Arrange
        allowed = ("shop.example",)
        # Act / Assert
        self.assertTrue(_host_is_local(["shop.example"], allowed_hosts=allowed))

    def test_match_is_case_insensitive_on_both_sides(self) -> None:
        self.assertTrue(_host_is_local(["SHOP.Example"], allowed_hosts=("shop.example",)))
        self.assertTrue(_host_is_local(["shop.example"], allowed_hosts=("Shop.Example",)))

    def test_port_is_ignored_for_a_listed_name(self) -> None:
        self.assertTrue(_host_is_local(["shop.example:8443"], allowed_hosts=("shop.example",)))

    def test_entry_with_a_port_never_matches(self) -> None:
        # Entries are bare names (config.normalise_host strips ports before they get here).
        self.assertFalse(_host_is_local(["shop.example:8443"], allowed_hosts=("shop.example:8443",)))

    def test_trailing_dot_is_ignored_on_the_request_and_on_the_entry(self) -> None:
        self.assertTrue(_host_is_local(["shop.example."], allowed_hosts=("shop.example",)))
        self.assertTrue(_host_is_local(["shop.example"], allowed_hosts=("shop.example.",)))

    def test_unlisted_name_is_rejected(self) -> None:
        allowed = ("shop.example",)
        for host in ("other.example", "xshop.example", "shop.example.evil", "shop-example"):
            with self.subTest(host=host):
                self.assertFalse(_host_is_local([host], allowed_hosts=allowed))

    def test_127_0_0_1_dot_evil_example_is_rejected(self) -> None:
        # The name starts with an IP literal but is a DNS name under evil.example.
        self.assertFalse(_host_is_local(["127.0.0.1.evil.example"]))
        self.assertFalse(
            _host_is_local(["127.0.0.1.evil.example"], allowed_hosts=("127.0.0.1", "evil.example"))
        )

    def test_no_wildcard_or_suffix_semantics(self) -> None:
        self.assertFalse(_host_is_local(["shop.example.com"], allowed_hosts=("*.example.com",)))
        self.assertFalse(_host_is_local(["a.example.com"], allowed_hosts=("example.com",)))
        self.assertFalse(_host_is_local(["shop.example"], allowed_hosts=("*",)))

    def test_localhost_and_ip_literals_stay_accepted_with_an_allow_list(self) -> None:
        allowed = ("shop.example",)
        for host in ("localhost:8000", "127.0.0.1", "[::1]:8000"):
            with self.subTest(host=host):
                self.assertTrue(_host_is_local([host], allowed_hosts=allowed))

    def test_any_iterable_of_names_is_accepted(self) -> None:
        self.assertTrue(_host_is_local(["shop.example"], allowed_hosts=["shop.example"]))
        self.assertTrue(_host_is_local(["shop.example"], allowed_hosts={"shop.example"}))

    def test_allowed_hosts_is_keyword_only(self) -> None:
        with self.assertRaises(TypeError):
            _host_is_local(["shop.example"], ("shop.example",))  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
