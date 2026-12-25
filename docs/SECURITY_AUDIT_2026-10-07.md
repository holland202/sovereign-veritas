# Security audit of 2026-10-07: findings, and what is still true on `main`

**On `main` at `980ded9`, 18 of the 23 re-checked findings still occur. Five do not.** The audit's fixes were pushed to a
branch and never merged, and no pull request was opened. This file brings the findings to `main`. **It fixes nothing.**

| | |
|---|---|
| Audit | 24 commits on branch `ccr-cf971d9c-rz8o5l`, `7a03566` to `230f3e4`, 2026-10-07 |
| Re-check | 2026-12-25, `tools/audit_2026_10_07_recheck.py`, predictions registered first in [SECURITY_AUDIT_2026-10-07_RECHECK_PREREG.md](SECURITY_AUDIT_2026-10-07_RECHECK_PREREG.md) (`13ff6b9`) |
| Evidence level | **SELF-TESTED**, in Linux x86_64 containers. Claude did the audit and the re-check. Not independently reproduced; not run on the S25 |
| Source documents | unedited copies in [security_audit_2026-10-07/](security_audit_2026-10-07/README.md); raw results at [`230f3e4`](https://github.com/holland202/sovereign-veritas/tree/230f3e4) |

## What went wrong in the re-check (first)

1. **One prediction was wrong.** A10 was predicted PRESENT. `main` now treats an over-large quality floor as infinity (OVF-1)
   and the verifier no longer crashes.
2. **The first run was faulty in three rows, and is kept** ([main_run1.txt](../results/audit_2026_10_07/main_run1.txt)):
   - A16 used a real memory cap. The container stops Python on exhaustion, so the row measured the container. The
     `MemoryError` is now injected where the log is read, so A16 shows how the error is handled, not when it occurs.
   - A18 failed on an attribute name my script got wrong.
   - A23 read the wrong key in the vectors file.

   The tool was repaired after those results were seen. No prediction was changed.
3. **A19 and A20 are source scans.** The other 21 rows execute an attempt.
4. **Races are widened on purpose.** A11 pauses 0.5 s between read and write. It shows the window exists, not how often it is
   hit.

**Can the tool tell fixed from unfixed?** Run against the audit branch, it matched what that branch claims in 23 of 23 rows:
17 ABSENT, 6 PRESENT ([audit_branch_run1.txt](../results/audit_2026_10_07/audit_branch_run1.txt)).

## Still present on `main` (18)

Severity is the audit's own where it gave one; "—" means it gave none.

### An action runs when it should not, or runs without a record

| ID | Finding | Severity | Observed on `main` | Fix on the branch |
|---|---|---|---|---|
| A01 | A capability revoked in the registry still ALLOWs and executes, because the workflow decides on the object the caller holds | Medium-High | `registry authorized=False; decision=ALLOW; effects=1` | `ca8ba8b` |
| A04 | One `record_id` through two `AnchoredFileLedger` instances on one file runs twice | High | `effects=2` | `c7a9ee8` |
| A05 | An empty `record_id` executes, then cannot be recorded | Medium | `effects=1 records=0` | `c7a9ee8` |
| A17 | A record write that fails after `execute()` leaves an effect with no record. **Already published** (XB-1 X5) | ranked first in the audit's residual risk | `effects=1 records=0` | prototype only (`72b3bd2`), not joined to the workflow |

### A package is accepted, or reads as valid, when it should not

| ID | Finding | Severity | Observed on `main` | Fix on the branch |
|---|---|---|---|---|
| A03 | A package whose own registry snapshot revokes its capability verifies | — | `VERDICT  CONSISTENT` | `ca8ba8b` |
| A07 | The consumer accepts one package twice when its state file is also reached through a symlink | Medium-Low | accepted, accepted | `c7a9ee8` |
| A11 | Processes racing on one consumer state file all accept the package. **Already published** (RP-1) | — | 4 of 4 accept, in 5 of 5 trials | `7a03566`, `7a1f08b` |
| A09 | `1e400` parses to infinity past the NaN/Infinity guard | Low | `VERDICT  CONSISTENT` | `c7a9ee8` |
| A13 | A key listed only under `*` is reported as the named signer | — | `authenticity=SIGNED:alice` | `28391d1` |
| A14 | There is no way to give the verifier a key revocation list; a revoked key still verifies | open | `SIGNED:alice`, while `ssh-keygen -r` refuses it | none |

### Wrong exit code, or a check that is weaker than it looks

| ID | Finding | Severity | Observed on `main` | Fix on the branch |
|---|---|---|---|---|
| A02 | A capability with an authorized parent is always refused through the workflow. Fails closed | — | `capability_parent_requires_registry` | `ca8ba8b` |
| A12 | `build_package` writes packages containing NaN that its own verifier cannot read | — | written, then `COULD NOT LOOK` | `48ab26a` |
| A16 | Running out of memory on a witness log is an uncaught error, exit 1, which in the consumer means "refused" | — | exit 1 (injected fault) | `28391d1` |
| A18 | `python -O` removes the planner's check that a capability still exists. No effect followed in this test | minor | no exception, `effects=0` | `dfcbee1` |
| A19 | `tools/gpu4_probs.py:131` uses the race-prone `tempfile.mktemp` | minor | source scan | `dfcbee1` |
| A21 | The "no vehicle" test would also pass if the library were missing. Its skip hides this | — | `1 passed` with the skip removed | `7045685` |
| A22 | A verifier that forgets the word `high` still passes all frozen Gate vectors | — | `VERDICT  CONFORMS` | 53 supplementary vectors (`1315fbe`) |
| A23 | `ports/go` ALLOWs `required_evidence: "ab"`, which the kernel DEFERs. The contract does not define this input | open | `go=ALLOW, kernel=DEFER` | none |

## No longer present on `main` (5)

| ID | Finding | Closed on `main` by |
|---|---|---|
| A06 | Two racing `release()` calls both succeed | SEC-005 per-key lock |
| A08 | The consumer skips authentication when signature options are incomplete | P-001 W1: all three are required |
| A10 | A quality floor of `10**400` crashes the verifier | OVF-1 |
| A15 | No package size limit | SEC-1 port: 16 MiB. The witness log still has no limit |
| A20 | CI actions pinned by movable tag | all 43 uses are pinned to a full commit SHA |

## Suggested order of fixes (not done here)

1. **A01 with A02 and A03:** pass the registry into the workflow. One branch commit covers all three.
2. **A04 and A05:** small checks before `execute()`.
3. **A07 and A11:** resolve the state path, then lock it.
4. **A09, A12, A13, A16, A18, A19, A21, A22:** small and separate.
5. **A17, A14, A23:** need a design decision first (joining the journal to the workflow, key revocation, a contract rule for
   malformed input).

The branch forked at `709da9e`, and `main` is 208 commits past that point. **Port the fixes one at a time; do not merge the
branch.** `consumer.py`, `verify_package.py`, `idempotency.py` and `workflow.py` changed on both sides.

## The rest of the audit, not re-checked here

| Part | Result, as recorded on the branch | Document |
|---|---|---|
| Threat model | 32 threats, with status and evidence. Verdict: research profile, **not ready for controlled service**, five blockers | [THREAT_MODEL](security_audit_2026-10-07/THREAT_MODEL.md), [PRODUCTION_GAP_ANALYSIS](security_audit_2026-10-07/PRODUCTION_GAP_ANALYSIS.md) |
| EX-1, execution journal prototype | 7 of 8 as registered. X7 REFUTED: fuzzing and review found three journal defects of one kind, fixed in the prototype | [EX1_RESULTS](security_audit_2026-10-07/EX1_RESULTS.md) |
| KL-1 / RE-1, keys and resources | 8 of 8 and 6 of 6 as registered. Rotation or expiry makes genuine old packages fail like forgeries | [KL1_RE1_RESULTS](security_audit_2026-10-07/KL1_RE1_RESULTS.md) |
| HV-1, spoofed evidence (simulation) | 3 of 7 as registered; H2, H3, H5 and H6 REFUTED. The adapter, not the Gate, lets spoofed readings through | [HV1_RESULTS](security_audit_2026-10-07/HV1_RESULTS.md) |
| TVA-1, tests that pass for the wrong reason | 4 of 5 as registered. V5 REFUTED (this is A21) | [TVA1_RESULTS](security_audit_2026-10-07/TVA1_RESULTS.md) |
| SK-1, the `test-vacuity-audit` skill | S2 REFUTED: an agent without the skill found the same defect. No measured value (n = 1 per arm) | [SK1_RESULTS](security_audit_2026-10-07/SK1_RESULTS.md) |
| Differential testing | a Rust port conformed on its first run; 6 disagreements in 3022 cases, all in the Go port | [DIFFERENTIAL_RESULTS](security_audit_2026-10-07/DIFFERENTIAL_RESULTS.md) |
| Supply chain | no runtime dependencies; both scanners fire on planted defects | [SUPPLY_CHAIN](security_audit_2026-10-07/SUPPLY_CHAIN.md) |

The audit calls its 48ab26a review "independent". That reviewer was another Claude agent with a separate context: **same
vendor, not independent judgment**, as [the review itself says](security_audit_2026-10-07/REVIEW_2026-10-07.md).

## The 24 audit commits, oldest first

| Commit | Subject |
|---|---|
| [`7a03566`](https://github.com/holland202/sovereign-veritas/commit/7a03566) | RP-1 fix: lock tools/consumer.py's state-file read-check-write |
| [`48ab26a`](https://github.com/holland202/sovereign-veritas/commit/48ab26a) | build_package refuses NaN/Infinity: the kernel wrote packages its own verifier could not read |
| [`ca8ba8b`](https://github.com/holland202/sovereign-veritas/commit/ca8ba8b) | Custody: a registry revocation now reaches the decision (R1), parents work through the workflow (R2), contradictory capability/registry packages are refused (R3) |
| [`7a1f08b`](https://github.com/holland202/sovereign-veritas/commit/7a1f08b) | consumer.py: OS advisory lock (flock/msvcrt) instead of an O_EXCL lock file (K1, a defect 7a03566 introduced) |
| [`c7a9ee8`](https://github.com/holland202/sovereign-veritas/commit/c7a9ee8) | Fix seven findings of an independent adversarial review of 48ab26a (F2 double effect, F2b effect without record, F5 release race, F4 symlink double-accept, F3 silent auth skip, F6a 1e400, F6b overflow crash) |
| [`1315fbe`](https://github.com/holland202/sovereign-veritas/commit/1315fbe) | Differential testing: blind Rust port, 4-way differential fuzzer, 53 supplementary in-contract vectors |
| [`1fbdced`](https://github.com/holland202/sovereign-veritas/commit/1fbdced) | Add the four .jsonl files 1315fbe silently omitted (*.jsonl is gitignored): the supplement vectors, raw differential records, Rust probes |
| [`9f92326`](https://github.com/holland202/sovereign-veritas/commit/9f92326) | EX-1 REGISTRATION: durable execution journal, scoped effect receipts, crash campaign and state fuzz (X1-X8, I1-I10); nothing built or run |
| [`72b3bd2`](https://github.com/holland202/sovereign-veritas/commit/72b3bd2) | EX-1 results: write-ahead execution journal, scoped effect receipts, crash campaign and state fuzz; X7 REFUTED, three journal defects fixed (7 of 8 as registered) |
| [`b7d072b`](https://github.com/holland202/sovereign-veritas/commit/b7d072b) | STATUS and README: entries for custody (ca8ba8b), K1 (7a1f08b), the review fixes (c7a9ee8), differential testing (1315fbe) and EX-1 |
| [`9e52fa2`](https://github.com/holland202/sovereign-veritas/commit/9e52fa2) | KL-1/RE-1 REGISTRATION: key lifecycle (rotation, expiry, revocation, pattern principals, namespaces, signing time) and resource exhaustion (size, memory, depth, witness log, chain rounds); nothing built or run |
| [`f5c7c19`](https://github.com/holland202/sovereign-veritas/commit/f5c7c19) | Fix both CI failures at b7d072b: JG-2 P1 REFUTED by EX-1's hash sites (code conformed to canonical_json, rule unchanged); F2 test ignored the anchored ledger's POSIX-only convention |
| [`28391d1`](https://github.com/holland202/sovereign-veritas/commit/28391d1) | KL-1/RE-1 results: SIGNED means a key in today's allowed-signers file signed these bytes (8 of 8); no size limit and misreported memory exhaustion (6 of 6); three registered fixes; metamorphic tests |
| [`dfcbee1`](https://github.com/holland202/sovereign-veritas/commit/dfcbee1) | Supply chain: inventory, scanners shown to fire on planted defects, bandit triage; two real findings fixed (planner assert stripped by -O, mktemp race) |
| [`018ecda`](https://github.com/holland202/sovereign-veritas/commit/018ecda) | Threat model, production gap analysis, and a checked claim -> test -> evidence -> independence matrix (30 claims) |
| [`9d3f18a`](https://github.com/holland202/sovereign-veritas/commit/9d3f18a) | TVA-1 REGISTRATION: a dynamic test-vacuity audit (collateral skips, clean-checkout differences, assertion-free and truthiness-only tests); nothing built or run |
| [`df607e1`](https://github.com/holland202/sovereign-veritas/commit/df607e1) | TVA-1 tool: dynamic test-vacuity audit (collateral skips, untracked dependencies, assertion-free and truthiness-only tests); V1-V4 runs |
| [`dd45e0d`](https://github.com/holland202/sovereign-veritas/commit/dd45e0d) | SK-1 REGISTRATION and the candidate project skill test-vacuity-audit (validated with skill-creator's quick_validate); no agent run yet |
| [`72c6fe8`](https://github.com/holland202/sovereign-veritas/commit/72c6fe8) | SK-1 pre-run deviation: the skill no longer names the answer; agents get a history-free copy of the target |
| [`7045685`](https://github.com/holland202/sovereign-veritas/commit/7045685) | TVA-1 results: V1-V4 HELD (K2c and 1315fbe found, planted fixtures reported); V5 REFUTED on SV - a vehicle test passed for the wrong reason, now fixed |
| [`378332a`](https://github.com/holland202/sovereign-veritas/commit/378332a) | HV-1 REGISTRATION: hidden world vs visible evidence; naive, provenance, diverse and split-reason adapters feeding the real Gate under the evidence ladder, common-mode spoofing and an adaptive attacker (H1-H7); nothing built or run |
| [`7e24078`](https://github.com/holland202/sovereign-veritas/commit/7e24078) | HV-1 results: 3 of 7 as registered. H2, H3, H5 REFUTED by one boundary mechanism (spoofed GNSS plus honest odometry error beyond the margin, which my parameters allowed); H6 REFUTED (the Gate's reasons already carry status and quality); H1, H4, H7 held |
| [`3f0a995`](https://github.com/holland202/sovereign-veritas/commit/3f0a995) | HV-1: commit the run records' events.jsonl, which *.jsonl had ignored; the artifact manifests pin them by sha256 |
| [`230f3e4`](https://github.com/holland202/sovereign-veritas/commit/230f3e4) | SK-1 results: S1 held, S2 REFUTED (the agent without the skill also found K2c, with executed evidence); by the registered rule the skill is kept only as a pointer to the tool, and says so. TVA-1 addendum 1: two fail-open verdicts in the audit tool fixed |

## Reproduce

```
python tools/audit_2026_10_07_recheck.py          # on main: exit 1, because A10 differs from its prediction
git worktree add ../sv-audit 230f3e4
python tools/audit_2026_10_07_recheck.py --repo ../sv-audit --audit-branch     # exit 0
```

Needs `pytest`, `ssh-keygen` and `go`, and a Python without `pymavlink`. Raw output of the scored run:
[main_run2.txt](../results/audit_2026_10_07/main_run2.txt).

## Left unrun

- The S25.
- Any re-check by someone other than Claude.
- Whether these findings also apply to other versions of this code.

Provenance: Claude (Anthropic; Opus 5.5 for the audit, Opus 5.6 for this file, the tool and the re-check) → human validation:
not performed → human editing/curation: direction by Chad Holland, 2026-12-25 → human responsibility: Chad Holland. Review
level: direction only.
