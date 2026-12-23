# Qeu evidence guard, 2026-12-23 (isolated development)

Base: 86bfe7066fc23bfa738b88d45a7634ee933bd837 (feature/estibaq-ai-core-v2).
This change addresses the Qeu display path only. The legacy patterns and historical_alerts
functions remain available for existing synthetic V2 tests. The Qeu render path never
uses those permissive functions. No main update, production deployment, external alert
or database write. No dependency/security or independent semantic holdout gate is closed.

## Actual database inspection (read-only)
The authorized project returned 0 real and 5 test rows. The unique constraint on
(source_type, external_post_id, is_test) exists. The current CHECK permits x, tiktok,
google_play, app_store, google_maps, instagram, youtube, facebook, reddit,
ministry_commerce, sfda and other_public. It does not allow a dedicated recall/istidaa
source code. No permission/schema change was made. Unknown/other_public is not
counted as independent customer evidence until its origin can be classified safely.
Official sources remain separate.

## Implementation
- Require explicit false is_test, exact Qeu brand, source allowlist + HTTPS host,
  nonblank source ID, sanitized text, author token, category, specific root cause,
  aware timestamp, negative/mixed and claim/verified evidence status.
- Exclude future/old records, official and unclassified sources, conflicting
  same-source/ID records, and neutral/positive/unknown sentiment.
- Count independent author-or-normalized-text components per time bucket and exact
  normalized issue key (category + root cause). Exact repeated text is conservatively
  counted once, including across platforms; distinct author tokens are not proof of
  real-world independence. Under-counting is possible.
- Default historical alerts to unavailable without an independently confirmed
  30-calendar-date coverage declaration; red additionally requires prior similar
  pattern and at least three verified severe groups in the current 24h window.
- Keep source type and genuine/fictional filters on the database read and additionally
  reject mixed or wrong-brand returned pages before display. Test checkbox displays
  fictional records, but genuine alert counters always remain zero in that view.
- These are review signals only; upstream evidence and normalized cause quality
  are not independently verified by the adapter. A semantic paraphrase benchmark
  and real source identity/coverage verification are still required.

## Executed evidence
Local Python 3.12: 30 tests passed (25 added + five legacy tests).
The legacy negative control loop had 0/100 false red synthetic cases.
The new tests cover thresholds, strict filtering, official and unknown-source
exclusion, URL validation, source-ID conflict, author/text deduplication,
same-category different causes, time boundaries, coverage and historical severity,
a real in-memory SQLite unique-key/ON CONFLICT rehearsal, and a mocked
database/Streamlit render contract (including mixed backend failure).
The SQLite test mirrors the inspected key; it is not a PostgreSQL insert test.
No production rows were inserted.

One real Streamlit AppTest was authored but skipped locally because Streamlit is not
installed. A push-only isolated branch workflow requests the test; do not claim its
success before observing a completed passing run. No real dashboard deployment or
live end-to-end source ingestion test is claimed. Real Qeu row count was zero.
