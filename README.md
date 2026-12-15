# GoreeCloud Paperless

Internal revision: rev.7
Last edited: 2026-12-15T07:54:12+00:00
External edition: not assigned

Your documents. Your archive. Your control.

Private, independently self-hosted document management and archiving for personal and family records. GoreeCloud Paperless is a Rebranded Import of essential Paperless-ngx backend technology, with independent clients, APIs and workflows.

**Current maturity:** backend foundation, not a usable document management server. Fingerprinting, tag traversal, local metadata lineage, reviewed-original preservation, internal Smart Inbox review, bounded reconciliation and single-revision Archive Capsules are available in the tested source. No API, OCR, authentication, untrusted intake, UI, release or deployment exists yet.

Run the dependency-free local suite: `python3 -m unittest discover -s tests -v` (Python 3.12 tested).

See [features](docs/FEATURES.md), [roadmap](docs/ROADMAP.md), [objectives](docs/OBJECTIVES.md), [provenance](IMPORTS.md), [security](SECURITY.md), and [license](LICENSE).

The classification text foundation includes an unchanged upstream Snowball English stop-word dataset and an original bounded term-frequency adapter. This is not a trained classifier, OCR engine or search service. See [upstream qualification](docs/UPSTREAM-QUALIFICATION.md).
