# Upstream qualification — OCR and classification

Internal revision: rev.1
Last edited: 2026-12-15T07:54:12+00:00
External edition: not assigned

Scope: Paperless-ngx v3.6.1, b9098ad4675f6e21d0a1d63da27a52c70d0fa02b, verified through authenticated GitHub CLI. uv.lock blob fd7ed9776bea9d3f88bc9e18d78b2a3f5341b6bf, 769849 bytes, parsed 273 package records; this is a selected inventory, not a complete SBOM or dependency/license clearance.

| Selected lock entry | Version |
|---|---|
| Django | 5.2.20 |
| OCRmyPDF | 17.12.1 |
| pikepdf | 10.13.0.post1 |
| Pillow | 13.0.0 |
| scikit-learn | 1.9.1 |
| NumPy | 2.4.1 |
| SciPy | 1.17.0 |
| joblib | 1.5.3 |
| threadpoolctl | 3.6.0 |
| Tantivy | 0.27.0 |
| dateparser | 1.5.1 |
| regex | 2026.9.10 |
| Celery | 5.7.0 |
| psycopg | 3.3.8 |
| Redis client | 6.4.0 |

Source boundaries inspected: tesseract parser imports Django settings, Pillow, document parser/utility helpers, OCR config/model choices, shared parser utilities and OCRmyPDF resources. Shared parser utilities include pikepdf and subprocess helpers. Classifier imports Django cache/models, signed pickle persistence, Snowball terms and lazy numerical/search dependencies. Matching requires model, filter and permission services; do not strip permission logic. Date parser depends on dateparser, regex and Django-bound timeout helper. Full file-level and transitive dependency review is outstanding. The authorized development host has pdftotext; tesseract and ocrmypdf commands were not found in PATH. No install, external service or live user data.

Admission: unchanged standalone Snowball dataset with embedded permissive three-clause notice plus original bounded term-frequency adapter; no runtime external package. Tested 174 unique entries, English filtering, deterministic counts, normalization and limits. Reject direct full-parser/classifier copying until native and Python closure, redistribution rights, security advisories, sandbox/resource limits, permission-scoped inputs and model persistence, synthetic representative OCR fixtures, upstream tests and reproducible builds pass. Do not deserialize untrusted models or use unqualified engines on private documents. No superiority, supported OCR platform, or security certification asserted.
