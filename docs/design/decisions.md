# Design decisions

The design decision record for scanpipeline, numbered and authoritative.
The successor of the interactive Node.js scanserver: a headless,
non-interactive scan processor plus an AI filing skill for the family
archive "Gescannter Schriftverkehr". Initial decisions from the design
session of November 2026.

## DDR-1 Platform: new Python repository

The rewrite starts a new repository (scanpipeline) instead of continuing in
the scanserver repo. The old repo is frozen as reference and stays runnable
as a fallback during the transition; the successor gets a clean Python-only
codebase with no JavaScript history. The vendored assets it reuses (the
Deskew 1.30 binary, hocr-transform.py) are copied into the new repo.
Rejected: in-place rewrite (buries a Python rewrite inside the JS history
and mixes two tool stacks in one repo); a Python-beside-JS transition (the
frozen old repo already provides the parallel-run fallback, so a mixed
state adds nothing).

## DDR-2 Intake: scanner→Gmail→POP3 retained, durability-first

The scanner (an Epson configured for scan-to-email) keeps delivering to the
dedicated Gmail account; the processor polls it via POP3 with a sender
filter, exactly like the predecessor. One email attachment equals one
document — the human scans one document at a time instead of batches. A
watched drop directory stays as secondary intake. Credentials live only in
the XDG config file, never in the repo or logs. The fetch is
durability-first, unlike the predecessor: attachments are written to the
vault raw store under deterministic docid names (fetch timestamp +
sequence) and the fsync contract (temp → flush → fsync → rename → fsync
dir → re-stat), each raw's SHA256 recorded in the fetch ledger, and the
POP3 delete fires only after every attachment of the message is durably
stored — a crash mid-fetch re-fetches and collapses to a no-op when the
digest is already in the ledger. Rejected:
directory-only intake (requires reconfiguring the scanner or a manual
copy step per scan); manual CLI fetch (adds a per-scan step, contrary to
the zero-interaction goal); the predecessor's order (enqueue processing,
then delete the mail, with everything living in a clearable cache — the
raw scan is irreplaceable once the paper is discarded).

## DDR-3 Engines: subprocess port and ocrmypdf behind one interface, default chosen by evidence

The processor has a pluggable engine interface with two implementations:
(a) a subprocess port of the proven scanserver chain — qpdf page split,
pdfimages extraction, ImageMagick bilevel cleanup with the Doxie-tuned
`-level 40,75%`, tesseract OCR per language with enchant spell-error
counting as the language heuristic, the vendored Deskew binary, and
hocr-transform.py for the invisible searchable text layer; and (b) an
ocrmypdf-based path. Which engine is the default is decided by an upfront
investigation: feature and implementation comparison (notably whether the
two deskew implementations produce equivalent results) plus a benchmark
over the legacy scan corpus. Rejected: committing to either engine alone
before comparing (the subprocess port is proven but hand-rolled; ocrmypdf
is maintained but does not natively produce the per-language artifacts the
sidecar needs); pure-Python libraries (heaviest dependency stack, most
code to own and test).

## DDR-4 Interface: headless processor plus reprocess CLI

There is no web UI. The processor runs unattended; pages that need human
judgement are flagged in the sidecar and reviewed via the preview images
the processor writes, in any PDF viewer. Fixes run through
`scanpipeline reprocess` (rotate, set language, reorder, drop or restore
pages, switch engine) and a re-run of the analysis. This replaces the
split/sort/rotate/save interaction of the old two-UI app, whose workload
was a few flagged pages per month. Rejected: keeping the Lit frontend as a
fix station (carries a Node server, WebSocket plumbing and a frontend
build into a Python repo for that rare case).

## DDR-5 Filing: AI skill, review-then-apply, archive README as rule source

