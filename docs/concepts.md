# Concepts

The nouns of the pipeline, each in a paragraph, the way the code treats it.

## Fetch

One scan's arrival. The scanner (an Epson configured for scan-to-email)
emails each scan PDF to a dedicated mailbox; the fetch stage polls it via
POP3 with a sender filter, plus a watched drop directory as secondary
intake. One email attachment is one document — the human scans one
document at a time, no batch splitting. The attachment's bytes land in the
vault under a deterministic docid name, written under the fsync contract,
with the SHA256 recorded in the fetch ledger; the POP3 delete fires only
after every attachment of the message is durably stored. A re-fetch after
a crash (digest already in the ledger) is a no-op. POP3 credentials live
only in the XDG config file — see the [security
reference](reference/security.md).

## Document

One scanned physical document: one email attachment, identified by a
deterministic docid (fetch timestamp + sequence). A document has a
lifecycle — fetched → processed → clean | flagged → proposed → filed |
discarded, with reprocess loops — modeled as an explicit state machine;
its diagram lives in the [process stage page](stages/process.md). The raw
bytes are irreplaceable: the paper is typically discarded after scanning,
so the vault raw is the only source every derived artifact (cleaned pages,
OCR, the assembled PDF) regenerates from.

## Page

One page of a document, the unit of processing: extracted from the raw
PDF, cleaned (bilevel conversion), rotated, deskewed, and OCR'd per
configured language. Each page carries its own metrics in the sidecar —
best language, per-language error counts, rotation applied, deskew angle,
extracted text, word count, dimensions — because every check the filing
skill performs is per-page. Clearly blank pages (the duplex blank back)
are detected deterministically (ink coverage plus zero words) and recorded
in the sidecar; borderline pages stay and are flagged for review.

## Vault

`~/.local/share/scanpipeline` by default (XDG data home; overridable with
`--data-root` or the config file). The vault is a hidden dotdir holding
everything durable:

    <root>/raw/<docid>                                fetch bytes, byte-exact, never rewritten
    <root>/state/                                     fetch ledger + per-document processing records

Raw writes follow the fsync contract — temp file, flush, fsync, rename,
fsync of the directory, re-stat — so a crash leaves either the old state
or the new file. Each raw's SHA256 is a ledger field (not its filename:
two scans of the same paper differ in bytes, so content addressing has no
dedup payoff here — DDR-7). The cache (`~/.cache/scanpipeline`) holds
regenerable page working data only — clearing it costs regeneration work,
never correctness. The vault is a hidden dotdir on purpose: desktop
indexers skip hidden directories, while the Eingang (below) is the
intentionally visible artifact.

## Eingang

`~/Documents/Scan-Eingang` by default: the visible staging surface. Per
document a directory `<docid>/` holds the finished, searchable
`document.pdf`, the `sidecar.json`, and per-page previews for flagged-page
review in any PDF viewer or file manager. The Eingang is derived and
regenerable: `reprocess` rebuilds a document's entry from the vault raw.
It lives outside the Syncthing-synced archive root (`~/Documents` is not a
sync root) — staging never syncs into the archive; only the verified
filing move does.

## Sidecar

The per-document JSON contract between the deterministic processor and the
AI filing skill: everything the skill checks is computable from it, so the
skill needs no image re-processing. A versioned schema (the skill refuses
stale versions with an actionable message) carrying per page the language,
per-language error counts, rotation applied, deskew angle, image type,
extracted text, word count, dimensions, and content hashes; document-level
fetch metadata (original filename, fetch date, engine used). The schema is
documented in the [sidecar format reference](reference/sidecar-format.md).

## Filing

The gated exit from the pipeline into the family archive. The AI skill
analyzes a user-selected set of staged documents via their sidecars (wrong
page language, empty pages, cross-file duplicate rescans, implausible
rotation, page-number sequence problems), reads the archive's README.md as
the single rule source, and proposes per document: verdict, problems,
target directory, archive-convention name. The user approves with exact
counts; the apply is a verified move — copy into the archive, SHA256-check
the filed copy, only then remove the Eingang entry — under the vault flock
and logged append-only. Nothing is filed, deleted, or pruned on trust; see
the [file stage page](stages/file.md).

## The pipeline

```mermaid
flowchart LR
    mail[scan mailbox] -->|"fetch"| raw[vault raw + ledger]
    raw -->|"process"| eingang["Scan-Eingang: document.pdf + sidecar"]
    eingang -->|"file: propose → approve → verified move"| archive[family archive]
```

Three stages own this, one package each: **fetch** (mailbox to vault raws
and ledger), **process** (raws to searchable PDFs, sidecars, previews),
**file** (staged documents to verified archive entries). The [stage
pages](stages/fetch.md) walk each one.
