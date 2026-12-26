# Production gap analysis — Sovereign Veritas (first written at `dfcbee1`, 2026-10-07; updated 2026-12-25 at `501903a`)

**Verdict: Research profile. Not ready for the Controlled Service profile.** All five blockers of October still stand in the way; one of
them, B4, is half closed (section 2). The open items were re-measured with `python tools/open_items.py`
(`results/report/open_items.txt`). The October wording of every changed row is in Git (`501903a`).
Nothing here makes the project look further along than its evidence: where a property holds only in a prototype, or only
in this container, it says so. Written by Claude (Opus 5.5; update by Opus 5.6), **self-tested**: no outside reviewer has checked this
assessment. Threats are numbered as in `docs/THREAT_MODEL.md`.

## 1. Readiness matrix

| Property | Status | Evidence | Remaining gap |
|---|---|---|---|
| Gate decides per its contract | MEASURED, multi-platform | 4690 vectors (kernel and verifier CONFORM), 4608-case lattice digest identical on S25 and CI, 19 of 19 planted Gate bugs caught, contract rules switched off: 22 of 23 fail a vector | the vectors are generated from the kernel (a regression pin, not an independent oracle); the supplement is a derived oracle |
| Second implementation | REPRODUCED, including one port directed by another person | PR #86 (`ports/python_independent`, written by OpenAI Codex at Putluru Sandeep's direction, from `CONTRACT.md`): 4690 of 4690, re-run here. Same-vendor ports: Rust (two), Go | a conforming port can still fail open off-contract (Go: four input types; Rust C7: one). AMB-1: a program can match all 4690 vectors and still ALLOW 12.35% of recombined inputs it should not |
| Package integrity and closed schema | MEASURED | `verify_package.py` with 29 guards; removing any one makes a test fail (CI, `b200eb0`: `results/report/ci_red_team_b200eb0.txt`) | unbound fields are pinned, not closed (T6) |
| Authenticity | MEASURED, narrow | KL-1 8 of 8; KL-P5 fixed | no revocation, no signing time, no release or root key (T9, T10) |
| Freshness | MEASURED (order only) | witness and consumer tests | unsigned log, no clock, first use |
| Relying-party consumer | MEASURED | RP-1, K1, F3, F4 fixes; metamorphic replay | first use; stdlib JSON parse with no size cap (T4) |
| Execution boundary (`EvidenceWorkflow`, default) | **NOT SUPPORTED** for at-most-once without keys, or for a record after a crash | XB-1 X4/X5 open; EX-1 X3 baseline: an effect with no record in 2 of 2 crash cases. While the process runs: closed (NR-1) | choose a default: the journal or a first ledger record |
| Execution boundary (`EvidenceWorkflow` with a journal, 2026-12-26) | MEASURED, self-tested | X9: 15 of 16 as registered; 0 of 400 trials with an unrecorded effect; 68 of 68 fault cases; 32 of 32 mutants killed | optional; no outside review; never run on the S25; no power loss |
| Execution boundary (EX-1 prototype) | MEASURED, self-tested | crash campaign 22 of 22 with effects ≤ 1; fuzz 0 violations in 2000; 196 tests; 73 of 74 mutants killed, the last shown equivalent | used by the workflow only when asked (X9); a same-vendor blind review and a second look found 19 defects, 4 still open or limits (`docs/EX1_RESULTS.md`, addendum 2); actors declared; chain unkeyed and without an outside anchor; never run on the S25 |
| Effect truth | MODEL_DEPENDENT | receipts attest the executor's claim; EO-2: a receipt catches 2 of 7 attacks, a bound read-back of the target 6 of 7 after Amendment 1 | the observer is opt-in, tested on a file-backed stand-in, and misses a compromised observer |
| Custody (revocation reaches the decision) | MEASURED | R1–R3 | only when a registry is passed |
| Runtime evidence states | MEASURED, open defect | `evidence_states` | DEFAULTED counted healthy (T23) |
| Resource bounds | MEASURED, partly fixed | packages over 16 MiB are refused; MemoryError → COULD NOT LOOK; depth early exit | the witness log has no size limit (T4) |
| Cross-platform | MEASURED in CI | Linux, macOS, Windows × 3.10/3.12/3.14 | the anchored ledger is POSIX-only; no Windows desktop run; S25 runs are older than this week's changes |
| Supply chain | MEASURED in part | no runtime dependencies; 43 of 43 CI action references are commit ids; scanners fire on planted defects | the test dependency `pytest>=7` is not pinned (T25) |
| Vehicle use | MODEL_DEPENDENT (simulation) | V11 spoof: 61 m outside the fence; V12/V14 models | not for GNSS-contested use; no hardware |
| Independent reproduction | NOT ESTABLISHED for the October and December work of this branch | Amos Tipton's bounded reproductions of two earlier commits; FactNotebook and Daria Lepikhina's source-level reviews of XB-1/X5 (STATUS) | nobody outside has run EX-1, KL-1, RE-1, HV-1 or the custody fixes |

## 2. Production blockers (each must be closed before the Controlled Service profile)

1. **B1, T18: effect without record in the path users run.** X9 was run on 2026-12-26: with `journal=...` no tested crash leaves one, and a cheaper
   method (a first ledger record) does as well. Neither is the default, so the blocker stays open until one is chosen and reviewed.
