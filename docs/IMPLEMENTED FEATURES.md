# Implemented features

Internal revision: rev.5
Last edited: 2026-12-15T07:48:33+00:00
External edition: not assigned

- Document DNA: streaming SHA-256, byte count, limit validation and trusted-digest comparison. 15 synthetic unit tests passed.
- Hierarchical Tags: ancestor/descendant traversal and height using unchanged upstream tag engine plus original snapshot validator. 13 synthetic unit tests passed.
- Local catalog and lineage: persistent SQLite metadata, append-only revisions, scoped queries, idempotent operation replay, conflict detection, pagination, schema validation and concurrent-write tests (17 synthetic tests).
- Reviewed-original store: bounded streaming, per-workspace content-addressed storage, no-replace publication, verified old-revision reads, deduplication, failure/retry handling and normal-exception cleanup (19 synthetic tests).
- Smart Inbox foundation: private separate quarantine, durable review states, explicit trusted screening and review callbacks, workspace-scoped pagination, denial on missing/negative/invalid decisions, fingerprint recheck and promotion replay (23 synthetic tests).
- Archive Capsules and reconciliation: single-revision export, no-overwrite publication, canonical manifest and bounded integrity verification; read-only quiescent inventory with missing/invalid/orphan/staging/unexpected reports (18 synthetic tests).
- Exact evidence: Python 3.12.3 local suite, 105/105 passed. No live scanner, authenticated intake, signed/fresh screening evidence, runtime authentication, power-loss qualification, full backup/restore, client or MIPS integration verified.
