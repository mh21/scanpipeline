# Commands

`scanpipeline` — one page for all subcommands. The scaffold parses all
four; each reports "not implemented" and exits with code 2 until its stage
lands.

## Global flags

These go before the subcommand and override the config file per
invocation:

| Flag             | Overrides      | Default (XDG)                        |
| ---------------- | -------------- | ------------------------------------ |
| `--data-root`    | `data_root`    | `~/.local/share/scanpipeline`        |
| `--surface-root` | `surface_root` | `~/Documents/Scan-Eingang`           |
| `--cache-dir`    | `cache_dir`    | `~/.cache/scanpipeline`              |
| `--config`       | config path    | `~/.config/scanpipeline/config.toml` |

See the [config reference](config.md) for the keys behind the flags.

## fetch

Fetch new scans from the POP3 mailbox (sender-filtered) and the drop
directory into the vault raw store; one email attachment is one document.
Planned; exits with code 2.

## process

Process fetched scans into searchable PDFs and per-page sidecars in the
Scan-Eingang. Planned; exits with code 2.

## status

Report the state of fetched and processed documents. Planned; exits with
code 2.

## reprocess

Re-run processing for a document with overrides (rotate, set language,
reorder, drop or restore pages, switch engine) — the fix path for
skill-flagged pages. Planned; exits with code 2.

## Exit codes

| Code | Meaning                                                               |
| ---- | --------------------------------------------------------------------- |
| 0    | Success.                                                              |
| 1    | An I/O failure (`OSError`).                                           |
| 2    | User error (bad arguments, bad config) and unimplemented subcommands. |
