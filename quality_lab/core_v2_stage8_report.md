# Stage H (8): one-service pilot measurement preparation

Status: synthetic implementation only, not a field pilot, model evaluation or accreditation.

## Implemented

- Fixed two adjacent 28-day periods within one tenant/service/channel, with named predeclared aggregate strata. Separate aggregate eligible transactions, invitations, valid responses and favourable responses. Each eligible unit is a transaction, not a unique person.
- Reuse G's existing coverage/ESQI and complaint exposure comparison. Reconcile each complete day with the transaction denominator and CSAT favourable/valid counts. Missing, incomplete, duplicate, future, non-synthetic and inconsistent records cannot produce a complete pilot survey comparison. Periods still open do not receive estimates.
- Report invitation coverage, response rates, respondent favourable share, a conditional Wilson 95% binomial interval (minimum 30 valid responses, an exploratory reporting floor only), and worst-case eligible-unit favourable-share identification bounds under arbitrary nonresponse. The interval is not a population confidence claim: independence and probability sampling are unverified. Compare stratum response gaps and baseline eligible-transaction mix-standardized respondent favourable change; standardization does not remove within-stratum selection bias. No statistical significance, causality, representativeness, alert, human-review or deployment approval.
- Role/tenant check before scanning, exact scope filtering; no raw customer data, storage, network, production endpoint or new dependency. Authentication, source authenticity, invitation/response deduplication and complete sampling frame must be verified externally before any real pilot.

## Actual targeted local evidence

Python 3.12, 17 new tests plus 12 unchanged coverage tests, 29/29 passed in 0.049 seconds. Fixtures are fabricated; 56 daily coverage records and 112 daily stratum aggregates, 2,800 eligible transaction-units per period.

| Metric | Before (28 days) | After (28 days) |
|---|---:|---:|
| Eligible transactions | 2,800 | 2,800 |
| Invitations | 2,800 | 2,800 |
| Valid responses | 1,260 | 840 |
| Response among eligible | 45% | 30% |
| Favourable among respondents | 73.33% | 40.00% |
| Conditional Wilson 95% interval | 70.82–75.70% | 36.74–43.35% |
| Worst-case eligible favourable-share bounds | 33–88% | 12–82% |
| Within-period response gap between strata | 25 pp | 25 pp |
| Complaint records per 1,000 transactions | 20 | 20 |

Respondent favourable change -33.33 percentage points; baseline eligible-mix-standardized respondent change 0.00 pp. The constructed fixture deliberately changes stratum mix while holding each stratum's respondent favourable rate fixed. This illustrates a potential compositional confounder, not observed customer behaviour.

Test coverage includes cross-tenant and wrong-channel exclusion, wrong role denial, missing cells/dates or CSAT, inconsistency with transaction counts/CSAT, duplicate/future rows, insufficient and zero-response strata, zero exposure, and real-data flags.

Full repository regression/security/browser results for the implementing commit must be read from GitHub Actions; local results above are scoped to the two named modules. Stage 6/G remain unapproved. No change to thresholds, independent pair count or Pillow vulnerability status.

## Next

Prepare a synthetic pilot intake/operational checklist and UI preview with blocked/missing states; verify institutional authorization and privacy configuration in isolation. Plan actual four-week baseline and comparable four-week collection only after explicit field-pilot authorization; require sampling-frame verification, unique transaction-level counts, consent/rights and bias/power assessment. No client data or real field collection yet.
