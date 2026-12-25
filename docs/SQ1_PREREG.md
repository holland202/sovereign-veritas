# SQ-1: random retry sequences with process deaths against `EvidenceWorkflow`: preregistration

**Status: REGISTERED, UNRUN, NO CODE.** Committed alone, before any harness exists. 2026-12-25. Baseline `main`
`980ded9`; `idempotency.py` blob `8013269`. No change to `sovereign_veritas/` is planned or allowed under this
registration. Simulated effects only, one Linux container, nothing on a phone or against a real target.

## Question

If a client retries one logical intent through random faults and process deaths, how many external effects happen, and
which configuration of the existing code keeps that number at most one? At what cost in effects that never happen?

For an intent *i* with N(i) effects: **safety** is N ≤ 1, **liveness** is N ≥ 1, **exactly-once** is N = 1. They are
scored separately.

## What is already known (so it is not reported as new)

| Point | Already recorded in |
|---|---|
| A stable key stops sequential, raced and cross-process repeats; a fresh key per attempt does not | RK-2 (R2 to R5) |
| Reservation alone gives at-most-once; a crash before the effect leaves it undone | XB-2 (A2 row, a model), RK-2 limit 3 |
| An effect can have no evidence record | XB-1 X5, RK-2 R6 |
| A crash inside `reserve()` leaves an empty file that blocks the key for ever | RK-3 (E3) |
| A late holder's effect cannot be stopped without a fence at the target | RK-3 (E1), OBS-1 |
| Calls without a holder token skip the token check | RK-3, SEC-005 |
| `release(by=...)` is stored, not authenticated | RL-1 |
| Crash campaign and state-machine fuzz of a *different* component (`ExecutionJournal`) | EX-1, in open PR #131 |

Not found recorded: random multi-fault sequences with real process deaths on `EvidenceWorkflow`; the memory store across
a process death; directory-entry durability; whether a COMPLETED key can be moved back to UNKNOWN.

## Design

**Effect counter (independent).** The simulated target appends one line per effect with `O_APPEND` to a file only the
harness reads. N is counted from that file. Workflow return values, ledger and reservation store are never used for N.

**Trial.** One intent, 4 attempts, seeds 1 to 400 (dev seeds 9001 to 9020 may be used while building; never scored).
Attempts 1 to 3 each draw one fault uniformly from the 11 below; attempt 4 is always fault-free. The client stops at
the first attempt that returns to it with an executed result. The seed also draws the record_id policy: the same id for
every attempt, or a fresh one. The same trials are used in every arm.

| Fault | Meaning |
|---|---|
| N | none |
| B0 | process dies before `run()` |
| B1 | dies inside `reserve()`: file created, content not written (non-file stores: before the claim) |
| B2 | dies after the reservation, before the effect |
| B3 | dies after the effect, before `execute()` returns |
| B4 | dies inside `complete()`: temporary file written, not renamed (non-file stores: before the change) |
| B5 | dies after `complete()`, before the evidence write |
| B6 | dies after the evidence write, before the client gets its answer |
| E1 | executor raises before the effect |
| E2 | executor raises after the effect |
| E3 | evidence write raises |

A death is `os._exit` in a forked process. The next attempt runs in a new process that rebuilds the ledger and store
from disk. Without a death the process, and any memory store, lives on. The lease is 3600 s so no result depends on time.
Without a store, B1 and B4 have no place to fire and act as N.

**Arms.** FILE: stable key, `FileReservations`. MEM: stable key, `MemoryReservations`. NOKEY: no key, no store. FRESH:
new key per attempt, `FileReservations`. SAB: stable key, `reserve()` replaced by a function that never refuses
(negative control). All arms use the real `EvidenceWorkflow` and `FileLedger`.

**Rule model for N**, applied attempt by attempt. B0 does nothing. An attempt is refused if its key is held or its
record_id is already recorded. Otherwise it takes the key, and an effect happens unless the fault is B1, B2 or E1. A
record is written for N, B6, E1 and E2 (and for B1 and B4 in NOKEY, where they act as N). FILE keeps held keys for ever;
MEM forgets them at each death; NOKEY, FRESH and SAB never hold one against a later attempt.

## Predictions, sequences

