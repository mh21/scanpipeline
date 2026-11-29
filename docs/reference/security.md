# Security

How the tool handles credentials, untrusted input, and your documents.

## Credentials

- The POP3 credentials (host, user, password) live only in the XDG config
  file (`~/.config/scanpipeline/config.toml`), never in the repository,
  and never in logs, sidecars, or the fetch ledger. Fetch-stage code
  reads them at connect time and never passes them through a logging
  call.
- The repository is code-only: no credentials, no scanned documents, no
  archive inventory. Test fixtures are synthetic documents built by the
  scan fixture builder.

## Untrusted input

Mail payloads, their attachments, PDFs, sidecar JSONs, and CLI arguments
are external input, validated at trust boundaries: user errors raise
`ValueError` with actionable messages; malformed attachments and PDFs
become durably recorded failures that block the filing gate — never
silent skips; anything unexpected propagates and aborts the run.
Attachment types are sniffed from content bytes, never trusted from
filenames.

## Your documents

- The vault (`~/.local/share/scanpipeline`) is a hidden dotdir:
  content-sniffing desktop indexers skip hidden directories, while the
  Scan-Eingang in `~/Documents` is the intentionally visible surface.
- Raw fetches are byte-identical to the mailed attachment and never
  rewritten; every derived artifact regenerates from them via
  `reprocess`.
- The processor's only network peer is the scan mailbox's POP3 server.
  The filing skill runs on an LLM and sees sidecar content (extracted
  text, metrics) — that judgement is its job (DDR-6); the deterministic
  pipeline stays offline.
- The archive is written only through the user-approved, SHA256-verified
  move; nothing is filed, deleted, or pruned on trust.