An OpenCode skill (file-scans) analyzes a user-selected set of staged
documents via their sidecar JSONs — wrong page language, empty pages,
cross-file duplicate rescans, implausible rotation, page-number sequence
problems — and files them into the archive: it reads the archive's
README.md as the single rule source, classifies to a topic folder, derives
the mirrored filename from the document date and the target folder's
naming patterns, and dedupes by SHA256. It proposes; the user approves —
with exact counts (a changed count blocks the apply); only then does it
file, as a verified move: copy into the archive, SHA256-check the filed
copy, only then remove the staging entry, everything under the vault
flock and logged append-only. This mirrors the established sparkasse
_tools workflow (classify → review → dry-run → apply) that the archive
README documents, and the deletion-gate discipline of the
google-photos-local-backup integrity model. Rejected: report-only (keeps
the most manual work in the loop); fully automatic filing (naming errors
would land directly in the family archive, where they are expensive to
find later); move-without-verify (a partially-copied file would silently
lose the only good copy).

## DDR-6 Separation: deterministic processor, LLM only in the skill

Processing is deterministic and reproducible: no LLM calls in the hot path,
every check the skill performs is computable from the sidecar contract,
and language detection stays measurable (per-language OCR with enchant
error counts, or an investigation-proven equivalent). The LLM works only
in the analysis and filing skill, where judgement is needed. This keeps
reprocessing bit-stable and the nightly path independent of API
availability and cost.

## DDR-7 State model: vault / cache / surface, raws are irreplaceable

Durable state, regenerable state, and the visible artifact are three
different things and live in three different places. The vault
(~/.local/share/scanpipeline) holds the durable layer: raw fetch bytes
under deterministic docid names, byte-exact and never rewritten, with
each raw's SHA256 as a field in the fetch ledger (not as its filename —
two scans of the same paper are byte-different, so content addressing
has no dedup payoff here; the digest covers crash idempotency and the
archive dedupe key), the fetch ledger, and
per-document processing records (the idempotency oracle — re-running a
recorded document is a no-op). The cache (~/.cache/scanpipeline) holds
regenerable page working data (extracted images, hocr, previews);
clearing it costs regeneration work, never correctness. The surface
(~/Documents/Scan-Eingang) holds the derived document.pdf + sidecar.json
per document — regenerable from the vault raw via reprocess, visible in
the file manager for the human and the skill to work on. The archive is
external and only written through the gated filing. The predecessor kept
its entire state including the only copy of fetched scans under
~/.cache — expendable by definition; this design corrects that: the raw
scan is the only surviving witness once the paper is discarded, so it
lives in durable space, is written under the fsync contract, and is
pruned only after the document is SHA256-verified inside the archive,
user-gated.

## DDR-8 Design system: the google-photos-local-backup patterns, not its stack

