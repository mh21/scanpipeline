# Development guidelines

`scanpipeline` — a headless scan processor plus AI filing skill backend for
the family archive "Gescannter Schriftverkehr": the scanner's emailed scan
PDFs become finished, searchable PDFs and per-page sidecars, staged in the
Scan-Eingang for review-then-apply filing. The documentation tree lives
under `docs/`: [concepts](docs/concepts.md) for the nouns, the [stage
pages](docs/stages/fetch.md) for the pipeline, the [design
decisions](docs/design/decisions.md) for the why, and the [code
tour](docs/development.md) for contributors.

## Package layout

The package mirrors the pipeline stages; each subpackage owns one stage.

- `scanpipeline/fetch/` — intake: the POP3 poller for the scan mailbox
  (sender filter, delete only after durable storage), the drop directory,
  the vault raw store, and the fetch ledger.
- `scanpipeline/process/` — the deterministic processor: page extraction,
  image cleanup, rotation, deskew, per-language OCR, blank-page detection,
  the pluggable engine interface, sidecar writing, and document assembly.
- `scanpipeline/file/` — the filing gate: the skill's analysis helpers, the
  proposal report, and the review-then-apply verified move into the archive.
- Top level (cross-cutting): cli, config.

Tests mirror the stage layout under `tests/<stage>/`; the shared scan
fixture builder (synthetic scan PDFs and images with known text, rotation,
and skew) and tests for top-level modules stay directly under `tests/`.
Imports use the submodule-via-parent shape everywhere
(`from scanpipeline.fetch import poller`).

## Python

- Python 3.14+ (the single supported version). Use modern features where
  they help: `tomllib` for TOML,
  `datetime.fromisoformat()` handles the `Z` suffix directly (no
  `.replace("Z", "+00:00")`), `datetime.UTC` (not `datetime.timezone.utc`),
  `typing.Self` for return type annotations, `match` statements where they
  fit.
- Runtime dependencies are added deliberately, one at a time, with
  justification in the commit message. The current set: `reportlab` (the
  invisible searchable-text layer under the scan image, the
  hocr-transform.py port). The external tool stack (tesseract, qpdf,
  poppler, ImageMagick, enchant, deskew) is invoked as subprocesses and
  installed on the host, outside this package. `ocrmypdf` sits behind the
  optional `ocrmypdf` extra until the engine decision (DDR-3) lands.

## Code style

- Compact code: concise docstrings (single line where clear), direct
  expressions, comprehensions where they improve readability. Avoid one-off
  abstractions, duplicated work, and unnecessary I/O.
- No section-divider comments; function names and docstrings are sufficient.
- Imports at module level only — never `from __future__ import annotations`,
  no TYPE_CHECKING blocks.
- Import modules, not symbols: `from scanpipeline import config`, then
  `config.load()`. Submodule imports via the parent package are fine
  (`from scanpipeline.fetch import poller`, then `poller.run()`); what is
  banned is importing symbols — `from scanpipeline.config import load` is
  the violation shape. The same discipline applies to stdlib and
  third-party modules.

## Error handling

Catch only expected, recoverable failures and let everything else surface —
no broad try/except with continued processing. The caught set, enumerated by
trust boundary:

- **POP3 and mail server** (fetch): `poplib.error_proto` and `OSError`
  (connection resets, timeouts) — a failed poll is logged and retried on
  the next interval; the mailbox delete fires only after every attachment
  of the message is durably in the vault.
- **Email attachments and PDFs** (fetch, process): parse and decode
  failures (`email.errors.MessageError`, `ValueError` at the PDF boundary) —
  durably recorded fetch or processing failures that block the filing gate.
- **Subprocess tool failures** (process): non-zero exits from tesseract,
  qpdf, pdfimages, ImageMagick, deskew — recorded per page as processing
  failures; a missing tool is a startup-time environment error.
- **Sidecar and state JSON** (process, file): `json.JSONDecodeError` /
  `UnicodeDecodeError` — a corrupt sidecar, ledger, or processing record
  refuses the load with an actionable message; the skill refuses stale
  sidecar schema versions.
- **Config and CLI input** (cli, config): validation raises `ValueError`
  with an actionable message; `cli.main` catches it once for a clean exit-2
  report.

Each durably recorded failure blocks the filing gate. Anything else
propagates and aborts the run. Validate external input at trust boundaries
(mail payloads, attachments, PDFs, sidecar JSONs, CLI arguments); raise
`ValueError` for user errors.

## Logging

- `logging.getLogger(__name__)` in regular modules.
- Entry-point modules (run via `python -m ...`, where `__name__` becomes
  `"__main__"`) use an explicit path:
  `logging.getLogger("scanpipeline.cli")`.
- Never log credentials: the POP3 password lives only in the XDG config
  file and never reaches a log line, a sidecar, or the ledger (see the
  [security reference](docs/reference/security.md)).

## Testing

- `unittest.TestCase` with `subTest()` for parameterized tests.
- Never mock this package's own internals — mocks auto-create non-existent
  attributes and hide integration bugs.
- Add focused regression tests for behavior changes.
- Unit tests run without the external tool stack; integration tests over
  the scan fixtures need tesseract et al. and run host-side.

## State machines

When an entity tracks multiple named states (the document lifecycle:
fetched → processed → clean | flagged → proposed → filed | discarded, with
reprocess loops), model the states explicitly — no ad-hoc boolean flags or
implicit encodings such as "field X is None means state Y". Every formal
state machine has a mermaid `stateDiagram-v2` diagram in its documentation
(the document lifecycle's lives in the [process stage
page](docs/stages/process.md)) showing all states, the start state,
event-labeled transitions, and regression paths. A state machine without
its diagram is incomplete and must not be merged.

## Markdown

- Format markdown files before committing: `npx prettier --write <file>`.
- Use generic example values in code and docs (`scanner@example.com`
  addresses, `pop.example.com` hosts); never real account data.

## Writing style

Describe the current state, standalone. Each artifact (README, docs pages,
commit messages, review replies) must read correctly on its own, without
any earlier version of itself: state what things ARE and what they ENABLE.
When a description changes, rewrite it in place — the revision story
belongs in commits and review comments, not in the artifact. Do not
document negatives as framing: a sentence whose only job is to say
something is absent is replaced by the affirmative statement of where the
thing actually lives, or dropped. Negative information is correct only
when the absence is itself the load-bearing fact for the reader. Test each
negative against: does the reader need this fact?

## Git

- Every commit: `--signoff` and
  `--trailer "Assisted-by: OpenCode <noreply@opencode.ai>"`.
- Never push to a remote named `origin`; the GitHub mirror remote is `github`.
- The repo is code-only: never commit credentials, scanned documents, or
  archive inventory. Test fixtures are synthetic (the scan builder).
