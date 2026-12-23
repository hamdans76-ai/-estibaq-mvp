# Provisional Stage 9 — release readiness evidence register

2026-12-23. This is a proposed final workstream from core_v2_plan.md, not a formally verified Stage 9 definition and not a release or commercial-readiness decision. Candidate baseline for verified full workflow comparison: a4f2f0e246e8797956a1574d6534901ccc930a30. The subsequent handoff changes have only targeted local evidence until their own CI completes. Do not transfer a runtime result from one commit to a different commit without lab verification.

| Gate | Verified evidence / limitation | Status |
|---|---|---|
| Repository regression | [707 executions](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747768/job/158495253515), 13.875 s, baseline commit; latest handoff targeted 60/60 locally | Baseline passed; latest full CI pending |
| Desktop and mobile | [Chromium 1280x800 and 390x844](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747809/job/158495253551), baseline; synthetic pilot UI only | Baseline passed; latest browser pending |
| Static analysis | [Bandit no findings](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51306747830/job/158495253685), baseline; this cannot prove no vulnerabilities | Baseline passed; latest scan pending |
| Dependency safety | Same audit failed on Pillow 13.0.0 CVE-2026-137940; no suppression | BLOCKED |
| BGE-M3 implementation | [Pinned isolated smoke](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51295082325/job/158455680810), actual 1024-D vectors for two fabricated pairs. General STS diagnostics in core_v2_stage6_report.md, not a Saudi complaint holdout | Integration verified at earlier commit; task-specific acceptance blocked |
| Independent Saudi complaint evaluation | Last documented 0/200 qualifying pairs; genuine human author, two reviews, adjudication, rights and leakage checks required | BLOCKED |
| Scoped institutional access | Synthetic purpose-bound permission, expiration/revocation, isolated provider boundary (core_v2_stage8_report.md), not real institutional authentication | Lab verified; external IAM and scope isolation pending |
| Database/operational recovery | Local SQLite durable synthetic journal and signed exact handoff, subprocess interruption tests. No production storage, protected distributed checkpoint service or actual incident recovery | Targeted lab pass; operational drill and full CI pending |
| Real pilot | Adjacent 28-day windows and uncertainty/bias diagnostics applied to fabricated records only | Not authorized / not started |
| Deployment/data governance | No production change, no paid service, real privacy/rights/consent, secured key storage, actual role and RLS integration, retention, audit and rollback plan unverified in deployed system | BLOCKED pending separate authorization and evidence |
| Final decision | No release approval. Only independent gate completion and separate user decision may authorize deployment | BLOCKED |

## Next work in the development branch only

1. Confirm same-commit CI and preserve exact job evidence and caveats.
2. Construct isolated release-candidate evidence validation that refuses missing/outdated evidence, dependency failures, or unqualified human evaluation; not a deployment workflow.
3. Rehearse restore, migration/rollback, isolation and operational runbook in temporary fabricated environments; measure actual results, distinguish proposed targets from measured recovery.
4. Keep the two Stage 6 acceptance gates open. Do not retune on observed general STS or manufacture human review. No release, publication, production changes, main merge or paid activation.
5. Only after all applicable gates are evidenced, present a decision package to the user. No percent-completion score or commercial readiness conclusion is inferred from passing synthetic tests.


## Verified handoff candidate and provisional evidence gate (2026-12-23)

For exact candidate 3ed84336c789232d423643ddd7ca949c80d19bd0, authenticated GitHub Actions metadata, latest-attempt jobs and job logs were read at 11:08:39 UTC. A compact normalized capture is saved at [release_evidence/3ed84336.json](release_evidence/3ed84336.json), canonical JSON SHA-256 `adacd35cdb258a445608a625af00deafc0446b3cfdb741b8d65ed8e3fbdb6871`. It is historical evidence for that candidate only, not the implementing commit of this gate. An in-repository copy/digest is not an independent trust root: release reviewers must obtain and independently retain authoritative capture and digest.

| Gate | Observed result |
|---|---|
| Regression | [723 executions in 11.737 s, OK](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51316249756/job/158527792288) |
| Desktop/mobile | [Stage H 1280x800 and 390x844 passed](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51316249682/job/158527792216) |
| Static | [Bandit no findings](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51316249706/job/158527792781) |
| Dependencies | Same audit failed: one vulnerability, Pillow 13.0.0 CVE-2026-137940. No suppression |
| Same-candidate isolated RLS | No run for this SHA in retrieved push runs; gate blocked |
| Independent holdout | No eligible human-review evidence; gate blocked |

