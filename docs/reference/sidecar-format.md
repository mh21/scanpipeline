# Sidecar format

The per-document sidecar JSON is the contract between the deterministic
processor and the AI filing skill: everything the skill checks is
computable from it, so the skill needs no image re-processing.

The schema lands with the processor. Its planned shape, per the [decision
record](../design/decisions.md): a versioned schema (the skill refuses
stale versions with an actionable message); per page — best language,
per-language error counts, rotation applied, deskew angle, image type,
extracted text, word count, dimensions, content hashes; document-level —
fetch metadata (original filename, fetch date, engine used) and the
schema version.
