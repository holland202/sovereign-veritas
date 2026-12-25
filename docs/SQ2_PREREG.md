# SQ-2: the reservation store: a finished key stays finished, a claim survives power loss, a lock error ends the wait: preregistration

**Status: REGISTERED. Nothing is built.** Committed before the change exists. 2026-12-25. Baseline `d8022ed`; `idempotency.py` is
the file SQ-1 tested (blob `8013269`). Method: principia-artificialis `METHOD.md` at `e6cef08`. Linux container only.

## Question

Can the reservation stores be changed so that SQ-1's transition and durability findings (T1, T2, T3, D2) no longer occur, without
changing any outcome of the experiments that already pin these stores?

This is SQ-1's own named next step, widened by a source review of `FileReservations` that Chad pasted on 2026-12-25. The text does not name
its author, says it read an excerpt, and says it ran nothing.

## The review's six points, checked first (exploration, disclosed: `results/sq2/exploration/`)

| Point, in the review's words | Observed at `bd7de69` | Decision |
|---|---|---|
| "Permanent Windows locking errors could cause indefinite waiting" | with a stand-in for `msvcrt`, all four error codes tried are retried without end | FIX (change 4) |
| "`time.time()` can change when the system clock is adjusted" | clock moved 10 years either way: a repeat is refused both times. Forward, a person may release a key that is still running; backward, not yet | DOCUMENT, and pin |
| "Parent-directory synchronization is not shown" | confirmed by SQ-1 D1 and D2. On real ext4 the claim survived anyway (D4) | FIX (change 3) |
| "`_move()` accepts `token=None`; its callers … need inspection" | the workflow always passes its token. Without one, `unknown()` then `release()` frees a key that is still running | FIX in part (changes 1, 2, 6), see below |
| "A process with sufficient filesystem permissions could modify reservation records directly" | an entry deleted by hand lets the key run again | DOCUMENT. The store cannot see its own deletion; X10 can |
| "A reservation does not independently prove whether a physical or external operation occurred" | known since EO-1 | DOCUMENT; X9 is the next step |

Also seen: a damaged entry reads differently depending on the damage (refused, `TypeError`, `RecursionError`, or a state of `None`,
which elsewhere means "no such key"). Nothing runs in any of these cases.

## What will be built (both stores, no new parameter)

1. **COMPLETED is final.** A later `complete()` or `unknown()` leaves the entry alone and is kept as a late event, like a late holder.
2. **No entry from nowhere.** Without a token, `complete()` or `unknown()` on a key that has no entry raises `ValueError` and
   writes nothing. (With a token it stays a late event, as in RK-3.)
3. **The directory is synced** after a claim and after every change of state, and its parent when the store creates the directory
   itself. Windows cannot open a directory: not done there.
