# STATUS — Verified vs. Unverified

> **ACTIVE DEVELOPMENT RESUMED (2026-10-22).** The maintenance-only period that began with `v0.2.0` has ended
> by owner decision. Release `v0.2.0` (annotated tag on `ecd4de9`) remains **NOT PRODUCTION-READY** and
> **NOT INDEPENDENTLY SECURITY-VALIDATED**. In scope: security reports, correctness fixes, tests, documentation,
> independent review, and feature proposals opened as issues (the owner decides what is accepted). All findings,
> negative results and known limits stay published: see [STATUS.md](STATUS.md) and
> [docs/RELEASE_NOTES_v0.2.0.md](docs/RELEASE_NOTES_v0.2.0.md).
> Cross-platform legs on the release revision `ecd4de9`: all 6 PASS, including s390x big-endian and ppc64le under QEMU emulation (not IBM hardware), run after the tag (xplat run `37990718927`, attempt 3).
> Issues and breaks are still welcome; the owner will answer them.
> **Maintenance release v0.2.1: tagged 2026-10-30.** It fixes SV-ATTACK-001 Q1/Q3 (self-tested, **not independently reviewed**). The independent review the tag waited for from 2026-10-16 did not take place; the release was made without it so that the latest release is no longer one affected by Q1/Q3. See [docs/RELEASE_NOTES_v0.2.1.md](docs/RELEASE_NOTES_v0.2.1.md).
> **Note, 2026-12-25: that tag is not on GitHub.** `git ls-remote --tags` lists `v0.2.0` and one archive tag, and there is no `v0.2.1`. Until it is pushed, use `main`: the newest published tag, `v0.2.0`, still has Q1 and Q3.

### Status record — maintenance-only period ended (2026-10-22)

Chad Holland ended the maintenance-only period on 2026-10-22. The notice it replaces at the top of this file
and of README.md, preserved verbatim:

> **MAINTENANCE-ONLY (from v0.2.0).** Active development of this repository has ended. Release `v0.2.0`
> (annotated tag on `ecd4de9`) is **NOT PRODUCTION-READY** and **NOT INDEPENDENTLY SECURITY-VALIDATED**.
> From here: security reports and correctness fixes only; no new features. All findings, negative results and
> known limits stay published: see [STATUS.md](STATUS.md) and [docs/RELEASE_NOTES_v0.2.0.md](docs/RELEASE_NOTES_v0.2.0.md).

Unchanged by this update: release `v0.2.0` and its limits, every finding and negative result below, and the
historical registrations that describe the repository as maintenance-only at the time they were written
(`docs/SV_ATTACK_001_PREREG.md`, `docs/SV_FIX_001_PREREG.md`). Those are records and stay as written.

Provenance: Claude (Anthropic, Opus 5.5) drafted this wording → human validation: not performed → human
editing/curation: direction by Chad Holland → human responsibility: Chad Holland. Review level: direction only.

---

## 2026-12-26: an action could choose to leave no record; the journal is joined to the workflow; three follow-ups on this branch

- **NR-1: whoever proposed an action could make it run and leave no record,** without any crash. One lone surrogate in its parameters, or one particular
  nesting depth, was enough. Confirmed on the published `v0.2.0` and on `main` at `881f4f9`. The record is now prepared before the effect, and
  a run whose record cannot be written is refused. Also closed: Ctrl-C in the executor, a failing `complete()`, a changed working directory, and one failed
  ledger write that made every later record unreadable. 0 violations in 4,000 generated runs; the old code gives 1,195. [docs/NR1_RESULTS.md](docs/NR1_RESULTS.md)
- **NR-1, Amendment 3: the anchored ledger covered up the loss it was built to reveal.** If its file was deleted or cut back while a process had it open, the next write
  was accepted and the anchor rewritten to match. `v0.2.0` and `main` do this too. Now every later run is refused before its effect.
- **X9 (15 of 16 as registered): `EvidenceWorkflow(journal=...)`,** optional. With it, 0 of 2 crash cases and 0 of 400 random trials leave an effect without
  a record; without it, still 2 of 2. X10, asked through the workflow: 11 of 11 cut-back journals are refused. **A cheaper method, a first ledger record, answers
  the main question as well.** Which one becomes the default, if any, is the owner's decision. [docs/X9_RESULTS.md](docs/X9_RESULTS.md)
- **SQ-2 (18 of 18): the reservation store's open findings from SQ-1 are fixed:** a COMPLETED key stays completed, a move creates no entry, and claims are synced to
  disk. A caller without the token can still free a held key, now visibly. [docs/SQ2_RESULTS.md](docs/SQ2_RESULTS.md)