2. **B2, T23: DEFAULTED values count as healthy.** A package made with defaults can ALLOW on values nobody declared.
3. **B3, T9/T10: no key lifecycle.** A compromised key cannot be revoked without making every genuine old package fail the
   same way a forgery does. Revocation-list support plus a witness clock or signed checkpoints.
4. **B4, T4: input size.** Half closed: packages over 16 MiB are refused (SEC-1 port). A witness log of any size is still read whole.
5. **B5: no independent review or reproduction of the execution boundary, KL-1, RE-1 or the custody fixes.** All of it is
   self-tested. Same-vendor agents provide separation of context, not independence.

Also needed for High-Assurance, though not for Controlled Service:
- a keyed or witnessed journal (T21);
- authenticated observers (T30);
- an anchor that whoever can write both the journal and the ledger cannot reach (what is left of T35);
- receipts bound to the executor that was asked (T36);
- sv.gate/1 rule 0 for out-of-contract input (T29);
- device validation on the target hardware;
- an outside red team.

## 3. Deployment profiles

| Profile | Meant for | Entry criteria | Met? |
|---|---|---|---|
| **Research** | the author and reviewers on their own machines; no real effects | fail-closed Gate under contract; honest labels; failures kept; CI green | **yes**, provided the red-team job is green at the head (it was red at `b7d072b`; both causes are fixed in `f5c7c19`; the test matrix is green at `28391d1`) |
| **Controlled Service** | one operator, real but reversible effects, a human reconciles every uncertain outcome | B1–B5 closed; runbook for EFFECT_UNCONFIRMED; size cap; key rotation drill rehearsed; S25 re-validated at the deployed commit | **no**: B1–B5 open |
| **High-Assurance Candidate** | irreversible or safety-relevant effects | Controlled Service, plus keyed journal, authenticated observers, independent implementation **by another party**, outside red team, hardware fault testing, signed releases with a root key | **no** |

## 4. Readiness gates

| Gate | Criterion | State |
|---|---|---|
| G1 | every registered prediction has a result, and refutations are kept | met for EX-1 (X7 REFUTED kept), KL-1, RE-1, JG-2 Record 2 |
| G2 | every test can fail (mutants or planted defects) | met for the verifier (29 guards), the Gate (19 planted bugs, 22 of 23 rules), EX-1 (73 of 74 + 1 equivalent), KL-1 and RE-1 (sabotage), supply-chain scanners (planted). **Not** measured for the whole suite |
| G3 | CI green on every platform at the head | see the table in `docs/FINAL_REPORT.md`, section 21. On 2026-12-25 it turned out that the `eo1` job had been red from `b7d072b` to `230f3e4` while this branch's records said CI passed: only one workflow had been looked at |
| G4 | no open High in the threat model | **not met**: T18, T23, T10, T35 |
| G5 | independent reproduction of the safety-relevant claims | **not met** |
| G6 | the deployment target validated at the deployed commit | **not met**: no S25 run of this branch. EX-1's first version needed hard links, which Android is reported to deny to apps; that is fixed but not confirmed on the phone |

## 5. Definition of done (for any change to the execution or evidence path)

- [ ] Registered before building (committed **and pushed**), with a refutation criterion per prediction.
- [ ] An anti-vacuity control per instrument (sabotage or planted defect) that is shown to fail.
- [ ] Failures first in the results; refutations and instrument defects kept with their raw output.
- [ ] Numbers in prose copied from output files.
- [ ] Mutation check of the new tests; every survivor explained or killed.
- [ ] Full suite, the vacuity scan, and the contract check run locally; CI green on every platform at the pushed head.
- [ ] The threat model and this matrix updated; STATUS entry; no README claim stronger than its evidence.
- [ ] Provenance stated (model, human review level actually performed).

## 6. The independent verification gap (deliverable L)

Everything this week (custody, K1, review fixes, differential testing, EX-1, KL-1, RE-1, supply chain) was:
- designed, built, run and judged by one model;
- reviewed only by same-vendor agents with a fresh context (the 48ab26a review; the EX-1 blind review, 2026-10-07, acted on 2026-12-25);
- not reproduced by a person.

The cheapest real independence available:
1. Chad Holland runs `tools/ex1_campaign.py`, `tools/kl1_probe.py` and the test suite on the S25 at the pushed head.
2. An outside reviewer (one of the people credited in STATUS) attacks `execution.py` with the threat model as a map.
3. A second fuzzer for the journal, written by someone who has not read `tools/ex1_fuzz.py`.

## 7. Contradictions found in the documentation (reported, not edited: escalation rule)

*(Resolved on `main` before the merge of 2026-12-25: the README row now names the one bounded outside reproduction. The entry is kept.)*
1. **README "What has been measured" ends with `Reproduction by anyone else | none yet`.** The same table cites an
   outside reproduction (Amos Tipton's, in the damaged-copies row), and `STATUS.md` lists his two bounded reproductions
   under CREDITED reproductions. Both cannot stand as written. Which wording is right is the owner's call. My reading:
   "bounded reproduction of earlier commits by one person, not of this week's work".
*(Resolved 2026-12-25: the row now says 29 of 29, from the CI log kept in `results/report/ci_red_team_b200eb0.txt`. The entry is kept.)*
2. **README `Verifier guards switched off one at a time | 27 of 27`** predates the 28th guard (`capability_matches_registry`,
   `ca8ba8b`). CI's verifier-mutants step passed at `b7d072b`, but I have not copied its count into the README, because the
   rule is that numbers come from output I quote.
