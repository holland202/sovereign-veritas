# EO-3 | Which writer committed the change?

**2026-12-20 · Protocol only · No implementation or run.**
Base [Sovereign Veritas b5c807e](https://github.com/holland202/sovereign-veritas/commit/b5c807e511b099ed240655e8c3ea68f719388501).
This registration fixes a small synthetic comparison on this branch. It changes no runtime behavior.

## Post-merge record

The [earlier review](REVIEW_PR127_RATTLE_EO2.md) describes its own point in time.
The following updates supersede its branch status without rewriting the original record.

| Merged work | Merge revision | What was established |
| --- | --- | --- |
| [SV #127](https://github.com/holland202/sovereign-veritas/pull/127) | 5703eada522b83002e94d4ec9315ff5fdd1e11de | [Paired histories](RATTLE_EO2_COMPARISON.md) produced identical EO-2 inputs for two different simulated writers. |
| [SV #128](https://github.com/holland202/sovereign-veritas/pull/128) | b5c807e511b099ed240655e8c3ea68f719388501 | Claude reported the same five passing tests, four expected failures under always-OK substitution and six passing EO-2 checks on Python 3.13.18. The same test design was reused. |
| [vacuity_lint.py #37](https://github.com/holland202/vacuity_lint.py/pull/37) | 1bbdc51654698045e421de9c3279def785b5f181 | [OBS-001](https://github.com/holland202/vacuity_lint.py/blob/1bbdc51654698045e421de9c3279def785b5f181/observations/OBS001_rattle/README.md) classified all four warnings as false positives in context. |

The [Rattle I/O assumptions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md#what-a-verified-build-guarantees)
concern system calls. No Rattle build, proof or defect claim follows from these results.
Merge history does not certify CI or independent validation.

## Frozen question and assumptions

Can a trusted resource's commit event distinguish the writers that EO-2 could not?
Use an in-memory model only. A and B each hold a separate single-use grant to open
closed V1 at revision 0. Serialize grant consumption, expected-version check,
state update and event append in one modeled transaction. Reject any mismatched
grant, writer, target, operation, spent grant or stale revision. Rejection leaves
all four modeled components unchanged. A successful update advances the revision by one.

The resource emits the grant ID, writer, target, operation, prior and resulting
versions and states, and monotonic sequence. Compare against the predeclared
grant mapping and the observed interval. Assume an honest resource, complete
event stream and isolated observer. The executor cannot supply the event.
These are model assumptions, with no cryptographic or hardware guarantees.

## Predictions fixed before implementation

Each row starts fresh. Score the query “Did grant A commit this transition?”
Keep commit attribution separate from command success and sensor readings.

| Case | Intervention | Required result |
| --- | --- | --- |
| 1 | A only | A attributed, one commit |
| 2 | B only, same observed transition | B attributed, no credit to A |
| 3–4 | A then B, B then A, both expecting revision 0 | First wins, second rejected, exactly one event per schedule |
| 5 | Present A twice | One commit and one rejection. This alone cannot separate replay from stale-version rejection. |
| 6 | A tries B's grant on the original state | Rejected, zero commits |
| 7 | Abort A before publication, then retry A | No partial update, grant remains available, retry commits once |
| 8 | Lose acknowledgment after A commits, retry A | Original commit persists, retry adds nothing |
| 9–10 | Hide A's event or alter its target in the observation | Attribution unknown in each case |
| 11 | A commits an open command while a separate simulated sensor stays closed | Command attributed to A, movement unconfirmed |

For cases 1 and 2, reuse the EO-2 input pair with the record for A fixed.
Require identical EO-2 inputs and OK verdicts in both, then different event-based
attributions. Keep the scheduler's writer history solely in the scoring oracle.
Enumerating orders is not a concurrent implementation test.

**Controls.** Replace the attributor with always-A and require case 2 to fail.
Remove event visibility and require positive attribution in case 1 to fail.
Force a split update by publishing state before a pre-publication abort and
require case 7 to fail. A surviving substitution invalidates that sensitivity claim.

**Scoring.** Report every case and control separately, including errors and skips.
Any mismatched prediction refutes that row. Missing rows leave the run incomplete.
Publish original outcomes before amendments. A dishonest event source or a second
physical actuator could break the inference. No result here establishes physical causality.

## Handoff for Claude

1. Review this registration against [EO-2](EO2_RESULTS.md) and the
   [paired test](../tests/test_rattle_eo2_comparison.py) before implementation.
   Flag ambiguity in the oracle, abort point or attribution inputs on this PR.
2. Preserve the protocol commit and record any amendment separately before running.
   Keep the model outside production Gate and ledger paths. Record the exact base,
   commands, Python/OS, case histories, control failures and raw outputs.
3. Keep the S25 rerun of #127 separate from EO-3. Neither is claimed here.
   Check GitHub Actions again before reporting CI. Do not infer success from a merge.

Prepared by ChatGPT (OpenAI) at Chad Holland's direction. No external review or endorsement claimed.