Implemented core_release_gate as offline diagnostic only. Requires independent capture digest, exact repo/head repository/branch/candidate, push event, latest attempt job identity, expected workflow/jobs, setup steps and required checking steps, positive test count/OK, both viewport log markers, static and dependency counts, RLS marker, freshness (proposed 24 hours max for capture and completed runs), and refuses absent/ambiguous/stale/skipped/mismatched or failed checks. Separates static analysis and dependency failure in the same audit. A structurally complete holdout claim requires qualifying sample/composition, exact candidate, fixed BGE snapshot/model, and aggregate/manifest/gold/provenance digests; still cannot certify actual humans, rights, acceptance or independence, so blocks pending external verification. Institutional authentication, production disaster recovery, actual pilot, data governance and final user release decision are explicitly blocked. No deploy, external request, paid inference, real customer data, auto approval, or release score; CLI always nonzero (1 valid diagnostic, 2 invalid evidence), even for fabricated fully passing technical metadata.

Actual local tests: 21/21 in 0.010 s, compileall passed; replay of the historical authentic connector capture reported regression, browser and static passing, dependencies and same-commit RLS blocked, external gates blocked, release_authorized false. All positive variations of technical/holdout evidence during unit tests are fabricated contract checks, not production measurements or new sample. Latest implementing commit CI pending. Added only a path trigger to the existing isolated branch RLS workflow for changes to the readiness validator; no deployment or new service.

Next: verify latest regression, mobile, static/dependency and RLS results against exact new commit. Build and measure isolated restore/migration/rollback rehearsal with an operator runbook, preserving open independent sample and official security patch gates.


## Verified release-gate candidate (87fd2b8adf53f579650f011597d493ec636a9b2a)

- [Regression](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51317687653/job/158532609380): 744 executions, 21.087 s, succeeded.
- [Browser](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51317687525/job/158532608883): Stage H scenarios passed 1280x800 and 390x844.
- [RLS lab](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51317687593/job/158532609223): PostgreSQL 16 isolated lab completed with ESTIBAQ_RLS_LAB_PASS. This tests the isolated sample policy, not live Supabase or institutional IAM.
- [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51317687683/job/158532609578): Bandit no findings, dependency gate failed on Pillow 13.0.0 CVE-2026-137940. No suppression. Human-review holdout and production gates remain open.

## Provisional Stage 9 — isolated backup, restore and migration rehearsal

Added core_pilot_restore and core_pilot_restore_demo. Uses SQLite online backup for dedicated synthetic journal, checks integrity and exact external head before/after, rejects foreign tables, unsupported schema, corrupted or incomplete bundles. Bounded file size, dedicated store-derived domain-separated HMAC over canonical manifest (digest and byte count, exact checkpoint and schema version); independent manifest pin and latest external head required. Restore exclusively creates a new file, verifies copy and exact chain; never overwrites or promotes, rejects symlink/incorrect key/store/old recovery point, and tests WAL source backup. Rehearsal schema change adds compatible JSON event-kind index and user_version=2 only on separate verified clone; actual transaction rollback on injected fault or child process exit after DDL; successful migration and forward-compatible authorized writes checked. Rollback uses a separate verified baseline clone without post-baseline writes; refusing older checkpoint when state has advanced avoids silent loss. No client data, backup of production, secret store, cross-machine recovery, automatic failover or production RPO/RTO certification. Local operator owns protected independent head, key, manifest pin, filesystem and serial access; no encryption or backup retention enforcement.

Actual local Python 3.12 / SQLite 3.55.0: 55/55 targeted executions (19 new restore/drill tests + 20 store + 16 handoff) in 0.671 s, compileall passed. Two specific measured CLI drills on temporary synthetic fixtures, not statistical benchmarks:

| Synthetic requests | Journal events preserved | SQLite bytes | Backup ms | Restore ms | Migration ms | Rollback restore ms |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4/4 | 8,192 | 1.359 | 1.075 | 1.236 | 1.040 |
| 50 | 151/151 | 86,016 | 6.508 | 4.769 | 8.665 | 3.834 |

Zero event loss relative to independently pinned head in these two drills. Both simulated migration failures rolled back; migrated clone supported a new authorized read; restored clone denied access after revocation; source head unchanged. No measured production recovery time or recovery point objective. Full CI for new implementing commit pending. Operational procedure in [core_v2_operations_runbook_ar.md](core_v2_operations_runbook_ar.md). Existing isolated RLS path trigger expanded only to this restore module and its tests for same-candidate evidence.

Next: verify four same-commit workflows, perform integrated release evidence/operations drill across the isolated components, consolidate remaining real-world external gates and then avoid repeated synthetic work unless a material change warrants it.
