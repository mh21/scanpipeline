# Stage: fetch

The first pipeline stage: scanner mail in, durable vault raws and ledger
records out. Package: `scanpipeline/fetch/` (the POP3 poller, the
drop-directory watcher, the raw store, and the fetch ledger land with the
implementation).

Scope, per the [decision record](../design/decisions.md):

- POP3 polling of the scan mailbox (sender-filtered, configurable
  interval) plus the drop directory as secondary intake; one email
  attachment is one document.
- Attachments land in the vault raw store under deterministic docid names
  (fetch timestamp + sequence), written under the fsync contract; each
  raw's SHA256 is a fetch-ledger field, so a crash re-fetch collapses to
  a no-op.
- The POP3 delete fires only after every attachment of a message is
  durably stored; the ledger records per-message attachment counts,
  digests, and outcomes.
- A single-writer flock on the vault keeps the poller, manual CLI runs,
  and the skill's apply from interleaving.

```mermaid
flowchart LR
    mail[scan mailbox] --> filter[sender filter]
    filter --> raw[vault raw + ledger]
```

The full flowchart, invariants, and honest quirks land with the stage's
implementation.
