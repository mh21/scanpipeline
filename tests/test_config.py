"""Tests for config XDG defaults and TOML loading."""

import os
import pathlib
import tempfile
import unittest
from unittest import mock

from scanpipeline import cli
from scanpipeline import config

APP = "scanpipeline"


class DefaultsTest(unittest.TestCase):
    """XDG default locations."""

    def test_home_relative_defaults(self) -> None:
        """Home-relative XDG defaults apply when the env vars are unset."""
        with tempfile.TemporaryDirectory() as home:
            base = pathlib.Path(home)
            env = {
                "HOME": home,
                "XDG_CONFIG_HOME": "",
                "XDG_DATA_HOME": "",
                "XDG_CACHE_HOME": "",
            }
            with mock.patch.dict(os.environ, env):
                cases = {
                    "data_root": (config.default_data_root, base / ".local/share" / APP),
                    "cache_dir": (config.default_cache_dir, base / ".cache" / APP),
                    "config_path": (
                        config.default_config_path,
                        base / ".config" / APP / "config.toml",
                    ),
                    "surface_root": (
                        config.default_surface_root,
                        base / "Documents" / "Scan-Eingang",
                    ),
                }
                for name, (function, expected) in cases.items():
                    with self.subTest(default=name):
                        self.assertEqual(function(), expected)

    def test_xdg_env_overrides(self) -> None:
        """Absolute XDG_*_HOME values override the home-relative defaults."""
        with tempfile.TemporaryDirectory() as home:
            base = pathlib.Path(home)
            cases = [
                ("XDG_DATA_HOME", config.default_data_root, []),
                ("XDG_CACHE_HOME", config.default_cache_dir, []),
                ("XDG_CONFIG_HOME", config.default_config_path, ["config.toml"]),
            ]
            for env_var, function, tail in cases:
                with self.subTest(env_var=env_var):
                    custom = base / env_var.lower()
                    with mock.patch.dict(os.environ, {"HOME": home, env_var: str(custom)}):
                        self.assertEqual(function(), custom.joinpath(APP, *tail))


class LoadTest(unittest.TestCase):
    """TOML loading."""

    def test_missing_file_gives_defaults(self) -> None:
        """A missing config file yields pure defaults."""
        with tempfile.TemporaryDirectory() as home:
            env = {
                "HOME": home,
                "XDG_CONFIG_HOME": "",
                "XDG_DATA_HOME": "",
                "XDG_CACHE_HOME": "",
            }
            with mock.patch.dict(os.environ, env):
                loaded = config.load()
        base = pathlib.Path(home)
        self.assertEqual(loaded.data_root, base / ".local/share" / APP)
        self.assertEqual(loaded.surface_root, base / "Documents" / "Scan-Eingang")
        self.assertEqual(loaded.cache_dir, base / ".cache" / APP)
        self.assertEqual(loaded.languages, ["deu", "eng", "fra", "kor", "nld"])
        self.assertIsNone(loaded.pop3.host)
        self.assertEqual(loaded.pop3.port, 995)
        self.assertIsNone(loaded.pop3.user)
        self.assertIsNone(loaded.pop3.password)
        self.assertIsNone(loaded.pop3.sender_filter)
        self.assertEqual(loaded.thresholds.blank_ink_coverage, 0.005)

    def test_toml_values(self) -> None:
        """TOML values load with ~ expansion."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text(
                'data_root = "/vault"\n'
                'surface_root = "~/Documents/Elsewhere"\n'
                'cache_dir = "/cache"\n'
                'languages = ["deu", "eng"]\n'
                "[pop3]\n"
                'host = "pop.example.com"\n'
                "port = 995\n"
                'user = "scanner@example.com"\n'
                'password = "app-password"\n'
                'sender_filter = "scanner@example.com"\n'
                "[thresholds]\n"
                "blank_ink_coverage = 0.01\n",
            )
            loaded = config.load(path)
        self.assertEqual(loaded.data_root, pathlib.Path("/vault"))
        self.assertEqual(loaded.surface_root, pathlib.Path.home() / "Documents" / "Elsewhere")
        self.assertEqual(loaded.cache_dir, pathlib.Path("/cache"))
        self.assertEqual(loaded.languages, ["deu", "eng"])
        self.assertEqual(loaded.pop3.host, "pop.example.com")
        self.assertEqual(loaded.pop3.port, 995)
        self.assertEqual(loaded.pop3.user, "scanner@example.com")
        self.assertEqual(loaded.pop3.password, "app-password")
        self.assertEqual(loaded.pop3.sender_filter, "scanner@example.com")
        self.assertEqual(loaded.thresholds.blank_ink_coverage, 0.01)

    def test_relative_data_root_raises(self) -> None:
        """A relative data_root is a user error — it would silently mean CWD."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text('data_root = "vault"\n')
            with self.assertRaisesRegex(ValueError, "absolute"):
                config.load(path)

    def test_non_string_surface_root_raises(self) -> None:
        """A non-string surface_root is a user error."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text("surface_root = 5\n")
            with self.assertRaisesRegex(ValueError, "surface_root"):
                config.load(path)

    def test_non_list_languages_raises(self) -> None:
        """A non-list languages value is a user error."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text('languages = "deu"\n')
            with self.assertRaisesRegex(ValueError, "languages"):
                config.load(path)

    def test_non_string_pop3_host_raises(self) -> None:
        """A non-string pop3.host is a user error."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text("[pop3]\nhost = 5\n")
            with self.assertRaisesRegex(ValueError, "pop3.host"):
                config.load(path)

    def test_non_table_pop3_raises(self) -> None:
        """A non-table pop3 value is a user error."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text('pop3 = "pop.example.com"\n')
            with self.assertRaisesRegex(ValueError, "pop3"):
                config.load(path)

    def test_non_integer_pop3_port_raises(self) -> None:
        """A non-integer pop3.port is a user error."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text('[pop3]\nport = "995"\n')
            with self.assertRaisesRegex(ValueError, "pop3.port"):
                config.load(path)

    def test_out_of_range_threshold_raises(self) -> None:
        """A blank_ink_coverage outside [0, 1] is a user error."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text("[thresholds]\nblank_ink_coverage = 1.5\n")
            with self.assertRaisesRegex(ValueError, "blank_ink_coverage"):
                config.load(path)

    def test_relative_cli_data_root_exits_2(self) -> None:
        """A relative --data-root is refused with a clean error."""
        with tempfile.TemporaryDirectory() as tmp:
            config_path = pathlib.Path(tmp) / "config.toml"
            config_path.write_text("")
            code = cli.main(["--config", str(config_path), "--data-root", "vault", "fetch"])
        self.assertEqual(code, 2)