The repo follows the design system of
google-photos-local-backup (the authors' comparable personal Python
tool): the docs tree (concepts/stages/reference/design/development/
code-map/quickstart/FAQ) with the code tour executed by a test; AGENTS.md
conventions (stage-mirrored package layout, import discipline,
trust-boundary error handling, unittest with a fixture builder,
state-machine diagrams); ruff select-ALL with justified ignores;
podman-containerized make targets with -host variants; GitHub CI; XDG
config; never-delete-on-trust gates with exact-count acknowledgements;
and a multi-seat model review panel over unreviewed spans. What does not
transfer: the SQLAlchemy/Alembic/SQLite index (no query surface needs a
database — filesystem and JSON state cover this tool's needs), the CAS
blob store (byte-identical duplication is not a scanpipeline phenomenon
— rescans of the same paper differ in bytes — so raws are named by
deterministic docid with the digest as a ledger field), and
the FastAPI viewer (headless by DDR-4). Rejected: copying the
architecture wholesale (a database for ~7 documents a month is burden
without a query surface); ignoring the precedent (it encodes the
hard-won gate and documentation discipline this tool wants).

## DDR-9 Default engine: ocrmypdf

The [engine comparison](engine-comparison.md) resolves DDR-3's evidence
gate: ocrmypdf is the default engine, the subprocess port the fallback.
The decisive measurement: the vendored reportlab text layer silently
loses 7.4% of recognized words in pdftotext extraction over the legacy
corpus (up to 35% on a single page; 5–9% in the historical saved
documents), while ocrmypdf's fpdf2 layer extracts ~100% of the same
tesseract recognition — the loss is a text-layer rendering defect that
had been present in production for years, and extracted text is the
sidecar era's contract. ocrmypdf also produces ~4× smaller files (2,316
vs 9,422 KiB over the 23-page corpus) and deskew is at parity (0.18°
mean angle agreement with the vendored Deskew binary). The subprocess
port stays buildable as the fallback and gets its text layer moved from
reportlab to fpdf2, closing the word-drop defect class there; the
engine interface's ≥98% pdftotext word-retention contract test binds
both engines. Rejected: the subprocess port as default (keeps a
measured text-loss defect and 4× the file size as the character of the
archive's future documents).

## DDR-10 Deskew border quality bar: no-invented-pixels crop

Deskewed pages are cropped to the largest centered axis-aligned rectangle
of original pixels — the `-g c` semantics of the vendored Deskew binary;
the measurements live in the [engine
comparison](engine-comparison.md)'s quality-bar section. Rotating a W×H
page by θ leaves (W·cosθ − H·sinθ) × (H·cosθ − W·sinθ) of original pixels:
the formula matches measured `-g c` outputs to the pixel in width (four
corpus pages; heights trim slightly beyond it, same angle scale), and no
output pixel is invented. The scanner-black triangles of skewed feeds (16
signatures across the legacy corpus's 575 original page images) have legs
∝ sinθ plus a paper-offset constant, and the crop's trim coefficient
(H ≈ 3474 px at 300 DPI) exceeds the triangles' — the crop swallows the
triangles exactly on the pages where they appear (a measured triangle
band's edge goes from 15.0% dark pixels to 0.0%). The honest limit is
black thicker than angle geometry explains (paper offset, short pages,
double feeds): two such bands survived the predecessor's crop and landed
in the archive (`2025-01-13-adfc-mitgliedsbeitrag.pdf`,
`2025-03-20-bündnis-90-die-grünen-spendenbescheinigung.pdf`) — they become
the skill's edge-darkness flag cases, not crop work. Per-page size
variance (a few px ≈ 1–2 mm at typical angles) is accepted.

The geometry stage — angle detection → rotate → no-invented-pixels crop →
bilevel cleanup, the vendored Deskew `-b ff -g c` — runs shared in front
of both engines; the engine choice covers OCR and the text layer, and the
ocrmypdf path hands the engine an already-geometrically-fixed image.
Rejected: white fill at native scan size (keeps the scanner-black
triangles the crop removes and invents wedge pixels); border
normalization — flood-filling edge-connected dark regions white —
(content-destroying: the Argenta statement's printed corner emblem and
edge-touching rules are document content, ~300 px deep against an
angle-scale 10–40 px trim, and survive the crop).

## DDR-11 Language detection: single combined pass with a Hangul gate

One combined tesseract pass per page (`-l deu+nld+eng+fra+kor`) plus
enchant counts over the four Latin dictionaries, with a Hangul-ratio
gate: a Korean-positive page is labeled `koreng` and gets a second
`kor+eng` pass for a cleaner text layer. On the legacy corpus this
agrees with the predecessor's five-pass argmin on 19 of 23 pages; the
four disagreements are sparse pages whose `koreng` wins the user
historically overrode anyway. Korean is a real archive language (the
dog's Korean import papers, 15 saved pages with Hangul), which the
Hangul ratio detects deterministically. OCR cost drops from ~10 s to
~2 s per page. Rejected: the 5-pass scheme (5× the OCR cost to preserve
wins the user overrode); LLM-based detection (violates the
deterministic-processor separation of DDR-6).