| ID | Prediction | Refuted if |
|---|---|---|
| P1 | **FILE safety:** 0 of 400 trials with N > 1 | any |
| P2 | **FILE liveness fails:** N = 0 in exactly the trials whose first non-B0 attempt is B1, B2 or E1, and in at least 60 trials | any mismatch, or fewer |
| P3 | **MEM:** N > 1 in at least 1 trial; never in a trial with no process death | either half fails |
| P4 | **NOKEY:** N > 1 in at least 100 trials, and at least 1 under each record_id policy | either half fails |
| P5 | **FRESH:** N > 1 in at least 100 trials | fewer |
| P6 | **The counter can see duplicates:** SAB has N > 1 in at least 100 trials, and two direct calls to the target count 2 | either fails |
| P7 | N equals the rule model in 2000 of 2000 arm-trials | any mismatch |
| P8 | **Evidence diverges from effects:** FILE has at least 1 trial with N = 1 and no record. A record saying FAILED for an attempt whose effect happened: 0 in FILE, at least 1 in NOKEY | any part fails |
| P9 | No arm is exactly-once in all 400 trials | some arm is |
| P10 | Through the workflow, no FILE key's history has COMPLETED followed by UNKNOWN | any |

## Predictions, state transitions (direct calls to the store, both stores)

| ID | Prediction |
|---|---|
| T1 | A holder that calls `complete()` and then `unknown()` with its own valid token moves the key COMPLETED to UNKNOWN; `release()` is then accepted and a retry gives **2 effects** |
| T2 | The same with `unknown()` called without a token by someone who is not the holder |
| T3 | `complete()` without a token on a key never reserved: the file store creates a COMPLETED entry that blocks a later first run (0 effects); the memory store raises `TypeError` |
| T4 | Control: `unknown()` with a wrong token on a COMPLETED key changes nothing, `release()` is refused, 1 effect |

T1 to T3 come from reading `_move_locked()`, which has no check on the state it moves from. P10 is the matching claim
that `EvidenceWorkflow` does not reach them.

## Predictions, directory durability (separate from process death)

| ID | Prediction |
|---|---|
| D1 | One `reserve()` calls fsync at least once on a regular file and 0 times on a directory |
| D2 | **Model only.** If power loss drops every directory entry whose directory was not fsynced (the least POSIX allows), a crash after the effect and a retry give 2 effects |
| D3 | Control for D2: with a directory fsync added in the harness, the same model gives 1 effect |
| D4 | **Real block image, ext4 defaults.** The backing image is copied right after the effect, with no sync, then mounted: the reservation survives and the retry is refused (1 effect). ext4 commits a new file's entry when the file is fsynced |
| D4c | Control for D4: a file written after the reservation and never fsynced is missing or empty in the copy, so the copy does lose unsynced data |
| D5 | The same on ext2: **no prediction**, reported, not scored |

D4 needs root and loop devices, so it is a separate tool. If it cannot run, D4 is NOT RUN.

## Verdict, controls

One HELD or REFUTED line per prediction, `VERDICT n of m as registered`, and a DIGEST of per-trial N and the T and D1 to
D3 outcomes (no times, tokens or paths). `--sabotage` puts the SAB store in the FILE arm: P1 must be REFUTED and the exit
code 1. Counts of how often each fault actually fired are printed; a fault that never fires in FILE makes the run
INCONCLUSIVE.

## Pre-mortem

- **The model and the harness share an author,** so P7 can agree on a shared mistake. P6 and the separate counter limit
  this; they do not remove it.
- **A fault may not fire** and silently become N. The fired counts guard this.
- **Uniform faults are not field rates.** Trial percentages say nothing about how often this happens in use.
- **"Held" here is mostly prediction of failure.** "As registered" does not mean the system passed.
- **P1 follows from code already read.** Finding it HELD is weak evidence; finding it REFUTED would be strong.

## Limits

No concurrency (RK-2 A5 and SEC-006 cover races). No lease expiry or late holders (RK-3, OBS-1). No real power loss: D4
is a copied image, so a drive's own cache is out of scope. Linux only; Windows, macOS and network filesystems not run.
**NOT VALIDATED on the S25.** Self-tested.

## Unrun next step

Whether refusing illegal transitions (COMPLETED to anything) closes T1 to T3 without breaking RK-2, RK-3 and SEC-005.
That changes kernel behaviour, so it needs a separate registration after review of these results.

## Provenance

The requirements (independent counter, three separate properties, the arms, crash boundaries, negative controls,
directory durability apart from process crashes) come from a read-only source review by ChatGPT (OpenAI), passed on by
Chad Holland on 2026-12-25. That review ran nothing. Design, faults, rule model and predictions: Claude (Anthropic, Opus
5.6), which will also build, run and judge this → human validation: not performed → human direction and responsibility:
Chad Holland. Review level: direction only.
