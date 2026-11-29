"""Tests for CLI stub behavior and config wiring."""

import pathlib
import tempfile
import unittest
from unittest import mock

from scanpipeline import cli
from scanpipeline import config

STUB_ARGV = {
    "fetch": ["fetch"],
    "process": ["process"],
    "status": ["status"],
    "reprocess": ["reprocess"],
}


class StubTest(unittest.TestCase):
    """Stub-subcommand behavior."""

    def test_every_subcommand_is_a_stub_exit_2(self) -> None:
        """Unimplemented subcommands exit with code 2."""
        for command, argv in STUB_ARGV.items():
            with self.subTest(command=command):
                self.assertEqual(cli.main(argv), 2)

    def test_missing_subcommand_is_a_usage_error(self) -> None:
        """No subcommand is an argparse usage error (exit 2)."""
        with self.assertRaises(SystemExit) as caught:
            cli.main([])
        self.assertEqual(caught.exception.code, 2)


class WiringTest(unittest.TestCase):
    """Config wiring through main()."""

    def test_global_flags_reach_the_handler_config(self) -> None:
        """Global flags override the loaded config passed to handlers."""
        seen = {}

        def handler(_args: object, cfg: config.Config) -> int:
            seen["cfg"] = cfg
            return 0

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(cli, "not_implemented", handler),
        ):
            code = cli.main(
                [
                    "--data-root",
                    str(pathlib.Path(tmp) / "vault"),
                    "--surface-root",
                    str(pathlib.Path(tmp) / "eingang"),
                    "--cache-dir",
                    str(pathlib.Path(tmp) / "cache"),
                    "fetch",
                ],
            )
        self.assertEqual(code, 0)
        self.assertEqual(seen["cfg"].data_root, pathlib.Path(tmp) / "vault")
        self.assertEqual(seen["cfg"].surface_root, pathlib.Path(tmp) / "eingang")
        self.assertEqual(seen["cfg"].cache_dir, pathlib.Path(tmp) / "cache")

    def test_bad_pop3_config_is_a_user_error_exit_2(self) -> None:
        """A config with a non-string pop3 host exits with code 2."""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.toml"
            path.write_text("[pop3]\nhost = 5\n")
            self.assertEqual(cli.main(["--config", str(path), "fetch"]), 2)
