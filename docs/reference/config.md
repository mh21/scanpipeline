# Config

`~/.config/scanpipeline/config.toml` by default (XDG config home;
`XDG_CONFIG_HOME` is respected). TOML; every key is optional. The CLI's
global flags (`--data-root`, `--surface-root`, `--cache-dir`, `--config`)
override the file per invocation.

The POP3 credentials live in this file and nowhere else: never in the
repository, never in logs, sidecars, or the ledger (see the [security
reference](security.md)).

## Keys

| Key                               | Default                               | Meaning                                                              |
| --------------------------------- | ------------------------------------- | -------------------------------------------------------------------- |
| `data_root`                       | `~/.local/share/scanpipeline`         | The vault root (raws, ledger, processing records).                   |
| `surface_root`                    | `~/Documents/Scan-Eingang`            | The visible staging surface (`document.pdf` + sidecar per document). |
| `cache_dir`                       | `~/.cache/scanpipeline`               | Regenerable cache (page working data).                               |
| `languages`                       | `["deu", "eng", "fra", "kor", "nld"]` | Tesseract language codes for per-language OCR.                       |
| `[pop3] host`                     | unset                                 | Scan mailbox host (POP3 over SSL).                                   |
| `[pop3] port`                     | `995`                                 | POP3 port.                                                           |
| `[pop3] user`                     | unset                                 | Mailbox user.                                                        |
| `[pop3] password`                 | unset                                 | Mailbox app password — config file only.                             |
| `[pop3] sender_filter`            | unset                                 | Accept mail only from this sender.                                   |
| `[thresholds] blank_ink_coverage` | `0.005`                               | Ink-coverage fraction below which a page counts as blank.            |

Example:

    data_root = "~/.local/share/scanpipeline"
    surface_root = "~/Documents/Scan-Eingang"
    languages = ["deu", "eng", "fra", "kor", "nld"]

    [pop3]
    host = "pop.example.com"
    port = 995
    user = "scanner@example.com"
    password = "app-password-goes-here"
    sender_filter = "scanner@example.com"

    [thresholds]
    blank_ink_coverage = 0.005

## Semantics

- **XDG resolution**: each default comes from the matching env var
  (`XDG_DATA_HOME`, `XDG_CACHE_HOME`, `XDG_CONFIG_HOME`) when it is set
  to an absolute path, else the home-relative fallback.
- **Paths must be absolute** — a relative path in the config file or a
  global flag is a user error (it would silently mean the current working
  directory). `~` expands to the home directory.
- **Languages** map to installed tesseract traineddata; the
  language-detection scheme itself is under investigation (see the
  [decision record](../design/decisions.md)).
- **Thresholds** are calibration values; `blank_ink_coverage` covers the
  blank-page detection (ink coverage plus zero words) and is tuned with
  the processor.
