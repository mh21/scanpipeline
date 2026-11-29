# Stage: file

The third pipeline stage: staged documents in, verified archive entries
out. Package: `scanpipeline/file/` (the skill's analysis helpers, the
proposal report, and the review-then-apply flow land with the
implementation).

Scope, per the [decision record](../design/decisions.md):

- The AI skill analyzes a user-selected set of staged documents via their
  sidecar JSONs — wrong page language, empty pages, cross-file duplicate
  rescans, implausible rotation, page-number sequence problems — and
  proposes per document: verdict, problems, target directory,
  archive-convention name (the archive's README.md is the single rule
  source; document date extracted from OCR text; SHA256 dedupe against
  the archive).
- Filing is review-then-apply: the user approves with exact counts (a
  changed count blocks the apply); the apply is a verified move — copy
  into the archive, SHA256-check the filed copy, only then remove the
  Eingang entry — under the vault flock, logged append-only.
- Flagged documents loop back through `reprocess` and re-analysis; the
  vault raw is retained until the document is verified in the archive and
  pruned only user-gated.

```mermaid
flowchart LR
    eingang[Scan-Eingang] --> propose[skill proposal]
    propose -->|user approval| move[verified move]
    move --> archive[family archive]
```

The full flowchart, invariants, and honest quirks land with the stage's
implementation.
