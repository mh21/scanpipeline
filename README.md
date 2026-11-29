# scanpipeline

A headless scan processor for the family archive "Gescannter Schriftverkehr":
each scan the scanner emails becomes a finished, searchable PDF plus a
per-page sidecar JSON, staged for AI-assisted filing — with zero human
interaction between scan and staged document.

The successor of the interactive Node.js scanserver. The old app's workflow —
scan in batches, split and sort pages in a web UI, rotate and reprocess,
name each group by hand, download, drag into the archive — becomes:

1. **Fetch** — the scanner emails each scan (one document per email
   attachment) to a dedicated mailbox; the processor polls it via POP3 and
   stores the attachment byte-identical in a durable vault.
2. **Process** — each fetched scan becomes a cleaned, deskewed, searchable
   PDF plus a versioned sidecar (per-page language, rotation, deskew angle,
   extracted text) — deterministic, no LLM in the hot path.
3. **File** — an OpenCode AI skill reviews the staged documents (wrong page
   language, empty pages, duplicate rescans, implausible rotation, page
   numbering), proposes archive names per the archive's README conventions,
   and files them after user approval through a SHA256-verified move.

## Install

    make setup

(equivalent to `python3 -m venv .venv` plus
`python3 -m pip install -e ".[dev]"` into the repo-local `.venv`; activate
it for the `-host` make variants). Python 3.14+ (the single supported
version). Runtime dependency: `reportlab` (the invisible searchable-text
layer under the scan image). The `ocrmypdf` engine is an optional extra
(`python3 -m pip install -e ".[ocrmypdf]"`) pending the engine comparison
(DDR-3). The processing engines invoke an external tool stack (tesseract,
qpdf, poppler, ImageMagick, enchant, deskew) installed on the host.

The default `make check` (ruff + prettier), `make test`, and `make fmt` run
inside the specialized container images
(`registry.access.redhat.com/hi/python:3.14-builder` for Python and
`hi/nodejs:latest` for prettier) via podman, so local runs and CI are
identical; the `-host` suffixed variants (`make check-host`, `make
test-host`, `make fmt-host`) run the same commands natively when the
toolchains are already installed.

## Documentation

| Section                                 | What it holds                                                      |
| --------------------------------------- | ------------------------------------------------------------------ |
| [Quickstart](docs/quickstart.md)        | The first document, end to end.                                    |
| [Concepts](docs/concepts.md)            | The nouns: fetch, document, page, vault, Eingang, sidecar, filing. |
| [Stages](docs/stages/fetch.md)          | How the pipeline works: fetch, process, file.                      |
| [Reference](docs/reference/commands.md) | Commands, config, sidecar format, security.                        |
| [Development](docs/development.md)      | The code tour — one scan through the pipeline.                     |
| [Code map](docs/code-map.md)            | The reviewer's reading order through the package.                  |
| [Design](docs/design/decisions.md)      | The decision record.                                               |
| [FAQ](docs/faq.md)                      | Answers as the pipeline lands.                                     |

## Status

Scaffold. The CLI parses its four subcommands (`fetch`, `process`, `status`,
`reprocess`) as stubs that exit with code 2; the processor and the filing
skill are pending — the [decision record](docs/design/decisions.md) holds
the design being implemented.

## Development

    make test
    make check

Conventions are in [AGENTS.md](AGENTS.md); the code tour for new
contributors is [docs/development.md](docs/development.md). MIT-style
personal repo; no warranties.
