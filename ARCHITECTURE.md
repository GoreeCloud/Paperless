# Architecture

Internal revision: rev.2
Last edited: 2026-12-15T07:08:41+00:00
External edition: not assigned

The initial modular Python foundation separates original domain primitives in paperless_core/ from unchanged upstream engine code in engines/paperless_ngx/. The tag adapter validates closed, bounded snapshots and rejects cycles. The caller must first authorize every record and edge. The fingerprint primitive reads bounded streams and compares content against a separately trusted digest.

The local catalog uses SQLite schema v1, transactional append-only metadata, workspace-scoped reads, revision compare-and-append, operation IDs for replay and bounded history. Its trusted caller supplies workspace and database location; no authentication or file-byte persistence. SQLite is a local qualification adapter; PostgreSQL remains the service target.

Target architecture: one versioned API, identity and authorization boundary, orchestration and replaceable adapters; OCR, classification, archive conversion, search and workflow engines; PostgreSQL metadata, preserved originals and rebuildable index. Use independently configured infrastructure. Original web/PWA and native clients consume the API. No runtime services or clients implemented yet.
