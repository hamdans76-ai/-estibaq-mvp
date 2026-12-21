# V2 test evidence

2026-12-21. Source commit: 5d004e53dcd1555dfa74d10f9c63bf8aa929f46a.

Local isolated Python unittest: `python -m unittest -v test_core_knowledge` — 5 passed, 0 failed, 0.001 s.

Verified local Git blob hashes against connector-fetched source:
- quality_lab/core_knowledge.py: e439e2751ae67e5221d1327a7a3a4db79b4cb007
- test_core_knowledge.py: 7270a2d82b09926307a17d492f55ac7ed93c9b6e
- quality_lab/hybrid.py: df548226594f5e141bc2e518839e1009c0d1cada

Tests: invalid limit, no match, no role, tenant and role isolation including non-synthetic exclusion, unknown tenant.

Direct git clone blocked by DNS; exact source reconstructed from GitHub connector and hashes verified. Full regression suite, semantic retrieval, production authentication, browser and mobile tests remain unverified. No production changes or paid services.
