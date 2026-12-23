# Local concurrent multi-tenant and journal load drill — 2026-12-23

Prior load probes checked a single intake batch and semantic filtering; the
text-risk report measured one short-text processing path sequentially. This
drill uses the existing pipeline, audit adapter, membership resolver, text-risk
review and SQLite pilot store concurrently, with fictional separate scopes.
No new production service, actual institutional IAM, model weights, network
traffic, live database or paid resource.

## Pipeline matrix

Reproduce from repo root:

`python -m quality_lab.core_multitenant_load --matrix`

Raw aggregate measurement: [multitenant_load_2026-12-23.json](release_evidence/multitenant_load_2026-12-23.json).
Python 3.12.16 on local Linux; 9 logical CPUs reported by OS, actual CPU quota
and resource guarantees not certified. Single process, thread pool; barriers
exercise in-flight concurrency, not guaranteed parallel CPU execution.
Preconstruct the corpus, then time executor creation, dispatch, processing
and completion. One warm-up, three repetitions per worker count. No timed
assertions; nearest-rank p95 for each repetition, median of three results.

Fixed 16 fictional tenants, one exact service/channel each, 100 valid short
complaint texts per tenant, one exact duplicate and one non-test row each
(1,632 mixed input rows). 3 distinct defect templates plus ambiguous question
text. Colliding source and document IDs deliberately reused across tenants.
Per-tenant distinct text-risk candidate counts (50 to 65) and synthetic ESQI
(60 to 75). Each tenant submits four successful requests and four expected
denials (viewer, revoked member, another tenant's principal and foreign
snapshot). Each authorized request checks its exact counts, issue, quality
score, knowledge evidence, pending generation status and one deterministic
stand-in encoder call containing only that tenant's authorized document.
Denied requests must not iterate protected inputs or call encoder. Shared
audit sink verifies one pseudonymous event per request and correct actor,
tenant and outcome association. The legacy pipeline's intake exclusion
count can still reflect the number of mixed foreign records; this is a
lab-only mixed input, not permission to deliver a mixed corpus or global
counts in production. Use server-side scoped providers for real access.

Each repetition: 128 requests, 64 completed and 64 expected denials, 128
verified audit events, zero unexpected outcomes. Across 12 repetitions:
1,536 requests, 768 completed, 768 expected denials, 1,536 verified audit
events. All individual assertions passed. Timings below are actual measured
local values from the persisted matrix:

| Worker threads (peak in-flight) | Median batch elapsed ms | Completed requests/s | Median p95 service ms | Median p95 including queue ms |
|---:|---:|---:|---:|---:|
| 1 | 703.055 | 91.031 | 13.627 | 667.036 |
| 4 | 663.424 | 96.469 | 87.838 | 641.936 |
| 8 | 652.851 | 98.032 | 171.387 | 610.214 |
| 16 | 661.019 | 96.820 | 363.024 | 637.510 |

Throughput increases modestly in this run and does not scale linearly.
Sixteen threads slightly reduced throughput versus eight while roughly
doubling service p95; use bounded concurrency rather than assuming more
threads improve performance. These are not real user SLAs: repeated short
templates, deterministic stand-in semantic encoder (not BGE-M3), no HTTP,
DB calls, inference service, cold starts, continuous load, memory profiling
or concurrent write/learning workflow in the pipeline matrix.

## Real local SQLite journal contention

Use the existing PilotStore with separate fictional entries and memberships.
All concurrent contenders deliberately submit the same externally retained
trusted shared checkpoint. The store's writer transaction and exact checkpoint
verification admit one winner only, preserve its audit events and deny stale
contenders before source access. No automatic retry or head adoption.

| Concurrent tenants | Completed | Stale checkpoint rejections | Provider reads | Verified events incl. config | Elapsed ms |
|---:|---:|---:|---:|---:|---:|
| 4 | 1 | 3 | 1 | 4 | 21.957 |
| 8 | 1 | 7 | 1 | 4 | 36.982 |
| 16 | 1 | 15 | 1 | 4 | 88.247 |

This is a functional safety success and a substantive scalability limitation:
one shared journal cannot simply accept all simultaneous requests carrying
one head. This does not mean all requests would fail if a trusted serialized
head coordinator were introduced. No such production coordinator exists.

Second drill: use one existing offline journal per tenant in a temporary
directory with independent key, identity, exact grants and trusted checkpoint.
One worker per journal, three authorized reads, one deliberately foreign
principal and one authorized request returning a wrong-tenant provider batch.
Distinct synthetic ESQI results and exact scope checked for every authorized
read; the foreign principal never reads and the mixed provider never returns
a report. Verify final signed checkpoint for every store. No new deployed
routing, storage, cross-process checkpoint service or retry mechanism.

| Independent journals | Completed reads | Foreign principal denials | Foreign provider rejections | Verified events incl. config | Elapsed ms |
|---:|---:|---:|---:|---:|---:|
| 4 | 12 | 4 | 4 | 60 | 38.810 |
| 8 | 24 | 8 | 8 | 120 | 112.867 |
| 16 | 48 | 16 | 16 | 240 | 201.103 |

## Regression and next work

77/77 targeted tests in 0.544 s, including six new concurrency tests and
71 earlier targeted tests. After adding reproducible CLI matrix entry,
6/6 new tests reran successfully in 0.295 s; compileall passed. The raw
matrix was generated by that CLI. Full CI evidence must be read on the
exact new implementation commit.

Next: scoped bounded admission and explicit trusted checkpoint coordination
with backpressure, no automatic stale-head adoption. Compare per-tenant
journal routing versus a serialized shared journal under isolated
rehearsal and demonstrate independent durable external head handoff and
revocation. Real IAM/provider, multi-process/network workload, database
RLS under concurrent real connections, availability, BGE integration load,
metrics and operational SLAs remain separate gates. Do not claim commercial
capacity, production isolation or independent human evaluation from these
tests. No change to the unresolved independent 200-pair requirement or
Pillow dependency vulnerability; no deployment, main merge or approval.
