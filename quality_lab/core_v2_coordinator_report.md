# Provisional Stage 9 — bounded pilot journal coordinator (2026-12-23)

## Defect and implementation

Previous [local load report](core_v2_multitenant_report.md) observed one committed request and 15 stale-head denials when 16 contenders used one independently pinned journal head. Stale-head rejection was correct for that API. The new **opt-in** local coordinator serializes each synthetic pilot scope's operation through the existing signed store and independently retained LocalHandoff checkpoint. No changes to existing direct store API, legacy engine, authentication, thresholds, production or main.

- Server-owned route maps pilot ID to exact tenant/service/channel, store, head directory and scoped provider. Only the already authenticated principal and pilot ID enter the run adapter. The underlying current membership/plan-bound grant and scoped aggregate provider validation remain mandatory. Configuration restricts all entries, memberships and grants to the route.
- One route writer; bounded process-wide and per-route admission (defaults 16 admitted including waiters, 4 per route including writer, 2-second local lock wait; configurable bounded ranges). Reject saturated or timed-out requests before provider reads; no retries or queued unbounded executor. Separate Linux flock serializes cooperating processes on the same local filesystem, rejecting concurrent external contenders immediately. Trusted time is checked after admission, not captured at submission. No distributed lock or guaranteed provider completion deadline.
- Each successful/denied/error journal run first stages signed intent, commits SQLite, then verifies and persists exact next checkpoint before delivering a result. Existing pending ticket blocks new runs. Explicit admin recovery settles only known committed/not-committed intent, never replays provider or redelivers the result. Unexpected external journal progress does not become trusted automatically. Configuration and recovery use the same scope lock. Never unlink lock files, bypass coordinator, share head directories or replace trusted store paths.
- Rejected admission is not journaled as a completed access attempt; authenticated ingress/rate limits and protected separate telemetry are still needed. Provider, clock, keys, directories, identities, authorization roles and routing remain trusted server-side inputs. Local file locks and files are not distributed/protected independent checkpoint services. No real field data, HTTP or BGE-M3 inference. This does not fix the earlier mixed-corpus aggregate-exclusion side channel in the legacy NLP pipeline.

## Executed evidence

Python 3.12.16 Linux; 78/78 targeted local unit tests, including 12 new coordinator tests and 66 existing pilot store/handoff/access and multitenant tests. Actual Linux child process lock; simulated post-commit/pre-settlement failure blocks delivery and requires explicit recovery. Existing handoff tests exercise process termination on both sides of commit. Other tests demonstrate local queue timeout, global/per-route saturation, release of admission capacity, independent tenant progress, expiry while queued, revocation, missing trusted checkpoint, wrong provider/config, unknown route/foreign principal and refusal of untrusted DB advancement. Compileall succeeded.

Three actual simultaneous batches of 64 operations each (16 synthetic tenants, 3 authorized and 1 foreign request per tenant, one scoped journal per tenant, max admitted 64/per-route 4/wait 5 s), with distinct expected aggregates. The requested load is not equivalent to the earlier shared-journal drill and is not a production benchmark.

| Batch | Completed | Foreign denied | Provider reads | Verified signed events (including config) | Wall ms |
|---|---:|---:|---:|---:|---:|
| 1 | 48 | 16 | 48 | 192 | 342.574 |
| 2 | 48 | 16 | 48 | 192 | 322.623 |
| 3 | 48 | 16 | 48 | 192 | 350.625 |
| Total | 144 | 48 | 144 | 576 | — |

Zero unexpected outcomes or stale-head rejects in these batches; each final trusted head verified all 12 events. Foreign attempts returned no data and triggered no provider read. Results include file and database durability work in a temporary local filesystem. No operational capacity or security certification.

Raw [aggregate evidence](release_evidence/coordinator_load_2026-12-23.json). Reproduce with `python -m unittest -v test_core_pilot_coordinator test_core_multitenant_load test_core_pilot_handoff test_core_pilot_access test_core_pilot_store`; `python -c 'from test_core_pilot_coordinator import coordinated_drill; print(coordinated_drill(16))'`. CI must verify the exact new candidate separately.

## Remaining

The two external Stage 6 gates remain (last independently verified Saudi human pair sample 0/200; unsuppressed Pillow audit). The coordinator is not an authenticated serving layer; production IAM, distributed/process-global admission, secure external checkpoint storage, audit of rejected ingress, bounded provider execution, scoped legacy pipeline providers, institutional pilot and explicit release/engine integration decisions remain outside this lab. No automatic merge, production activation or paid service.
