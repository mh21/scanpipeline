# Stage: process

The second pipeline stage: vault raws in, searchable PDFs, sidecars, and
previews out. Package: `scanpipeline/process/` (page extraction, image
cleanup, rotation, deskew, per-language OCR, blank-page detection, the
engine interface, sidecar writing, and document assembly land with the
implementation).

Scope, per the [decision record](../design/decisions.md):

- Two engines behind one interface — the subprocess port of the proven
  scanserver chain (qpdf, pdfimages, ImageMagick, deskew, tesseract,
  enchant, the reportlab-based searchable-text layer) and an ocrmypdf
  path; the default is chosen by the pending engine comparison.
- Deterministic processing, no LLM in the hot path; every check the
  filing skill performs is computable from the sidecar.
- Blank pages are detected (ink coverage plus zero words) and recorded,
  not silently dropped; borderline pages stay and are flagged.
- The document lifecycle is an explicit state machine — fetched →
  processed → clean | flagged → proposed → filed | discarded, with
  reprocess loops; its `stateDiagram-v2` lands here with the
  implementation.
- Re-running processing on a recorded document is a no-op (per-document
  processing records); `reprocess` rebuilds a document's Eingang entry
  from the vault raw with overrides (rotate, set language, reorder, drop
  or restore pages, switch engine).

```mermaid
flowchart LR
    raw[vault raw] --> engine[engine: clean, rotate, deskew, ocr]
    engine --> eingang["Scan-Eingang: document.pdf + sidecar"]
```

The full flowchart, invariants, and honest quirks land with the stage's
implementation.
