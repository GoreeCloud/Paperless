# Security

Internal revision: rev.2
Last edited: 2026-12-15T07:08:41+00:00
External edition: not assigned

This source foundation has no network listener, authentication, document-byte storage service or deployment. The local SQLite metadata adapter requires trusted caller-controlled workspace and protected local filesystem; it is not a tenant-authentication boundary. Use synthetic fixtures only until operational authorization and isolation are qualified. The tag helper is not an access-control decision: authorize every supplied node/edge first; never use its output alone to authorize mutation. A SHA-256 fingerprint is not authenticity, authorization or malware screening. Untrusted file parsing, permission-aware search, sharing, email, backups and AI require separate threat models and negative tests. No credentials or private endpoints belong in source. Report vulnerabilities privately through the repository security reporting facility when enabled; do not post sensitive data publicly. Review upstream advisories before importing affected subsystems. No security certification is asserted.