4. **The Windows wait** retries only the two errors Microsoft documents for a held lock, `EACCES` and `EDEADLOCK`
   ([`_locking`](https://learn.microsoft.com/cpp/c-runtime-library/reference/locking)). Any other error is raised, and nothing runs.
5. **A damaged entry reads one way:** IN_FLIGHT without end, so it is refused and cannot be released. Damaged means: not JSON, not an
   object, nested too deeply, a state that is not one of the three, or a lease that is not a number.
6. **A move without a token is marked** in the entry's history (`"token_shown": false`).

**Not built, and why.** Requiring the token would close the fourth point completely. It would also take away an operator's way to
mark a dead holder's key UNKNOWN before its lease ends. The store cannot tell an operator from a mistake, so change 6 only makes it
visible. That trade is Chad's decision.

## Predictions

| ID | Prediction | Refuted if |
|---|---|---|
| S1 | SQ-1 T1 and T2 become `[COMPLETED, COMPLETED, ValueError, ReservationRefused, 1]` in both stores, with one `late_unknown` event each | any other value |
| S2 | SQ-1 T3 becomes `[ValueError, None, accepted, 1]` in both stores | any other value |
| S3 | one `reserve()` syncs its directory exactly once (D1); under the POSIX-minimum model a retry gives **1** effect (D2) | either half fails |
| S4 | stand-in for `msvcrt`: `EBADF`, `EINVAL`, `ENOLCK` and `EIO` are raised after 1 try; `EDEADLOCK` or `EACCES` three times and then success takes 4 tries. On real Windows (CI only): a key locked for 12 s by another process is waited for, not reported as an error | any part fails |
| S5 | nine damaged entries: `reserve()` raises `ReservationRefused`, `state()` is IN_FLIGHT, `release()` raises `ValueError`, nine times | any differs |
| S6 | an untokened `unknown()` on a held key is marked in the history, a tokened one is not | either fails |
| S7 | with the clock moved 10 years forward or back, `reserve()` is refused for a key in each of the three states | any is accepted |
| S8 | SQ-1's five arms: all 2,000 counts equal the recorded ones; P1 to P10 hold | any count differs |
| S9 | unchanged: RK-2 10 of 10, MP-1 5 of 5, RL-1, KC-1, SEC-005, SEC-006 and RK-3 end as recorded; the test suite passes | any change |
| S10 | each of the six changes, reverted alone, makes a test fail | one survives |

**SQ-1's own verdict changes on purpose.** T1, T2, T3, D1 and D2 predicted defects, so on the fixed store its registered run must report them
REFUTED and exit 1. The harness gets an `--expect-fix` mode with the values above; the registered mode and its digests stay as they are.

## Rivals

- **Require the token, and nothing else.** Predicted to leave T1 open, because T1 uses the holder's own valid token.
- **No directory sync.** On ext4 with default options nothing was lost without it (SQ-1 D4). Change 3 is a portability measure, and no
  failure on a real file system has been shown.

## Control

The tests are run against the store as it is at `d8022ed` before the change is made: S1, S2, S3, S4, S5 and S6 must fail there, and S7 must pass.
After the change, `--expect-fix --sabotage` (a store that never refuses) must still exit 1 with P1 REFUTED.

## Pre-mortem

- **The Windows part may never run.** The real test is skipped everywhere but on Windows. If CI has no Windows job for this commit, S4's
  second half is NOT RUN, not HELD.
- **Microsoft's text does not say** which code a permanent failure gets after ten attempts. If it is also `EDEADLOCK`, the wait still never
  ends for that failure. This cannot be produced here and stays open.
- **A sync can fail** where a directory cannot be opened or synced. Then `reserve()` raises after the claim was written: the key stays held and
  nothing runs.

## Triggered controls

| Trigger | Answer |
|---|---|
| Feasibility | no: every case is constructed |
| Noise | no for S1 to S8. SEC-006 and RK-3 depend on timing and keep their own registered rules |
| Statistics | no rate is claimed |
| Evidence | no |
| Independence | no such claim. **Self-tested** |
| External | yes: the pasted review and Microsoft's documentation. Quoted above; every point was checked against the code |
| Device | yes: Linux container, plus what CI runs. **NOT VALIDATED on the S25**, whose file system (often F2FS) is where change 3 could matter |
| Verdict code | yes: the stores decide whether an action may run. Every new branch refuses |
| Exploration | yes: disclosed above |
| Method comparison | no |
| People's data | no |
| Design | no claim beyond this code |
| Held-out | no: nothing is chosen from the scored trials |
| Generated inputs | SQ-1's recorded trials, unchanged |

## Limits

One machine and a local file system. Whoever can write the directory can free a key. A crash inside `reserve()` still leaves an entry that
blocks its key (RK-3 E3): replacing the exclusive create would remove the only protection on file systems without working locks. No real
power loss.

## Unrun next step

The same sync on F2FS on the S25, by the image method of `tools/sq1_block_image.py`.

## Provenance

Review: author not named in the text, pasted by Chad Holland. Checks, design and predictions: Claude (Anthropic, Opus 5.6), who will also build,
run and judge this → human validation: not performed → human direction and responsibility: Chad Holland. Review level: direction only.
