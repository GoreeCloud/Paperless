# Architecture

Internal revision: rev.6
Last edited: 2026-12-15T07:54:12+00:00
External edition: not assigned

The initial modular Python foundation separates original domain primitives in paperless_core/ from unchanged upstream engine code in engines/paperless_ngx/. The tag adapter validates closed, bounded snapshots and rejects cycles. The caller must first authorize every record and edge. The fingerprint primitive reads bounded streams and compares content against a separately trusted digest.

The local catalog uses SQLite schema v1, transactional append-only metadata, workspace-scoped reads, revision compare-and-append, operation IDs for replay and bounded history. Its trusted caller supplies workspace and database location; no authentication or file-byte persistence. SQLite is a local qualification adapter; PostgreSQL remains the service target.

The POSIX original store uses per-workspace content-addressed files under a private operator-owned root. Bounded staging, file fsync, no-replace hard-link publication and directory fsync precede catalog commit. Verified revision reads compare bytes with the catalog fingerprint. Failed metadata writes may leave unreferenced originals; replay the same operation, never automatically delete orphans. Read-only reconciliation now inventories missing, invalid, unreferenced, staging and unexpected entries in a bounded quiescent workspace; process-crash cleanup, online consistency, power-loss testing and coordinated backup remain outstanding. Only trusted reviewed input; shared-storage filesystem qualification remains required.

Smart Inbox is a separate SQLite state machine and private quarantine store. Submit -> pending -> clean -> approved -> archived; scanner rejection or reviewer rejection retains the hold. Unavailable, invalid, or failed screening never grants release. Trusted callbacks inspect verified content; the owner separately decides approval. An item ID is reserved as the catalog operation ID; retry reconciles a catalog commit before the inbox state update. Quarantine content is retained, not automatically purged. Callbacks execute under local transaction serialization and require bounded execution before operational use. No live provider, external identity, signature or scan freshness attestation is implemented.

Target architecture: one versioned API, identity and authorization boundary, orchestration and replaceable adapters; OCR, classification, archive conversion, search and workflow engines; PostgreSQL metadata, preserved originals and rebuildable index. Use independently configured infrastructure. Original web/PWA and native clients consume the API. No runtime services or clients implemented yet.

Text preparation uses a dependency-free bounded English term-frequency adapter over the unchanged upstream stop-word dataset. Normalized input and result size are limited; deterministic ordering and no network or model loading. No implicit classification, language detection, shared model, OCR or permission filter. Caller supplies authorized text only.
