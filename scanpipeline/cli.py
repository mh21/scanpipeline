"""Command-line interface: global flags, subcommands, dispatch."""

import argparse
import logging
import pathlib
import sys

from scanpipeline import config

logger = logging.getLogger("scanpipeline.cli")


def setup_logging() -> None:
    """Install the application's stderr logging config."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"),
    )
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)


def not_implemented(args: argparse.Namespace, _cfg: config.Config) -> int:
    """Report a not-yet-implemented subcommand."""
    logger.error("%s: not implemented", args.command)
    return 2


def build_parser() -> argparse.ArgumentParser:
    """Build the full CLI parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="scanpipeline",
        description=(
            "Headless scan processor: mailed scans to searchable PDFs and "
            "sidecars, staged for AI-assisted filing."
        ),
    )
    parser.add_argument("--data-root", help="vault root (default: XDG data home)")
    parser.add_argument(
        "--surface-root",
        help="staging surface root (default: ~/Documents/Scan-Eingang)",
    )
    parser.add_argument("--cache-dir", help="cache directory (default: XDG cache home)")
    parser.add_argument("--config", help="config file (default: XDG config home)")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for name, help_text in (
        ("fetch", "fetch new scans from the mailbox and the drop directory"),
        ("process", "process fetched scans into searchable PDFs and sidecars"),
        ("status", "report the state of fetched and processed documents"),
        ("reprocess", "re-run processing for a document with overrides"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(handler=not_implemented)
    return parser


def _apply_overrides(cfg: config.Config, args: argparse.Namespace) -> None:
    """Apply the global CLI flags on top of the loaded config."""
    if args.data_root:
        cfg.data_root = config.absolute(pathlib.Path(args.data_root).expanduser(), "--data-root")
    if args.surface_root:
        cfg.surface_root = config.absolute(
            pathlib.Path(args.surface_root).expanduser(),
            "--surface-root",
        )
    if args.cache_dir:
        cfg.cache_dir = config.absolute(pathlib.Path(args.cache_dir).expanduser(), "--cache-dir")


def main(argv: list[str] | None = None) -> int:
    """Parse argv, wire config and logging, and dispatch to a subcommand."""
    args = build_parser().parse_args(argv)
    setup_logging()
    try:
        cfg = config.load(args.config)
        _apply_overrides(cfg, args)
        return args.handler(args, cfg)
    except ValueError as exc:
        # User-facing errors print a clean message; tracebacks add nothing here.
        logger.error("%s", exc)  # noqa: TRY400
        return 2
    except OSError as exc:
        logger.error("aborting on an I/O failure: %s", exc)  # noqa: TRY400
        return 1


if __name__ == "__main__":
    sys.exit(main())