- **Open:** two ways to a false `SUCCEEDED` (an `async` executor; a caller who puts the field into a refused run's metadata), and everything that needs the phone or
  a power cut.
- Self-tested, container only, **NOT VALIDATED on the S25**, no outside review. The older entries below are unchanged.

## SQ-1 (2026-12-25): the keyed file path is at-most-once, not exactly-once, and a completed key can be reopened

- 400 random retry sequences with real process deaths: a stable key with the file store gave 0 double effects, but 130
  intents never ran and 160 of 270 effects have no evidence record. No key, a fresh key per attempt, or the memory store
  all doubled.
- **Open:** `complete()` then `unknown()` reopens a COMPLETED key, and a release then allows a second effect. Needs direct
  store access; not reached through `EvidenceWorkflow`. **Open:** `reserve()` never syncs its directory; it survived on an
  ext4 image, other filesystems untested. Nothing was fixed.
- The first harness could not see a software bug disguised as a retry (17 of 17 with one planted). Fixed and rerun: no
  such bug was present, and the result is the same on `22d5b5b`.
- Self-tested, container only, not run on the S25. [docs/SQ1_RESULTS.md](docs/SQ1_RESULTS.md)

## SV-ATTACK-001 Q1/Q3 — fixed in current `main` within tested scope; vulnerable in tagged `v0.2.0`

> **Revision-specific status (2026-10-12):** PR #71 merged targeted fixes F1/F2 into `main` at
> `fff4f68`. The original tagged `v0.2.0` release (`ecd4de9`) predates those fixes and retains the
> demonstrated Q1/Q3 behavior. No amended `v0.2.0` release is claimed here.
>
> **Bounded fixes:** SV-FIX-001 F1 executes a separate action reconstructed from the frozen decision record;
> F2 makes `verify_package.py` compare recorded `commands_sent` with authorized parameters. Registered
> verification reported F1 PASS and F2 PASS in one x86-64 container execution (not S25), written and tested
> by the same author; **not independently validated**. See [docs/SV_FIX_001_RESULTS.md](docs/SV_FIX_001_RESULTS.md).
> These mechanisms do **not** establish complete execution-time authorization, real-world effect observation,
> malicious-executor resistance, or production readiness.
>
> The original attack findings below remain intact as historical observations at the vulnerable revision
> (PR #70, `36b324a`; evidence `results/sv_attack_001/`). This section does not reclassify other open
> authorization, crash/replay, or evidence-boundary findings as fixed.

- **SV-ATTACK-001 Q1 (2026-10-09): an ALLOW covers parameters changed after the decision.** `EvidenceWorkflow.run()`
  decides on a copy of the action's parameters (`workflow.py` L188), but executes the caller's original,
  mutable `ActionProposal` (L253). A change between the two runs unauthorized parameters, while the ledger
  records the authorized ones. Reproduced in the kernel and on `FakeVehicle` (a `goto` 500 m north, outside
  the fence) by a deterministic hook standing in for a concurrent writer. This shows the window exists, not
  how often it is hit. Container only; not run on the S25. See [docs/SV_ATTACK_001_RESULTS.md](docs/SV_ATTACK_001_RESULTS.md).
  Motivated by John Rodriguez's external-review concern about gate manipulation. The attack design is not
  his, and he has not reviewed it.
- **SV-ATTACK-001 Q3 (2026-10-09): `verify_package.py` does not compare `commands_sent` with the authorized
  parameters.** The package from the run above verifies `CONSISTENT` (exit 0). Separate component, separate
  finding.
- Replay of an earlier approval for a modified action was refused in both forms tested (Q2 PASS).

---

## CREDITED breaks

- **Davorin Popović** — AI-assisted private review/report (2026-10-02) identifying that `execute()` runs before
  the record is written (`evidence_sink.record()`) in `EvidenceWorkflow.run()` at `386716a`, with a reported
  counting-executor probe he stated he had not independently reproduced at that point. His report prompted
  XB-1. (Wording per his review, 2026-10-06.)
  This project pre-registered the cases and reproduced the behaviour (a repeated `record_id` gives 2
  external effects, 1 ledger record), merged as PR #7 (`ae6437a`). Credit is for the report and the
  probe idea; the reproduction, results and any fix are this project's, and he has not reviewed or
  endorsed them. Fix for sequential repeats only: PR #8, merged 2026-10-02 (`73de3f7`); the race and effect-without-record cases remain open. See
  [docs/EXECUTION_BOUNDARY_RESULTS.md](docs/EXECUTION_BOUNDARY_RESULTS.md).
- **Nicholas Kouns** (@nicholaskouns-create) — [issue #5](https://github.com/holland202/sovereign-veritas/issues/5)
  (2026-09-28): two unpublished implementation defects at `8f098e8`.
  (1) `vehicle_check` fail-opened on NaN / Infinity (IEEE comparisons never fired; Gate
  replayed ALLOW; verifier CONSISTENT). (2) `consumer.py` accepted a non-canonical witness
  prefix (`0001\t…` after anchoring `1 …`) because the anchor hashed the *parsed* pairs, not
  the exact entry-line bytes. Fixed in `2902a2c`. Evidence under `evidence/attacks/issue-005/`;
  registration and results in [docs/ISSUE_5_RESPONSE.md](docs/ISSUE_5_RESPONSE.md).
  Public reconstruction of the break and the revision: https://spring-palm-cedar-willow.grok.me/
  ("Threefold"). Signature against the published key still refused the poisoned file.
- **Nicholas Kouns** (@nicholaskouns-create) — [issue #4](https://github.com/holland202/sovereign-veritas/issues/4)
  (2026-09-26): eleven accepted breaks of treating sv.gate/0 as a verifier of reality and a gate
  on action. B4 and B11 fixed; the rest assigned to sv.gate/1. See [docs/ISSUE_4_RESPONSE.md](docs/ISSUE_4_RESPONSE.md).

---

## CREDITED reproductions

- **Amos Tipton**, Founder & Chief Architect of HYBRID WAYSS, with AI assistance using OpenAI tools — two
  reproduction bundles (2026-10-04) at `d37779c` and `2c825b8`, stored unedited under
  [docs/external/](docs/external/amos-tipton_2026-10-04_reproduction_README.md) with his permission. Recorded
  hashes and results matched this repository. He identified that the published truncation figure used a package
  unavailable in the repository at the time, and that the corruption tool exercised ordinary JSON parsing and
  direct verification rather than the hardened parser and signature/witness path. The run also found that two
  published packages took an action under ALLOW with DEFAULTED inputs, and confirmed, with no skipped tests, the
  PR #35 fix to `verifier_mutants.py`. These were bounded reproduction runs against the referenced
  implementation: **not an endorsement, not a certification, not an independent implementation and not
  comprehensive validation.**

---

## VERIFIED — automated tests

**Latest (2026-12-25): a research report in 23 sections, with every chart drawn from committed result files** ([docs/FINAL_REPORT.md](docs/FINAL_REPORT.md); `tools/report_figures.py`, `tests/test_report_figures.py`). It makes no new security claim. Self-tested, in a container, **NOT VALIDATED on the S25**.
- Tests keep the charts equal to the result files, the state diagram equal to `execution.TRANSITIONS`, and the claim ledger equal to `docs/claims.json`.
- **A published command was broken.** Following the reproduction steps in a fresh clone showed that `tools/package_recovery_sim.py` had answered COULD NOT LOOK for the S25 package since 2026-10-09, when the verifier began to require `--legacy` for `sv.package/0`. It now takes `--legacy`, with a test that failed first. The result is unchanged: 0 of 17157 truncations and 0 of 200 bit flips accepted.
- **The tag `v0.2.1` does not exist on GitHub,** although this file and the README say it was made on 2026-10-30. A dated note now stands beside both statements. Creating the tag is the owner's step.
- **Correction, later the same day:** the report's first version left out two outside people whose findings were reproduced and fixed, Nicholas Kouns (issues #4 and #5) and James Greenwood (JG-1), and said that no independent review of the execution code existed. That holds for the EX-1 journal only.
- **"4 fail-open" understated the differential result.** In 6 further cases an ALLOW stands beside an implementation that raises or refuses the input (`docs/DIFFERENTIAL_RESULTS.md`, note).
- Measured for the report: 405 of 796 one-field rewrites of an unsigned S25 package still verify, and 0 of 796 with the signature required (`results/report/measurements.json`).

**Earlier (2026-12-25, EX-1 addendum 2): a blind review and a second look found 19 more defects in the execution prototype; 13 are fixed, 2 in part, 4 stay open or are limits** ([docs/EX1_RESULTS.md](docs/EX1_RESULTS.md), addendum 2; `3de5715`, `501903a`). Self-tested, in a container, **NOT VALIDATED on the S25**.
- Two were serious. The command could change after it was authorized (N1: authorized 100, executed 999999, journal valid). `receipts.py` ran `ssh-keygen` from a relative `PATH` entry (N2). Both had already been fixed in another file that did the same job.
- As first written, the prototype could not have reserved anything on the phone: it needed hard links, which Android is reported to deny to apps (N3).
- Invariant I10 is false as registered: removing a journal's last events is not detected, and the intent then runs again (F4, OPEN).
- Three of eleven predictions did not hold on their first run. Two were errors in the fuzzer's model; the third was seven surviving mutants.
- 58 of the 72 tests committed before the fix failed on the old code. Final: 196 tests, 73 of 74 mutants killed and the last shown equivalent.
- Blockers re-measured with `python tools/open_items.py`: B1, B2 and B3 are open, B4 is half closed. The threat model, the gap analysis and the claim ledger are updated.
- **Correction:** this branch reported CI as passing while the `eo1` job was red (`b7d072b` to `230f3e4`). Only the `tests` workflow had been looked at.

**Earlier (2026-12-25): this branch (`ccr-cf971d9c-rz8o5l`) merged with `main` at `980ded9`.** The two had split at `709da9e`
(2026-10-06): 252 commits on `main`, 25 here. Self-tested, not independently reviewed. Nothing from either side was dropped:
entries dated 2026-10-07 below are this branch's, written against `709da9e`.
- **Same port, twice.** Both sides had written a Rust port in `ports/rust`. `main`'s C7 port stays there; this branch's blind
  port, written from CONTRACT.md alone, is now `ports/rust_blind`. Both reproduce the contract digest.
- **Same race, fixed twice.** `FileReservations`: `main`'s per-key lock (SEC-005) replaces this branch's directory lock (F5).
  This branch's F5 regression test passes with it.
- **Two defects only the merge showed.** P-001 gave the consumer its own `authenticity=SIGNED:<identity>` line, which again
  hid a `*` principal (KL-P5 had fixed that in the verifier only). And a missing state directory made the consumer exit 1,
  the code for REFUSED, instead of COULD NOT LOOK. Both fixed, with tests that fail without the fix.
- **A CI failure this branch had missed.** The `eo1` job was red from `b7d072b` to `230f3e4` while the session reported CI as
  passing: it had looked at the `tests` workflow only. Cause and fix: deviation 5 in [docs/EO1_RESULTS.md](docs/EO1_RESULTS.md).
- **A number this branch had reported wrongly.** The differential tool filed a case as "outside the contract" as soon as one
  implementation declined to decide, and so hid contradictions among the others. The 2026-10-07 run found 12 disagreements (4
  fail-open), not 6 (2). On the merged tree, with six implementations that all pass the 4690 vectors: 10 (4 fail-open: Go on
  all four, `ports/rust` on one). [docs/DIFFERENTIAL_RESULTS.md](docs/DIFFERENTIAL_RESULTS.md), Record 3.
- **README statements that were out of date, superseded:** "No second, independent implementation exists yet" (untrue since
  PR #86, 2026-10-24), "Reproduction by anyone else | none yet" (untrue since Amos Tipton's bundles, 2026-10-04) and "The
  project is maintenance-only" (untrue since 2026-10-22).
- **Tests changed because the behaviour changed on `main`:** the consumer tests now use signed `sv.package/1` packages (P-001
  refuses the rest), and an unrepresentable quality floor is now judged (printed as `inf`, OVF-1) instead of COULD NOT LOOK.

**Earlier (2026-10-09): P-001 close-out, v0.2.0. EXPERIMENTAL — NOT PRODUCTION-READY, NOT INDEPENDENTLY SECURITY-VALIDATED.**
- **W1:** `tools/consumer.py accept` requires `--signature --allowed-signers --identity` and accepts only signed `sv.package/1`.
- **W2:** new packages carry `contract: {id: "sv.gate/0", conformance_digest}`. The verifier checks it against its own pinned `TRUSTED_CONTRACTS`. Legacy `sv.package/0` stays byte-identical and can be inspected with `--legacy` (`CONTRACT LEGACY_UNBOUND`).
- **A08:** the state file is written atomically. That is atomic replacement, not power-loss durability.
- **Gate decisions are unchanged:** 4,690 vectors, digest `44823d0f…0628`.

Evidence and test results:
- Frozen acceptance: `coordination/p001/ACCEPTANCE.md` @ `1c16e66`.
- [docs/P001_ACCEPTANCE_REPORT.md](docs/P001_ACCEPTANCE_REPORT.md): A01–A08 and B01–B08 PASS, three planted mutants killed (C06).
- [docs/RELEASE_NOTES_v0.2.0.md](docs/RELEASE_NOTES_v0.2.0.md).

Negative findings merged with this release, kept as findings:
- **PV-1 (#54):** a DEFAULTED→OPERATOR relabel verifies, and verifies SIGNED when signed. No field names a declarer.
- **AMB-1 (#55):** impostor gates reproduce all 4,690 vectors; the worst gives a false ALLOW on 1,235 of 10,000 inputs. The 800 extra vectors are not adopted.

Also merged: **VK-1 (#61)**, a hardware negative outside the kernel (`tools/accel/vk1/`). llama.cpp Vulkan on the Adreno 830 gives wrong output, and correct Vulkan inference is NOT DEMONSTRATED. Its perplexity cells are void because their control failed. The raw device results are committed and re-derive the pinned digest.

Still open:
- **W3:** an all-DEFAULTED package still gets ALLOW.
- XB-1 X4/X5, EO-1, concurrent consumers and first use.

Self-tested by Claude (Opus 5.5) under Chad Holland's direction. Chad reviewed the outcome summary, not every line. Container and GitHub CI only. S25: NOT VALIDATED for this release.

**Earlier (2026-10-07, KL-1 / RE-1): what SIGNED means as keys change, and what large inputs cost; three fixes** ([docs/KL1_RE1_RESULTS.md](docs/KL1_RE1_RESULTS.md); registration `9e52fa2`, pushed before any probe existed). KL-1, 8 of 8 as registered:
- a genuine package signed by a rotated-out or expired key fails exactly as a forgery does (exit 1);
- the verifier never reads a revocation list (a revoked key still verifies SIGNED);
- SSH signatures carry no signing time;
- **a `*` principal line made an attacker's package verify as `authenticity=SIGNED:holland202`.** The verdict now names the pattern: `SIGNED:holland202[pattern:*]`. A first version of that fix used `ssh-keygen -Y find-principals`, which ignores namespaces; the fix now verifies each allowed-signers line alone.

RE-1, 6 of 6 as registered:
- no input size limit: a 100 MB package verified CONSISTENT at a 401 MB peak;
- memory exhaustion exited 1, which is "a check failed" in the verifier and REFUSED in the consumer. It is now COULD NOT LOOK, exit 2;
- the depth check scanned 50 MB before refusing. It now stops at the limit.

A default size cap, revocation lists and witness-clock binding are EXPERIMENT FIRST. Self-tested; container only; S25 NOT VALIDATED.

**Earlier (2026-10-07): two CI failures at `b7d072b`, both caused by this branch's code, both fixed.**
1. JG-2 P1 was **REFUTED** by EX-1's three hash sites, which used a local copy of canonical JSON. The code now hashes `canonical_json(...)`: identical bytes on 20000 random finite values, NaN still refused. The rule is unchanged ([docs/JG2_PREREG.md](docs/JG2_PREREG.md), Record 2).
2. On `windows-latest`, the F2 regression test from `c7a9ee8` ignored the anchored ledger's POSIX-only convention. Checking why showed a pre-existing Windows defect: at `48ab26a`, without `fcntl`, the workflow executed and the ledger refused afterwards, leaving an effect with no record. Since `c7a9ee8` the refusal comes before the effect. A new test pins that order on every platform.

All 105 EX-1 tests passed on Windows (3.10, 3.12, 3.14): the first Windows run of `execution.py`. The red-team job stopped at JG-2, so the EX-1 CI steps had not yet run in CI.

**Earlier (2026-10-07, EX-1): a write-ahead execution journal and scoped effect receipts; X7 REFUTED in the registered run; three journal defects of one kind fixed** ([docs/EX1_RESULTS.md](docs/EX1_RESULTS.md), registration `9f92326`). New prototype, beside the workflow: `sovereign_veritas/execution.py` (one hash-chained journal per intent; DISPATCHED is written and fsynced before the executor is called; recovery never dispatches again an intent that reached DISPATCHED) and `receipts.py` (`sv.effect-receipt/1`, ssh-signed under the namespace `sv-effect-receipt`). 7 of 8 as registered. Crash campaign, 22 cases: every one ≤ 1 effect and never a state that denies an effect. The baseline `EvidenceWorkflow` leaves an effect with no record in 2 of 2 cases (X3). X8: 4 of 22 faulted intents end EFFECT_UNCONFIRMED with no effect (the liveness cost). **X7 REFUTED:** the registered fuzz run found RECONCILED_NO_EFFECT accepted from any caller after an effect. Fixing it exposed more defects of one kind: the journal trusted its caller to supply a transition's evidence. Each was reachable only through a caller other than the coordinator:
- receipt-less EFFECT_ATTESTED (fuzz);
- a dispatch bound to another command, a reused attempt id, and AUTHORIZED with no decision (proofs of concept);
- a receipt-less acknowledgement that crashed recovery (found by reading the code after the registered generator printed 0 violations, then by an exploratory run).

The journal now checks each transition's evidence itself (`_admit`), on write and on read. Four instrument defects are kept and corrected. `tests/test_execution.py` has 105 cases; `tools/ex1_test_mutants.py` kills 23 of 24 mutants, and the survivor is equivalent, with a killed witness. **Unchanged: `EvidenceWorkflow`, the path users run, still has the gap X3 measures**; joining the two is X9, registered and unrun. A receipt proves who claimed an effect, not that it happened. World claims name an actor that is declared, not authenticated. The chain is unkeyed. Self-tested, no independent review of EX-1. Container only; S25 and Windows NOT VALIDATED. Full suite: 611 passed, 1 skipped.

**Earlier (2026-10-07): differential testing of four sv.gate/0 implementations** ([docs/DIFFERENTIAL_RESULTS.md](docs/DIFFERENTIAL_RESULTS.md); `1315fbe`, `1fbdced`).
- A Rust port written by a Claude subagent from CONTRACT.md and the vectors alone (same vendor, separate context, so not independent judgment) matched the 4690 frozen vectors on its first run.
- Its author built 8 deliberately wrong variants, and 7 still matched all 4690 vectors: the frozen vectors leave vocabulary words (`high`, `critical`, `unsafe`, `low`) and rounding ties unpinned.
- Added `contract/gate_vectors_supplement.jsonl`: 53 in-contract cases, each written only because all four implementations agree. That is a derived oracle, labelled as such; the frozen file and its digest are unchanged.
- Beyond the vectors, 3022 cases gave 6 DISAGREE, all `ports/go` against the other three. Two are fail-open in Go on input types the contract does not define. Decision: DOCUMENT ONLY for sv.gate/0, EXPERIMENT FIRST for an sv.gate/1 rule 0.
- `1315fbe` silently left out four gitignored `.jsonl` files; `1fbdced` adds them, checked from a fresh clone.

**Earlier (2026-10-07): seven findings of an adversarial review of `48ab26a`, reproduced and fixed** ([docs/REVIEW_2026-10-07.md](docs/REVIEW_2026-10-07.md); `c7a9ee8`). The reviewer was a separate Claude (Opus 5.5) agent with a fresh context: separation of context, not independence of judgment. No human reviewed it.
- F2 (High): a sequentially repeated `record_id` gave 2 external effects through two `AnchoredFileLedger` instances on one file.
- F2b: an empty `record_id` gave an effect with no record.
- F5: two racing `release()` calls gave 2 effects for one idempotency key.
- F4: the consumer accepted one package twice through a symlinked `--state`, a regression from `7a03566`.
- F3: the consumer silently skipped authentication without `--signature`.
- F6a: `1e400` passed the NaN/Infinity guard and verified CONSISTENT.
- F6b: `10**400` crashed the verifier with exit 1, the code for "checks failed".

Each was reproduced before its fix and has a regression test (12 in all). F1 is the custody defect below, found independently by both sessions.

**Earlier (2026-10-07): `tools/consumer.py`'s lock left a permanent denial of service after a crash (K1), a defect `7a03566` introduced; fixed** ([docs/RP1_FIX_RESULTS.md](docs/RP1_FIX_RESULTS.md), addendum; `7a1f08b`). **The RP-1 entry below describes the `O_EXCL` lock file that this replaces.** A consumer killed while holding the lock never deleted it, and every later consumer then failed (`COULD NOT LOOK ... within 30.0s`) until a person removed the file. The lock is now an OS advisory lock (`fcntl.flock` / `msvcrt.locking`), which the OS releases when the holder dies; the lock file is never unlinked. Regression test: `tests/test_consumer.py::test_a_killed_lock_holder_does_not_block_the_next_consumer`.

**Earlier (2026-10-07): a registry revocation did not reach the decision (custody R1–R3); fixed** ([docs/CUSTODY_RESULTS.md](docs/CUSTODY_RESULTS.md); `ca8ba8b`). Found during the same review; not registered in advance.
- R1: after a revocation was ledgered and applied, a caller holding the old `Capability` object still got ALLOW and an effect.
- R2: through the workflow, a child of an authorized root was always refused.
- R3: a package whose capability said authorized while its registry snapshot said revoked verified CONSISTENT.

The fix:
- With `EvidenceWorkflow(capability_registry=...)`, the registry's current entry decides.
- `build_package` refuses the contradiction.
- The verifier checks `capability_matches_registry`.

Without a registry, the workflow still decides on the object it is passed (documented). 7 tests.

**Earlier (2026-10-07, later): the kernel wrote packages its own verifier refuses.** `canonical_json` uses Python's default `allow_nan=True`, so a record with a NaN `evidence_quality` (which the Gate handles: DEFER `evidence_quality_invalid:nan`) or a NaN/Infinity anywhere in metadata or prediction was written as the non-JSON literal `NaN`, and `verify_package.py` then said COULD NOT LOOK (exit 2). Fail closed, never a false CONSISTENT, but producer and verifier disagreed on the format, and `build_package`'s own check ("fail here, not in the verifier, if anything is not JSON") did not fire. Fix: `build_package` also runs `json.dumps(..., allow_nan=False)`. Record digests, the Gate, the contract and the 4608-case lattice are untouched (gate contract CONFORMS; lattice digest `ab816905…2d65` unchanged). Regression `tests/test_package.py::test_build_package_refuses_non_json_numbers`: 3 failed before, 3 pass after. Full suite 484 passed, 1 skipped; verifier mutants 27 of 27 killed; `nonfinite_probe.py` 0 fail-open, 0 crash over 8 packages. Found during the same review, while writing Eunoia's canonical JSON. Not fixed: `EvidenceRecord`/`FileLedger` still accept and persist NaN (changing that touches the frozen lattice, so it belongs to `sv.gate/1`). Container only; S25 NOT VALIDATED.

**Earlier (2026-10-07): `tools/consumer.py` state-file race, found and fixed**
([docs/RP1_FIX_RESULTS.md](docs/RP1_FIX_RESULTS.md)). Found during an independent adversarial review
requested by Chad Holland (not an external report; no issue filed). RP-1's P6/P7/P7c had already
measured that the consumer's load-check-write had no lock (4-15 of roughly 100 trials doubled,
depending on timing); this review reproduced it again (15 of 15, same technique) before fixing it.
Fix: a lock (the same `os.open(O_CREAT|O_EXCL)` idiom `idempotency.py` already uses) around the whole
load-check-write, and an atomic state write. Regression test
`tests/test_consumer.py::test_concurrent_accepts_do_not_double` fails 8 of 8 against the pre-fix code
and passes 0 of 8 after. `tools/rp1_vectors.py` rerun: P7 and P7c now REFUTE their registered
predictions (0 doubled of 100 and of 20) — the race is closed, not a new gap. Full suite: 481 passed,
1 skipped (pymavlink). P3 (a second package for the same action) and P8 (fail-closed on a torn state
file) are unchanged; P3 needs a schema change the note already says is Chad's decision, not an
implementation bug. Container only; **not validated on Windows, macOS, or the S25.**

**Earlier (2026-10-05): RL-1, who released a key** ([docs/RL1_RESULTS.md](docs/RL1_RESULTS.md)). A `release()` record
holds only what the caller wrote: a script passing `by="human:chad"` gives the same entry as any other caller (3 of 3
as registered; `--sabotage` exits 1 because of L1; a no-op sabotage exits 0). The docstring says release is "meant for
a human"; OBS-1's own system releases automatically with `by="system"` (3 sites). No change made: the options are
contract changes. Self-tested by Claude (Opus 5.5), direction only. Container only. S25: NOT VALIDATED.

**Latest (2026-09-30, later): adversarial review of `595446c`** ([docs/REVIEW_595446C.md](docs/REVIEW_595446C.md)).
Nothing was falsely accepted. Five input classes crashed the verifier with exit 1 (indistinguishable from "checks failed"):
non-object top level, `provenance.chain` as a string, ~100,000-deep nesting, `min_coverage` = ±10**400 (a crash my own
`595446c` fix introduced) and 10**400 in vehicle request or telemetry fields. Malformed input is now COULD NOT LOOK (exit 2).
Out-of-range values now fail their check. 15 regression tests; 428 passed; mutants 27 of 27 killed; attack harness all HELD;
`nonfinite_probe.py` now also tries ±10**400 and True/False: 0 fail-open, 0 crash over 8 packages. Container only. S25: NOT VALIDATED.

**Latest (2026-09-30): the issue #5 class, searched everywhere** ([docs/NONFINITE_PROBE.md](docs/NONFINITE_PROBE.md)).
A differential probe over every numeric field of the 8 stored packages found 3 fail-open cases (NaN or
−Infinity in `failed_probes`, −Infinity in `min_coverage` verified CONSISTENT) and 1 crash (`rounds` =
Infinity). Writing the regression test found a fourth: `rounds` = 10¹² ran effectively forever. All four
are fixed; the probe now reports 0 and 0; 413 passed and verifier mutants 27 of 27 killed (container). S25: NOT VALIDATED.

**Latest (2026-09-28): Issue #5 closed** (commit `2902a2c`). Non-finite telemetry and
non-canonical witness prefixes are refused. Registration: [docs/ISSUE_5_RESPONSE.md](docs/ISSUE_5_RESPONSE.md).

**Latest (2026-09-26 evening): 364 passed** (container); verifier mutants 26 of 26 killed; vacuity_lint
0 findings; the Gate's conformance digest unchanged (`44823d0f…0628`). What the day added, each with
its registration and results in the named doc:

- A local model proposes an action on the S25 (docs/MODEL_ACTION.md): B1-B5, B7, B8 confirmed with
  Qwen2.5-1.5B; run 1 answered by a stale TinyLlama server, kept, and caught since by
  `model_file_named`; replies depend on llama-server's prompt cache, now turned off per request.
  Five run-2 packages signed and witnessed (entries 2-6).
- Across chip vendors (docs/PLATFORM_TESTS.md): Intel instruction set changes the reply; the S25 CPU
  reproduces the Intel SSE build byte for byte; the Adreno Vulkan path silently corrupts output
  (every run on the phone needs `--device none` or the Vulkan backend removed); Qualcomm's OpenCL
  path works; an NVIDIA-hosted model found that the verifier ignored unknown keys, and sv.package/0
  is now closed (`schema_closed`). AMD, Broadcom, Cerebras: not tested (no hardware or key).
- A simulated drone (docs/VEHICLE_ACTION.md): V1-V11 in ArduCopter SITL; a slow GPS spoof walks the
  vehicle 61 m outside its fence with every check passing (V11); a cross-check against an
  independent position (a stand-in, not a sensor) refuses it (V12), and flaps at its threshold
  (V12c refuted); the V13 latch removes the flapping. V14 (docs/V14_CORRIDOR_RESULTS.md): the check runs
  only at request time, so a spoof started after the ALLOW is unbounded in a model (117.5 m); re-run every
  reading it bounds the breach at about 31 m, if the second source is independent and LAND does not
  navigate by GNSS. Simulation only; not for GNSS-contested use.
- Issue #4 (docs/ISSUE_4_RESPONSE.md): all eleven breaks accepted; B4 and B11 fixed; the rest
  assigned to sv.gate/1.
- Issue #5 (docs/ISSUE_5_RESPONSE.md): two implementation defects accepted and fixed (non-finite
  checker, non-canonical witness anchor). Credit: Nicholas Kouns.

Open: V14i (the in-flight monitor on SITL); sv.gate/1 and sv.package/1 (issue #4); B6b and a second-author implementation; G1 (record
the server's devices in model packages).

**213 passed** @ 2033088 (Termux / S25, 16.01 s). Measured thermal status on the S25: at rest `normal` -> ALLOW; after 30 s all-core load `hot` (cpu_core 103.8 °C) -> DEFER; both packages 19 of 19 checks, the verifier recomputing the status. Limits uncalibrated (policy `s25-uncalibrated-v0`). See `docs/EVIDENCE_PACKAGE.md`.

Gate contract (2026-09-26, CONTRACT.md, docs/GATE_CONTRACT.md): **261 passed** (container). The kernel
and the verifier match all 4690 vectors (conformance digest `44823d0f…0628`); 22 of 23 rules are
pinned by a vector and the 23rd cannot be reached. Same digest on the S25 (261 passed, Termux) and all 9 CI jobs. Quality is now read only from numbers (F2: `true`
used to pass a quality floor); the 4608-case digest is unchanged. No outside implementation yet.

Integration (2026-09-26, docs/INTEGRATION.md): **242 passed** (container). Every verifier guard
switched off in turn fails a test: 22 of 22, after two survivors (`artifact_digest`,
`provenance_chain`) got the tests they lacked. New packages carry evidence-ledger evidence states;
finding F1: `compute_budget` and `power_status` are defaults the Gate counts as healthy (now tagged
`DEFAULTED`, Gate unchanged). vacuity_lint: 0 findings. CI job `red-team` runs all three.

Published and signed (2026-09-26): the measured pair, `sv_package_118a02b75646` (ALLOW at rest) and
`sv_package_45c6ad182584` (DEFER under load). From a fresh clone: 20 of 20 each, `SIGNED:holland202`;
0 of 807 signed rewrites of the DEFER package verify. Not yet witnessed. CI re-checks every published
package and witness entry on each push (223 passed; Windows 215 + 8 skipped).

Earlier: **185 passed** on `main` = `feature/local-inference-measurement`, code as at 5b64d8e (Termux / S25, Python 3.14.6, 12.59 s).

Evidence package, all three layers, on the published S25 package from a fresh clone of GitHub only
(container x86_64): 20 of 20 checks, `CONSISTENT`, `authenticity=SIGNED:holland202`,
`freshness=LATEST_WITNESSED(1)`. Signed: 0 of 796 single-field rewrites verify (S25). An older signed
package after a newer one is witnessed: `STALE` (container). Freshness holds only while `main`'s history
is not rewritten; the `protect-main` ruleset blocks force pushes and deletions (a test force push
was rejected by GitHub, GH013, 2026-09-26). See `docs/EVIDENCE_PACKAGE.md`.

CI (GitHub Actions run 36236747944 @ `197b0b0`, 2026-09-26): all 9 jobs pass. The S25's gate
digest `ab816905…2d65` appears in every job's log, so the Gate's 4608 decisions are identical on
Android/aarch64 (device), Linux, macOS and Windows, Python 3.10-3.14. Windows skips exactly the 8
anchored-ledger tests (no POSIX `fcntl`); the signature and witness tests run there.

| Job | pytest | gate digest = S25's | fresh package verifies |
|---|---|---|---|
| macOS, Python 3.10 / 3.12 / 3.14 | 185 passed | yes | yes |
| Linux, Python 3.10 / 3.12 / 3.14 | 185 passed | yes | yes |
| Windows, Python 3.10 / 3.12 / 3.14 | 177 passed, 8 skipped | yes | yes |

Earlier: **157 passed** on `feature/local-inference-measurement` @ ed042e7 (Termux / S25, Python 3.14.6, 9.31 s).
Fresh clones of ed042e7 in a container: 157 passed on Python 3.10, 3.11, 3.12 and 3.13.

Earlier: **141 passed** on `feature/bounded-multi-step-planner` @ 9308ce3 (Termux / S25, Python 3.14.6, 7.29 s).

Gate constraint (`tools/gate_constraint.py --mutants`): DIGEST identical on S25 aarch64 and container x86_64;
19/19 mutants killed. See `docs/GATE_CONSTRAINT.md`. Digest also identical on Python 3.10 (container).

Evidence package (`docs/EVIDENCE_PACKAGE.md`): a package made on the S25 passes 16/16 independent
checks (CONSISTENT); 0 of 17157 truncated and 0 of 200 bit-flipped copies of it accepted (S25).

---

## MEASURED — Stage-1 concurrency (frozen)

Concurrent writers UNSUPPORTED (chain broken, fail closed). Single writer SUPPORTED.

---

## MEASURED — Stage-2 software durability

clean recover · torn line fail closed.

---

## MEASURED — Physical SIGKILL (n=3 valid)

| Run | recovered_ok | count | notes |
|-----|--------------|-------|-------|
| #1 | true | 2226 | manifest running |
| #2 | true | 2810 | manifest running |
| #3 | true | 1127 | manifest running; dir `03b` |
| #4–#5 | pending | — | — |

Ctrl+C attempt discarded (`clean_stop`).  
**claim:** 3/3 valid measured SIGKILL recoveries verified. Not a reliability rate; not power-loss.

See `docs/PHYSICAL_DURABILITY_RUNS.md`.

---

## Version

`__version__ = "0.2.1"` (prepared 2026-10-16; tagged `v0.2.1` on 2026-10-30). Until v0.2.0, `__init__.py` said 0.1.1 and `pyproject.toml` said 0.1.0; both now agree.
