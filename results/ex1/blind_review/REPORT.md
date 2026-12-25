# EX-1 adversarial review: execution journal, effect receipts and their instruments

## Disclosure

I am a Claude model, run as a subagent of the session that wrote this code. Same vendor, separate context. That gives separation of context, not independence of judgment: blind spots I share with the author will not show up here.

- **Target:** `/home/user/review_ex1`, a detached worktree at `b7d072b`.
  - In this copy, `docs/EX1_RESULTS.md` and `results/ex1/` are deleted in the working tree. I did not read them or restore them from git history.
  - I did read the commit message of `72b3bd2` (through `git show --stat`). It summarises the author's results ("23 of 24 mutants killed", "X7 REFUTED", "22 crash cases").
  - I also read the CI comment in `.github/workflows/tests.yml` about "deviation 3".
- **The target was not modified.** Checksums of all 590 non-git files are identical before and after (`.target_checksums_before.txt`, `.target_checksums_after.txt`). No `__pycache__` was created.
- **Environment:** Linux x86_64 container, ext4, Python 3.13.16, OpenSSH_9.6p1, pytest 9.1.1. Nothing was tested on the S25, Windows or macOS.
- **To reproduce a PoC:** `cd /home/user/review_ex1_out && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/home/user/review_ex1 python3 pocs/<name>.py`. Without `PYTHONDONTWRITEBYTECODE=1`, Python writes `__pycache__` into the target.

## Summary table

In the "Reachable via" column:
- **Coordinator** means only `ExecutionCoordinator` is needed, plus the executor, policy or verifier it is configured with.
- **File write** means it needs write access to the journal, or storage that damages the file.

| ID | Claim | Severity | Reachable via | PoC |
|---|---|---|---|---|
| F1 | A receipt with well-typed but hostile content makes `verify_receipt` raise instead of returning False. The intent is then stuck in EXECUTOR_ACKNOWLEDGED for good: every `submit`/`recover` raises, and no coordinator method can move it | Medium | Coordinator (the executor's receipt) | `pocs/f1_receipt_wedge.py` |
| F2 | A duplicate submission arriving while the first process is still inside `execute()` "recovers" the live intent to EFFECT_UNCONFIRMED. The first process then performs the effect, gets a valid receipt, and dies with IllegalTransition. The receipt is never journaled | Medium | Coordinator (two processes) | `pocs/f2_live_recovery_race.py` |
| F3 | `events()` reads without the lock. A concurrent reader sees a half-written last line and raises JournalCorrupt ("reconciliation by a person is required") for a valid journal | Low | Coordinator | `pocs/f3d_torn_read_coordinator_only.py`, `pocs/f3b_torn_read_single_big_append.py` |
| F4 | Cutting the last events off a journal at a line boundary is not detected. The prefix reads as valid and the coordinator dispatches again: 2 effects for one key. I10 and the "removed event" message overclaim | Low (mostly an admitted limit) | File write | `pocs/f4_tail_truncation.py` |
| F5 | `reserve()` publishes with `os.link` but never fsyncs the directory, so the reservation's name (and with it DISPATCHED) is not durable under fsync(2)'s contract | Low (by analysis) | Power loss (not demonstrated) | `pocs/f5_no_directory_fsync.py` |
| F6 | Receipts are not bound to the executor that was dispatched, and `executor_key_id` is never checked. Any key in the trust store can attest any dispatch | Low | Coordinator (trust store listing several executors) | `pocs/f6_receipt_any_trusted_executor.py` |
| F7 | Some malformed journals make `events()` raise ValueError, RecursionError or TypeError instead of JournalCorrupt. The event schema is open: an event with missing fields reads as valid, then the next `submit` raises KeyError | Low | File write | `pocs/f7_reader_undeclared_exceptions.py` |
| F8 | The reader accepts non-canonical bytes, including duplicate keys. One "valid" file reads as different histories under last-wins and first-wins parsers | Low | File write | `pocs/f8_noncanonical_and_duplicate_keys.py` |
| F9 | A kill before `os.link` leaves temp files forever. A zero-length journal reads as a valid empty history through `events()`/`state()`, but `reserve()` calls it corrupt | Info | Crash / file write | `pocs/f9_tmp_litter_and_empty_file.py` |
| F10 | A crash mid-append (torn last line) wedges the intent permanently. Dropping the torn tail would be safe. The campaign never produces a partial line | Low | Crash | `pocs/f10_torn_tail_wedge.py` |
| F11 | `flock` has no timeout. A frozen (not killed) holder blocks every other submit of that intent | Info | Coordinator | `pocs/f11_frozen_lock_holder.py` |
| F12 | Intent strings passed to `recover`/`accept_receipt`/`reconcile_no_effect` are unvalidated. `../` escapes the journal directory and creates a stray `.lock` file | Info | Coordinator, if intents come from untrusted callers | `pocs/f12_unvalidated_intent_path.py` |
| R1 | Journal and event size are unbounded. Each DEFER retry adds an event, every `submit` re-reads the whole file three times, and the executor controls receipt size | Low | Coordinator | `pocs/r1_resource_growth.py` |
| D1 | Docstring claims that don't match the code (details below) | Info | Direct journal caller | `pocs/d1_docstring_claims.py` |
| I-1 | **Instrument.** A planted coordinator bug (retry a raised executor call with the same attempt: 2 effects, 1 DISPATCHED) passes all four instruments: 105 tests, campaign, fuzz, fuzz `--forge`. The fuzzer's I4 oracle counts distinct attempt ids, not effects | Medium (instrument) | n/a | `pocs/instrument_mutation_matrix.py`, `pocs/i1_fuzz_i4_oracle_blind.py` |
| I-2 | **Instrument.** The campaign never checks that a fault fired, so a misspelled or unreachable point yields a passing row. The registered "finalize" point has no code path. All 11 current points do fire | Low | n/a | `pocs/i2_campaign_fault_never_fires.py`, `pocs/i2b_campaign_points_fire.py` |
| I-3 | **Instrument.** A crash of the campaign harness exits 1, the same code as a refuted prediction, with no VERDICT line | Info | n/a | `pocs/i3_campaign_crash_counts_as_refuted.py` |
| I-4 | **Instrument.** The mutation verdict is not deterministic: `no-lock` survived 12 of 30 runs of the tool's own `run()`, and the full tool printed `VERDICT NOT ESTABLISHED: no-lock` in 1 of 4 runs. KILLED means "any test failed": no baseline, no attribution | Low | n/a | `pocs/i4b_nolock_flake.py`, `outputs/i4c_mutation_tool_reruns.txt`, `pocs/i4_mutant_attribution.py` |
| I-5 | **Instrument.** Only the I1/I2, I8 and I10 fuzz oracles are ever shown to fire. The `--plant` controls exercise a restatement of the rules, not I1–I10. JournalCorrupt and IllegalTransition are swallowed. The HMAC stand-in skips F1. One intent, narrow tampering. The registered `--sabotage` now finds 0 violations (disclosed as deviation 3) | Low | n/a | `outputs/instrument_matrix_all.txt`, `baseline/fuzz_--sabotage.txt` |
| I-6 | **Instrument.** X2 wider than registered, X4 checks existence not order, no partial writes, no concurrency, no raising executor, executor de-duplicates per attempt, a test accepts JournalCorrupt as a pass | Info | n/a | Instrument critique section |

There are no Critical or High findings. Using only `ExecutionCoordinator`, with no file tampering, no power loss, and no person recording RECONCILED_NO_EFFECT, I could not produce:
- two effects for one key, or
- an unearned EFFECT_ATTESTED, INDEPENDENTLY_CONFIRMED or RECONCILED_NO_EFFECT.

---

## Findings in detail

### F1: a receipt's content can permanently wedge the intent (Medium)

**Claim.** The executor returns a receipt that is structurally valid and correctly bound, but with one of these:
- **(A)** one non-ASCII character in `signature`;
- **(B)** a NUL in `executor_id`;
- **(C)** an `executor_id` longer than 128 KiB.

`verify_receipt` then raises (UnicodeEncodeError, ValueError, or SignatureUnavailable) instead of returning `(False, ...)`. The ACK has already been written. Every later `submit()` or `recover()` raises again, and no coordinator method moves the intent out.

**Reachability.** `ExecutionCoordinator` alone. The executor supplies the receipt; the real `verify_receipt` is used.

**Severity reasoning: Medium.**
- It is a permanent availability failure, triggered by the party X6 treats as possibly lying, or by a transport that mangles text.
- Only a direct `ExecutionJournal.append` undoes it.
- Safety holds: nothing is re-dispatched, and ACK admits the effect.
- It contradicts `recover()`'s comment ("events() guarantees the receipt and the dispatched context") and the commit's claim that the "receipt-less ACK that crashed recover()" class is fixed. This is the same class with a different receipt.
- Variant C raises SignatureUnavailable, which the tests treat as "verifier temporarily unavailable" (`tests/test_execution.py:626`). But retrying can never help here.

**PoC output** (`outputs/f1_receipt_wedge.txt`):
```
--- variant A: signature has one non-ASCII char
  submit #1: RAISED UnicodeEncodeError: "'ascii' codec can't encode character '\\xe9' in position 314: ordinal n"
  journal state now: EXECUTOR_ACKNOWLEDGED; world effects: 1
  submit #2 (restart -> recover): RAISED UnicodeEncodeError: "'ascii' codec can't encode character '\\xe9' in position 314: ordinal n"
  submit #3 (restart -> recover): RAISED UnicodeEncodeError: "'ascii' codec can't encode character '\\xe9' in position 314: ordinal n"
  submit #4 (restart -> recover): RAISED UnicodeEncodeError: "'ascii' codec can't encode character '\\xe9' in position 314: ordinal n"
  recover(): RAISED UnicodeEncodeError: "'ascii' codec can't encode character '\\xe9' in position 314: ordinal n"
  accept_receipt(any receipt; early return): returned 'EXECUTOR_ACKNOWLEDGED'
  reconcile_no_effect(human): RAISED IllegalTransition: 'EXECUTOR_ACKNOWLEDGED -> RECONCILED_NO_EFFECT is not a legal transitio'
  journal state still: EXECUTOR_ACKNOWLEDGED
  after a DIRECT ExecutionJournal.append(EFFECT_UNCONFIRMED): EFFECT_UNCONFIRMED
--- variant B: executor_id contains NUL
  submit #1: RAISED ValueError: 'embedded null byte'
  journal state now: EXECUTOR_ACKNOWLEDGED; world effects: 1
  submit #2 (restart -> recover): RAISED ValueError: 'embedded null byte'
  submit #3 (restart -> recover): RAISED ValueError: 'embedded null byte'
  submit #4 (restart -> recover): RAISED ValueError: 'embedded null byte'
  recover(): RAISED ValueError: 'embedded null byte'
  accept_receipt(any receipt; early return): returned 'EXECUTOR_ACKNOWLEDGED'
  reconcile_no_effect(human): RAISED IllegalTransition: 'EXECUTOR_ACKNOWLEDGED -> RECONCILED_NO_EFFECT is not a legal transitio'
  journal state still: EXECUTOR_ACKNOWLEDGED
  after a DIRECT ExecutionJournal.append(EFFECT_UNCONFIRMED): EFFECT_UNCONFIRMED
--- variant C: executor_id of 200 000 characters (E2BIG -> SignatureUnavailable)
  submit #1: RAISED SignatureUnavailable: "[Errno 7] Argument list too long: '/usr/bin/ssh-keygen'"
  journal state now: EXECUTOR_ACKNOWLEDGED; world effects: 1
  submit #2 (restart -> recover): RAISED SignatureUnavailable: "[Errno 7] Argument list too long: '/usr/bin/ssh-keygen'"
  submit #3 (restart -> recover): RAISED SignatureUnavailable: "[Errno 7] Argument list too long: '/usr/bin/ssh-keygen'"
  submit #4 (restart -> recover): RAISED SignatureUnavailable: "[Errno 7] Argument list too long: '/usr/bin/ssh-keygen'"
  recover(): RAISED SignatureUnavailable: "[Errno 7] Argument list too long: '/usr/bin/ssh-keygen'"
  accept_receipt(any receipt; early return): returned 'EXECUTOR_ACKNOWLEDGED'
  reconcile_no_effect(human): RAISED IllegalTransition: 'EXECUTOR_ACKNOWLEDGED -> RECONCILED_NO_EFFECT is not a legal transitio'
  journal state still: EXECUTOR_ACKNOWLEDGED
  after a DIRECT ExecutionJournal.append(EFFECT_UNCONFIRMED): EFFECT_UNCONFIRMED
```

**Mechanism.**
- `receipts.py:61-65`: `problems()` only requires `signature` and `executor_id` to be non-empty strings. There is no character-set or length check.
- `receipts.py:105-106`: `open(sig, "w", encoding="ascii").write(...)` raises UnicodeEncodeError on non-ASCII.
- `receipts.py:107-111`: `subprocess.run([... "-I", receipt["executor_id"] ...])`.
  - A NUL gives ValueError, which the `except (OSError, SubprocessError)` does not catch.
  - E2BIG is an OSError and becomes SignatureUnavailable.
- `execution.py:374` writes ACK before `_attest` (line 376). `_attest` (line 381) lets the exception escape.
- `recover()` (lines 407-409) repeats the call on every restart.
- `TRANSITIONS[ACK] = {ATTESTED, UNCONFIRMED}` (line 65), and only `_attest` writes those. `reconcile_no_effect` is illegal from ACK.

**Fix.**
- In `problems()`, require ASCII armor of bounded length for `signature`, and a strict pattern for `executor_id` (e.g. `[A-Za-z0-9._@:-]{1,256}`).
- In `verify_receipt`, map UnicodeError, ValueError and E2BIG to `(False, "EFFECT_UNCONFIRMED", [reason])`. Keep SignatureUnavailable for environment failures only.
- In the coordinator, treat any verifier exception other than SignatureUnavailable as "not attested" and move to UNCONFIRMED.
- Add an explicit ACK→UNCONFIRMED operation to the coordinator.

### F2: a client retry during a slow `execute()` "recovers" a live dispatch and loses its receipt (Medium)

**Claim.** `submit()` treats any DISPATCHED state as a crash. Suppose A is still inside `executor.execute()` when B, a client retry with the same key, arrives:
1. B records `EFFECT_UNCONFIRMED ("recovered after DISPATCHED: effect unknown")`.
2. A performs the effect, receives a valid signed receipt, and raises `IllegalTransition: EFFECT_UNCONFIRMED -> EXECUTOR_ACKNOWLEDGED`.
3. The receipt never reaches the journal, and A's caller sees an exception for an operation that succeeded.

Part 2 of the PoC shows the admitted consequence. A person who checks the world at the coordinator's "effect unknown" sees nothing and records RECONCILED_NO_EFFECT. The next submit then causes a second effect.

**Reachability.** `ExecutionCoordinator` alone: two processes, same key.

**Severity reasoning: Medium.**
- A timeout followed by a retry is the ordinary idempotency scenario.
- The process that caused the effect reports failure, the evidence (receipt) is discarded, and the journal invites reconciliation of an operation that is succeeding.
- The system alone still causes at most one effect, and I8 holds: UNCONFIRMED says "unknown".
- The double effect in part 2 requires a person's RECONCILED_NO_EFFECT, which the docstring admits.
- X8's liveness cost was measured for crashes only; here nothing crashed.

**PoC output** (`outputs/f2_live_recovery_race.txt`):
```
Part 1: duplicate submission while the first is still executing
  journal while A is inside execute(): DISPATCHED
  B (client retry, same key): submit returned EFFECT_UNCONFIRMED
  A: submit RAISED IllegalTransition: EFFECT_UNCONFIRMED -> EXECUTOR_ACKNOWLEDGED is not a legal transition
  final journal: ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EFFECT_UNCONFIRMED']
  world effects: 1; A's executor produced a valid receipt: EFFECT_ATTESTED; events carrying a receipt in the journal: 0
Part 2: ... and a person acts on the coordinator's 'effect unknown' (the admitted RECONCILED_NO_EFFECT path)
  journal while A is inside execute(): DISPATCHED
  B (client retry, same key): submit returned EFFECT_UNCONFIRMED
  a person checks the world now: 0 effect(s); the journal says 'recovered after DISPATCHED: effect unknown'
  after RECONCILED_NO_EFFECT, a later retry: submit returned EFFECT_UNCONFIRMED
  A: submit RAISED IllegalTransition: EFFECT_UNCONFIRMED -> EXECUTOR_ACKNOWLEDGED is not a legal transition
  final journal: ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EFFECT_UNCONFIRMED', 'RECONCILED_NO_EFFECT', 'AUTHORIZED', 'DISPATCHED', 'EFFECT_UNCONFIRMED']
  world effects: 2; A's executor produced a valid receipt: EFFECT_ATTESTED; events carrying a receipt in the journal: 0
```

**Mechanism.**
- `execution.py:348-349` calls `recover` on DISPATCHED or ACK.
- `recover()` (lines 404-406) appends UNCONFIRMED unconditionally. Its docstring says "After a crash", but nothing checks for one.
- A's ACK append (line 374) is illegal from UNCONFIRMED (line 67).
- The receipt is a local variable in `submit()`. `accept_receipt` (lines 416-424) could attest it, but nothing calls it.
- After RECONCILED_NO_EFFECT, `accept_receipt` silently drops a late receipt that contradicts the reconciliation (lines 416-417).

**Fix.**
- Hold a per-intent "dispatch lease" for the whole of `execute()`: an `flock` on a second sidecar, which the OS releases on death.
- `recover()` takes the lease non-blocking and returns IN_FLIGHT if it is held.
- If the ACK append fails because the state moved to UNCONFIRMED, fall back to `accept_receipt`.
- Record a late receipt that contradicts RECONCILED_NO_EFFECT as an alarm event instead of dropping it.

### F3: unlocked reads report a valid journal as corrupt (Low)

**Claim.** `events()` takes no lock. A reader that runs during another process's append can see a partial last line. It then raises `JournalCorrupt: last line is torn (no newline)`, whose docstring says "reconciliation by a person is required". The journal is valid before and after.

**Reachability.** `ExecutionCoordinator` alone.

**Severity reasoning: Low.** The failure is transient and fails closed, but it sends a valid intent to a person. `tests/test_execution.py:158` accepts JournalCorrupt from concurrent submitters as a pass, which hides it. Frequency rises with event size, and the executor controls receipt size.

**PoC.** `pocs/f3d_torn_read_coordinator_only.py`. The intent is UNCONFIRMED. Process W records a late 64 MB receipt with `accept_receipt()`. Process R is a client retrying with `submit()`, which only reads in this state. Output (`outputs/f3d_torn_read_coordinator_only.txt`):
```
  setup: submit -> EFFECT_UNCONFIRMED
  {"role": "R submit loop", "submits": 8322, "outcomes": {"EFFECT_UNCONFIRMED": 8275, "JournalCorrupt: last line is torn (no newline)": 45, "EFFECT_ATTESTED": 2}}
  {"role": "W accept_receipt", "returned": "EFFECT_ATTESTED"}
  journal afterwards: ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EFFECT_UNCONFIRMED', 'EFFECT_ATTESTED'] (valid chain)
  setup: submit -> EFFECT_UNCONFIRMED
  {"role": "R submit loop", "submits": 7818, "outcomes": {"EFFECT_UNCONFIRMED": 7767, "JournalCorrupt: last line is torn (no newline)": 49, "EFFECT_ATTESTED": 2}}
  {"role": "W accept_receipt", "returned": "EFFECT_ATTESTED"}
  journal afterwards: ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EFFECT_UNCONFIRMED', 'EFFECT_ATTESTED'] (valid chain)
  setup: submit -> EFFECT_UNCONFIRMED
  {"role": "R submit loop", "submits": 7541, "outcomes": {"EFFECT_UNCONFIRMED": 7488, "JournalCorrupt: last line is torn (no newline)": 51, "EFFECT_ATTESTED": 2}}
  {"role": "W accept_receipt", "returned": "EFFECT_ATTESTED"}
  journal afterwards: ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EFFECT_UNCONFIRMED', 'EFFECT_ATTESTED'] (valid chain)
```

Other runs:
- **Smaller receipts** (`outputs/f3d_sizes.txt`): 0, 0 and 2 occurrences per run at 4 MB; 2, 1 and 0 at 1 MB; 0, 0 and 1 at 100 KB.
- **Polling `state()`** (`pocs/f3b_torn_read_single_big_append.py`): 63-70 per run at 64 MB, 0-2 at 100 KB.
- **Negative results, kept:** with both sides calling `submit()` under DEFER (`pocs/f3_torn_read_false_corrupt.py`, `pocs/f3c_torn_read_coordinator_only.py`), I saw 0 occurrences. The writer holds the lock while writing, so a reader that is about to append is blocked during the write.

**Mechanism.**
- `execution.py:203-210` reads the file and rejects a missing final newline without taking `_Locked`.
- Only `append()` locks (line 292).
- `reserve()`→`_existing()` (lines 251, 266-267) and `submit()`'s `state()` (line 347) read unlocked.

**Fix.** Take `LOCK_SH` on the same sidecar in `events()`. Alternatively, have unlocked readers ignore an incomplete final line, and treat it as corruption only under `LOCK_EX`.

### F4: a journal with its tail cut off reads as valid and is dispatched again (Low; mostly an admitted limit)

**Claim.** Removing the last k events at a line boundary leaves a valid chain prefix. `events()` accepts it, and the coordinator re-decides and dispatches again.

**Reachability.** File write, or storage that loses a file's tail.

**Severity reasoning: Low.**
- The prereg admits that "an attacker who can write the journal can rewrite it".
- But I10 says "a tampered journal is detected (chain), never read as valid", and the reader's error text claims to detect a "removed event". Only interior removal is detected.
- Tail loss without an attacker gives a silent second dispatch: a backup restore, an rsync of a live directory, or lost writes.

**PoC output** (`outputs/f4_tail_truncation.txt`):
```
keep 2 of 6 lines: first submit -> INDEPENDENTLY_CONFIRMED ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EXECUTOR_ACKNOWLEDGED', 'EFFECT_ATTESTED', 'INDEPENDENTLY_CONFIRMED']
   after truncation: events() reads it as VALID: ['RESERVED', 'AUTHORIZED']
   retry with the same key -> INDEPENDENTLY_CONFIRMED; external effects for this key: 2 (attempts ['116e0bf39727590e', '9f7f101153a54165'])
keep 1 of 6 lines: first submit -> INDEPENDENTLY_CONFIRMED ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EXECUTOR_ACKNOWLEDGED', 'EFFECT_ATTESTED', 'INDEPENDENTLY_CONFIRMED']
   after truncation: events() reads it as VALID: ['RESERVED']
   retry with the same key -> INDEPENDENTLY_CONFIRMED; external effects for this key: 2 (attempts ['57d5564958c7a4c0', 'a820e898bdf03a99'])
keep 0 of 6 lines: first submit -> INDEPENDENTLY_CONFIRMED ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EXECUTOR_ACKNOWLEDGED', 'EFFECT_ATTESTED', 'INDEPENDENTLY_CONFIRMED']
   after truncation: events() reads it as VALID: []
   retry with the same key -> raised JournalCorrupt: 307ea8eac94a: reservation file has no events; external effects for this key: 1 (attempts ['d22bbd6105e70085'])
```

**Mechanism.** The chain (`execution.py:219-223`) only links each event to the previous one. Nothing anchors the head. `submit()` (lines 350-363) treats RESERVED and AUTHORIZED as "not dispatched".

**Fix.**
- Anchor the head outside the file, as `sovereign_veritas/anchored_file_ledger.py` already does for the ledger: a separately fsynced anchor holding the last digest and seq. A shorter journal is then an error.
- At minimum, reword I10 and the error text: edits, reordering and interior removal are detected; removal of trailing events and whole-file replacement are not.

### F5: no directory fsync after `os.link` (Low, by analysis; not demonstrated)

**Claim.** The guarantee is stated "given an honest filesystem (fsync is trusted)". But fsync(2) says it "does not necessarily ensure that the entry in the directory containing the file has also reached disk". That needs an explicit fsync on the directory.
- `reserve()` never fsyncs the journal directory.
- After power loss, a filesystem that honours exactly that contract may lose the journal's name, and with it the fsynced DISPATCHED.
- The next submit then reserves afresh and dispatches again.

**Reachability.** Power loss. Not demonstrated.

**Severity reasoning: Low.**
- I cannot cut power here.
- On ext4, the later fsync of the linked file probably commits the link too, so the risk is filesystem-specific: f2fs on the S25, XFS, btrfs.
- The repo already uses the right pattern elsewhere: `package.py:177-184` and `anchored_file_ledger.py:136-149`.

**PoC output.** First an `os.fsync` spy, then strace (`outputs/f5_strace.txt`; long names shortened with `...`):
```
submit -> EFFECT_UNCONFIRMED
  fsync on file      .307ea8eac94a5c527e53468c2682bbc66c4900e
  fsync on file      307ea8eac94a5c527e53468c2682bbc66c4900e7
  fsync on file      307ea8eac94a5c527e53468c2682bbc66c4900e7
  fsync on file      307ea8eac94a5c527e53468c2682bbc66c4900e7
directory fsyncs: 0 of 4 fsync calls

fsync(3)                          = 0
link("/tmp/f5-8y_60rf1/.307e...f6.jsonl.tmp-31708-422d2792", "/tmp/f5-8y_60rf1/307e...f6.jsonl") = 0
fsync(4)                          = 0
fsync(4)                          = 0
fsync(4)                          = 0
```

**Mechanism.** `execution.py:272-283`: write and fsync the temp file, `os.link`, unlink the temp file. There is no directory fsync.

**Fix.** After a successful link, fsync the directory before returning `created=True`.

### F6: receipts are not bound to the dispatched executor; `executor_key_id` is unchecked (Low)

**Claim.** The dispatch context is (record, attempt, command, authorization). With executor-1 and executor-2 in the trust store, executor-2 can sign as itself for a dispatch only executor-1 received, and the receipt attests. It needs the attempt id, which is in the world-readable journal. `executor_key_id` can be any string.

**Reachability.** `ExecutionCoordinator` alone, with a trust store listing several executors.

**Severity reasoning: Low.**
- The `receipts.py` docstring is accurate: "a key listed for `executor_id`".
- But execution.py's phrase "a receipt bound to the dispatched context", X5, and I6/I7 do not cover this dimension.
- No test covers it. The tests' `identity_mismatch` case is k1 claiming to be executor-2.

**PoC output** (real ssh keys):
```
submit -> EFFECT_UNCONFIRMED | dispatched to: ['executor-1']
receipt signed by executor-2 (never dispatched), executor_key_id='SHA256:not-a-real-key-id': (True, 'EFFECT_ATTESTED')
accept_receipt -> EFFECT_ATTESTED
journal: EFFECT_ATTESTED by receipt executor_id='executor-2', executor_key_id='SHA256:not-a-real-key-id'; the DISPATCHED context names no executor: ['attempt_id', 'authorization_digest', 'command_digest', 'record_id']
```

**Mechanism.**
- `execution.py:79` and `341-343`: no executor field in the context.
- `receipts.py:97-101`: binding covers BINDING only.
- `receipts.py:108`: the signer is checked against the receipt's own `executor_id`.
- `receipts.py:61`: `executor_key_id` is only checked for being non-empty.

**Fix.**
- Add `executor_id` to the dispatch context and to BINDING.
- Verify that `executor_key_id` is the signing key's fingerprint, or drop the field.

### F7: malformed journals raise exceptions other than JournalCorrupt; the event schema is open (Low)

**Claim.** `events()` is documented to raise JournalCorrupt, and the instruments catch exactly that (`ex1_campaign.py:118`, `ex1_fuzz.py` `check()`). Instead:
- A NaN token raises ValueError.
- Deep nesting raises RecursionError.
- An unhashable `"to"` raises TypeError.
- An event missing `attempt_id`, `actor` or `at` reads as valid, and the next `submit` raises KeyError.

**Reachability.** File write.

**Severity reasoning: Low.** It still fails closed, but code that routes JournalCorrupt to a person (as documented) crashes instead.

**PoC output:**
```
NaN token in a line                        ValueError (NOT JournalCorrupt): Out of range float values are not JSON compliant: nan
deeply nested line                         RecursionError (NOT JournalCorrupt): maximum recursion depth exceeded while decoding a JSON array
digest-correct event with "to": [list]     TypeError (NOT JournalCorrupt): unhashable type: 'list'
digest-correct RESERVED missing 3 fields   events() -> ['RESERVED'] (read as valid)
   coordinator.submit -> KeyError (NOT JournalCorrupt/IllegalTransition): 'attempt_id'
```

**Mechanism.**
- `execution.py:213-216` catches only ValueError around `json.loads`, which accepts NaN and can raise RecursionError.
- Line 220: `digest()` with `allow_nan=False` raises ValueError outside that try.
- Line 121: the transition lookup raises TypeError for a list.
- Line 245: `evs[-1]["attempt_id"]` raises KeyError.

**Fix.**
- Reject NaN and Infinity with `parse_constant`.
- Catch RecursionError.
- Require the exact key set and types of an event.
- Convert anything raised while checking a line into JournalCorrupt.

### F8: non-canonical lines and duplicate keys are accepted (Low)

**Claim.** The digest is recomputed over the re-serialized parsed object, never the bytes on disk. So whitespace, key order, `\u` escapes, CRLF and duplicate keys all read as valid. Python keeps the last value of a duplicate key; a first-wins parser reads DISPATCHED as REFUSED from the same "valid" file.

**Reachability.** File write.

**Severity reasoning: Low.**
- A file writer can re-chain anyway, so this adds no attack power against the Python reader.
- The risk is a differential between independent auditors using different parsers.
- `test_the_journal_on_disk_is_canonical_json_lines` checks the writer, not the reader.

**PoC output:**
```
(a) re-serialized (spaces, reversed keys, \u-escapes, CRLF): bytes changed=True, read as valid=True
(b) duplicate keys: events() accepts the file; Python (last wins) reads ['RESERVED', 'AUTHORIZED', 'DISPATCHED', 'EFFECT_UNCONFIRMED']
    the same bytes read by a first-wins JSON parser: ['RESERVED', 'AUTHORIZED', 'REFUSED', 'EFFECT_UNCONFIRMED']
```

**Mechanism.** `execution.py:212-221` never checks `_canon(ev) == line`. `bytes.splitlines()` also splits on a bare `\r`.

**Fix.** Require each line to equal `_canon(ev)` byte for byte, and reject duplicate keys with an `object_pairs_hook`.

### F9: temp-file litter; an empty journal reads as a valid empty history (Info)

**Reachability.** A crash (kill before publish), or a file write (empty file).

**PoC output** (hashes shortened):
```
(a) after 3 processes killed before publish, directory holds: ['.089302c4...aeff.jsonl.tmp-9943-6a72eb2e', '.089302c4...aeff.jsonl.tmp-9944-c982d105', '.089302c4...aeff.jsonl.tmp-9945-53e07e1d']
    a later reserve() still works: True | leftover temporary files: 3
(b) zero-length journal: events() -> [] | state() -> None
    reserve() on the same file -> JournalCorrupt: 6ba5737e394a: reservation file has no events
```

**Mechanism.**
- The `finally` at `execution.py:281-283` does not run on `os._exit`.
- `test_a_crash_before_publishing_leaves_no_reservation` (`tests/test_execution.py:176-181`) simulates the crash with an exception. Its "neither the journal nor its temporary file" holds only for exceptions.
- Lines 208-212: an empty file reads as `[]`.

**Fix.** Sweep stale `.tmp-` files. Have `events()` raise JournalCorrupt for an existing empty file.

### F10: a crash in the middle of an append wedges the intent permanently (Low)

**Claim.** A process that dies partway through writing a line leaves a torn tail. Every later read raises JournalCorrupt, and the intent can never progress through the API.
- Dropping the torn tail under `LOCK_EX` would be safe: the coordinator acts only after `append()` returns, and the PoC shows the resulting states are correct.
- The campaign's "storage failure" is an exception raised before or after a complete write, so a partial line is never produced.

**Reachability.** A crash.

**PoC output:**
```
killed mid-write of DISPATCHED: effects so far=0; three restarts -> ['JournalCorrupt', 'JournalCorrupt', 'JournalCorrupt']; executor calls=0
   after dropping the torn tail: state AUTHORIZED -> submit -> EFFECT_UNCONFIRMED; total effects 1
killed mid-write of EXECUTOR_ACKNOWLEDGED: effects so far=1; three restarts -> ['JournalCorrupt', 'JournalCorrupt', 'JournalCorrupt']; executor calls=0
   after dropping the torn tail: state DISPATCHED -> submit -> EFFECT_UNCONFIRMED; total effects 1
```

In the H1 stress run with torn writes enabled, 69 of 120 rounds ended in permanent JournalCorrupt (62 of them with no effect).

**Fix.** In `append()`, under `LOCK_EX`, truncate an incomplete final line and record that it was dropped.

### F11: no lock timeout (Info)

**Reachability.** `ExecutionCoordinator` alone.

**PoC output:**
```
B (another submit of the same intent) is still blocked after 5 s; its state: locks_lock_inode_wait
A: DEFERRED | B: DEFERRED
```

**Mechanism.**
- `execution.py:171`: `flock(LOCK_EX)` with no bound.
- The docstring's "released by the OS if the holder dies" does not cover a stopped or frozen holder (SIGSTOP, Android's cached-app freezer).
- The journal's verifier, ssh-keygen with a 60 s timeout, also runs under this lock (lines 298-299, 316).

**Fix.** Use `LOCK_NB` with a bounded retry and a declared "busy" error. Verify signatures before taking the lock, and re-check binding under it.

### F12: unvalidated intent strings (Info)

**Reachability.** `ExecutionCoordinator` alone, if intent strings come from untrusted callers.

**PoC output:**
```
recover('../other_app/audit') -> JournalCorrupt: ../other_app line 0: not an event object
reconcile_no_effect('../other_app/audit') -> JournalCorrupt: ../other_app line 0: not an event object
files now in other_app/: ['audit.jsonl', 'audit.jsonl.lock']
```

**Mechanism.** `execution.py:200-201` joins the intent into a path. `_Locked` (line 167) uses `O_CREAT` before `events()` refuses the file.

**Fix.** Validate intents against `^[0-9a-f]{64}$` in `path()`.

### R1: unbounded growth (Low)

**Reachability.** `ExecutionCoordinator` alone.

**PoC output:**
```
(a) DEFER retry #    1: submit took      4.4 ms, journal      1357 bytes
(a) DEFER retry #  100: submit took      5.3 ms, journal     71145 bytes
(a) DEFER retry # 1000: submit took     51.6 ms, journal    706546 bytes
(a) DEFER retry # 3000: submit took    160.3 ms, journal   2120546 bytes
(b) one 50 MB receipt: submit -> EFFECT_ATTESTED in 1.92s; journal now 100 MB; a later idempotent retry (returns the state, does nothing) took 1.84s
```

**Mechanism.**
- DEFERRED→DEFERRED is legal (line 61), so every retry appends one event.
- Each `submit` reads the whole file three times (`reserve`, `state`, `append`).
- The attempt-reuse scan (line 135) is O(n) for each AUTHORIZED event.
- Receipts have no size limit and are stored twice (in ACK and ATTESTED).

**Fix.** Bound the size of lines, reasons and receipts. Collapse repeated DEFERRED events, or cap retries per intent.

### D1: docstring claims that don't match the code (Info)

**Reachability.** A direct journal caller.

**PoC output:**
```
(a) 'EffectObserver' defined in execution.py: False
    submit -> EFFECT_ATTESTED
    after append(FINALIZED, actor='human:anyone', basis='the executor said so'): FINALIZED | observer ever ran: False
(b) submit with no receipt -> EFFECT_UNCONFIRMED
    EFFECT_UNCONFIRMED -> EFFECT_DISPUTED accepted with no receipt in the journal: EFFECT_DISPUTED | receipts in journal: 0
```

The mismatches:
- **`receipts.py:5-6`** says only an independent observation ("EffectObserver in execution.py") can move an intent past EFFECT_ATTESTED. No such class exists, and line 66 allows ATTESTED→FINALIZED by any declared `human:` actor.
- **The prereg's definition of DISPUTED** ("a receipt that says yes, an observer that says no") conflicts with line 67, which allows UNCONFIRMED→DISPUTED with no receipt.
- **Line 26** says "unless a person records RECONCILED_NO_EFFECT", but line 83 also admits `observer:` actors.

---

## Instrument critique

### Mutation adequacy of every instrument (`pocs/instrument_mutation_matrix.py`)

I applied each of the 24 mutants in `tools/ex1_test_mutants.py`, plus two planted coordinator bugs, to a copy of the repository and ran all four instruments. "DETECTED" means exit code 1. Output (`outputs/instrument_matrix_all.txt`):
```
mutant                             tests     campaign  fuzz      forge
(unmutated control)                SURVIVED  missed    missed    missed
fix3-authorized-off                KILLED    missed    DETECTED  DETECTED
fix3-attempt-reuse-off             KILLED    missed    missed    DETECTED
fix3-dispatch-binding-off          KILLED    missed    DETECTED  DETECTED
fix3-ack-receipt-off               KILLED    missed    missed    DETECTED
fix2-attestation-off               KILLED    missed    missed    missed
fix2+3-attest-binding-off          KILLED    missed    missed    missed
fix1-actor-off                     KILLED    missed    DETECTED  DETECTED
basis-off                          KILLED    missed    missed    missed
finalized-free                     KILLED    missed    missed    missed
read-admit-off                     KILLED    missed    missed    missed
read-intent-off                    KILLED    missed    missed    missed
table-edge-added                   SURVIVED  missed    missed    missed
table-edge+dispatch-rule-off       KILLED    missed    DETECTED  DETECTED
chain-off                          KILLED    missed    DETECTED  DETECTED
digest-off                         KILLED    missed    DETECTED  DETECTED
torn-off                           KILLED    missed    missed    missed
reserve-overwrites                 KILLED    missed    missed    missed
append-creates                     KILLED    missed    missed    missed
no-lock                            KILLED    missed    missed    missed
recover-redispatch                 KILLED    DETECTED  missed    missed
dispatch-after-execute             KILLED    DETECTED  DETECTED  DETECTED
raise-is-no-effect                 KILLED    missed    DETECTED  DETECTED
late-receipt-any-state             KILLED    missed    missed    missed
observer-ignored                   KILLED    DETECTED  missed    missed
PLANT-A retry-on-raise             SURVIVED  missed    missed    missed
PLANT-B redeliver-on-retry         KILLED    DETECTED  missed    missed
```

- **PLANT-A** retries a raised executor call once with the same attempt: 2 effects, 1 DISPATCHED.
- **PLANT-B** makes a retry that finds DISPATCHED re-send the recorded attempt.
- **Where fuzz detections come from.** All the fix-1 and fix-3 detections come from the fuzzer's raw/forge legality model, which restates the implementation's own rules. Detections from actual I1–I10 oracles:
  - I10 (`chain-off`, `digest-off`);
  - I8 (`raise-is-no-effect`, `dispatch-after-execute`);
  - I1/I2 (`--sabotage-deep`).
- **Never shown to fire:** the I3, I4, I5 and I6/I7 fuzz oracles.
- **Campaign on `recover-redispatch`:** "detected" only by crashing (see I-3), not by a refuted prediction.
- **`late-receipt-any-state`:** killed only because `accept_receipt` now raises; the transition table alone still preserves I9.

### I-1 (Medium, instrument): the I4 evidence cannot see the classic double effect

Why PLANT-A survives everything and PLANT-B survives the fuzzer:
- `ex1_fuzz.py:244` counts distinct attempt ids (`len({w["attempt_id"] ...}) > 1 + #NO_EFFECT`), not effects.
- The campaign's executor never raises (`ex1_campaign.py:63-77`).
- The campaign's executor de-duplicates per attempt within a process (lines 61-65).
- No test counts executor calls on the raise path (`tests/test_execution.py:388`).

`pocs/i1_fuzz_i4_oracle_blind.py` uses the fuzzer's own `World`, `Executor`, `coordinator()` and `check()`:
```
real code: submit -> EFFECT_UNCONFIRMED
   world: 1 effect(s), attempt ids ['a11b68db29f1992d']
   DISPATCHED events: 1
   fuzzer check() -> no violation
PLANT-A retry-on-raise: submit -> EFFECT_UNCONFIRMED
   world: 2 effect(s), attempt ids ['a833b477dc722dd3', 'a833b477dc722dd3']
   DISPATCHED events: 1
   fuzzer check() -> no violation
```

**Fix.**
- Count effects: at most one effect per DISPATCHED, and at most one in total unless a reconciled attempt had none.
- Add raising and slow executors to the campaign.
- Assert executor call counts in the tests.

### I-2 (Low): the campaign doesn't verify that a fault fired

`ex1_campaign.py:110` discards the child's exit status and output.
- A misspelled or unreachable point gives a row identical to a recovered crash.
- The registered X1 list includes "finalize", which has no coordinator code path.
- "decision" is covered only by `after_authorize`; no fault is injected inside the AUTHORIZED write.

I verified that all 11 current points fire (`outputs/i2b_campaign_points_fire.txt`: kill rc=9 and the storage message for each). The registered rows are real today; the tool just wouldn't notice if one stopped firing. Output:
```
  after_attest               kill     effects=1 final=EFFECT_ATTESTED dispatched_recorded=True restarts=['EFFECT_ATTESTED', 'EFFECT_ATTESTED']
  after_atest                kill     effects=1 final=EFFECT_ATTESTED dispatched_recorded=True restarts=['EFFECT_ATTESTED', 'EFFECT_ATTESTED']
  before_append:FINALIZED    kill     effects=1 final=EFFECT_ATTESTED dispatched_recorded=True restarts=['EFFECT_ATTESTED', 'EFFECT_ATTESTED']
  before_append:FINALIZED    storage  effects=1 final=EFFECT_ATTESTED dispatched_recorded=True restarts=['EFFECT_ATTESTED', 'EFFECT_ATTESTED']
registered X1 fault points include 'finalize'; the coordinator has no code path that writes FINALIZED: True
```

**Fix.** Require rc=9 for kill and the injected message for storage; fail the case otherwise.

### I-3 (Info): a harness crash looks like a refutation

`ex1_campaign.py:118` catches only `(JournalCorrupt, OSError)`. With the tool's own `recover-redispatch` mutant:
```
exit code: 1
stdout lines: 0 | any 'VERDICT' line: False
stderr (last 3 lines):
  File "/home/user/review_ex1_out/work/i3-1lcdzg_x/sovereign_veritas/execution.py", line 297, in append
    raise IllegalTransition(why)
sovereign_veritas.execution.IllegalTransition: DISPATCHED -> AUTHORIZED is not a legal transition
```
It fails safe, but a crash and a refutation are indistinguishable by exit code.

### I-4 (Low): the mutation verdict is not reproducible, and KILLED is not attributed

`ex1_test_mutants.py:65-71` counts KILLED as `returncode == 1` from `pytest -x`. It runs no unmutated baseline and does not record which test failed. The only test that detects `no-lock` is a timing race.
- **Tool's own `run()`, 30 times** (`pocs/i4b_nolock_flake.py`): `no-lock: KILLED 18 of 30, SURVIVED 12`.
- **Four full runs of the tool** (`outputs/i4c_mutation_tool_reruns.txt`):
  - runs 1, 2 and 4: `VERDICT  23 of 24 killed; 1 declared equivalent with a killed witness` (rc=0);
  - run 3: `no-lock SURVIVED 105 passed in 7.80s`, then `VERDICT  NOT ESTABLISHED: no-lock` (rc=1).
- **First failing test per mutant:** listed in `outputs/i4_mutant_attribution.txt`.

**Fix.**
- Add a deterministic lock test, e.g. two in-process appenders with an injected pause inside `_Locked`.
- Run an unmutated baseline first.
- Record the failing test id, and check it against an expected set per mutant.

### I-5 (Low): fuzzer oracles and coverage

- `check()` returns `[]` on JournalCorrupt (lines 233-234).
- IllegalTransition and ConflictingIntent are swallowed (line 342), so there is no liveness oracle. In my concurrent stress run without torn writes, 592 of 960 submits raised IllegalTransition.
- The verifier is an HMAC stand-in (lines 74-83), so F1 cannot appear.
- Every operation targets one intent with one command.
- `tamper` only edits the first line's actor (line 331), and `replay` only duplicates the last line (line 334). There is no truncation (F4), no non-canonical rewrite (F8), and no partial write (F10).
- The `--plant` controls are caught by the forge legality model, a restatement of the same rules, not by I1–I10.
- The registered `--sabotage` now prints `VERDICT 0 violations in 2000 sequences`. So X7's registered anti-vacuity clause is not met by the final code. This is disclosed as deviation 3; `--sabotage-deep` finds I1/I2 with a single operation.

### I-6 (Info): other campaign and test observations

- Campaign X2 accepts DISPATCHED and EXECUTOR_ACKNOWLEDGED as final states (`ex1_campaign.py:28-29`), wider than the registered list. It is harmless today.
- Campaign X4 checks that a DISPATCHED event exists for each effect's attempt (lines 129-131), not that it was durable before the effect.
- All 22 campaign cases are single-process with decision ALLOW, so I1/I2 and concurrency are never exercised.
- In `ex1_receipts.py --sabotage`, the REFUTED list comes from the sabotaged verifier's own column. The journal still refuses the three binding cases.
- `tests/test_execution.py:158` accepts JournalCorrupt from concurrent submitters as a pass, which masks F3.

---

## Claims that held under attack

**I3/I4 by the system under concurrency and crashes** (`pocs/h1_concurrency_crash_stress.py`). 120 rounds × 8 processes on one key, with random `os._exit` at 14 points, slow executors and torn writes, then two restarts. The no-torn run used a different seed.
```
rounds=120 procs/round=8 seed=7
child outcomes: {'(killed)': 276, 'JournalCorrupt': 355, 'IllegalTransition': 278, 'EFFECT_UNCONFIRMED': 46, 'EFFECT_ATTESTED': 5}
(effects, final state after 2 restarts): {(0, 'JournalCorrupt'): 62, (0, 'EFFECT_UNCONFIRMED'): 9, (1, 'EFFECT_UNCONFIRMED'): 28, (1, 'EFFECT_ATTESTED'): 14, (1, 'JournalCorrupt'): 7}
violations (effects>1, DISPATCHED>1, or an effect with a final state that denies it): 0
rounds=120 procs/round=8 seed=11
child outcomes: {'IllegalTransition': 592, 'EFFECT_UNCONFIRMED': 74, '(killed)': 273, 'EFFECT_ATTESTED': 21}
(effects, final state after 2 restarts): {(1, 'EFFECT_UNCONFIRMED'): 44, (0, 'EFFECT_UNCONFIRMED'): 32, (1, 'EFFECT_ATTESTED'): 44}
violations (effects>1, DISPATCHED>1, or an effect with a final state that denies it): 0
```

**Table-level I1/I2/I3/I8/I9** (`pocs/h4_table_properties.py`):
```
I8: edges from EFFECT_POSSIBLE to a state outside it: [('EFFECT_DISPUTED', 'RECONCILED_NO_EFFECT'), ('EFFECT_UNCONFIRMED', 'RECONCILED_NO_EFFECT')] | each needs basis+declared actor: True
I3: DISPATCHED reachable again from DISPATCHED without RECONCILED_NO_EFFECT: False
I1/I2: REFUSED -> DISPATCHED edge: False | DEFERRED -> DISPATCHED edge: False
I9: EFFECT_ATTESTED: replay refused; INDEPENDENTLY_CONFIRMED: replay refused; EFFECT_DISPUTED: replay refused; FINALIZED: replay refused; RECONCILED_NO_EFFECT: replay refused; REFUSED: replay refused
```

**Fix-3 binding under stale concurrent reads.** In every interleaving I analysed, and in every H1 round, there was at most one DISPATCHED; the losers got IllegalTransition. P1–P3 in `tools/ex1_poc_binding.py` are refused.

**Receipt identity and namespace tricks** (`pocs/h2_receipt_identity_tricks.py`). All 14 cases behaved as expected:
- identity tricks: a comma list, `*`, `?`, `!` negation, a case change, a trailing space, a leading-dash option injection, a newline;
- k1 claiming to be executor-2;
- a namespace prefix, and the `sv-package` namespace against an unscoped allowed_signers line;
- an expired `valid-before`, and a future `valid-after`.

Temp files live in a mode-0700 TemporaryDirectory and the body goes over stdin; I found no TOCTOU.

**intent_id** (`pocs/h3_intent_id.py`).
- No collision between separator, quote, backslash, NUL or trailing-space variants.
- Bad input types are rejected.
- NFC and NFD forms of one key give different intents, by design (keys are opaque); this is worth documenting.

**No dumps/loads depth window** (`outputs/probe_depth_window.txt`): the writer fails before the reader would, and recovery then works.

**Reproduction of the author's instruments** (`baseline/`):
- campaign: `VERDICT 6 of 6 as registered` (X8 = 4 of 22); `--sabotage` gives 3 of 6;
- receipts: X5 held, and its sabotage refutes;
- fuzz: registered and `--forge` both give 0 violations; `--sabotage-deep` and the three `--plant` modes find violations, minimized to 1, 3, 2 and 3 operations;
- binding PoCs: all refused;
- tests: 105 passed.

## What I did not test

- Power loss or real fsync behaviour on any device; F5 is by analysis only.
- Other filesystems: f2fs (S25), NFS, and FUSE/sdcard (where `os.link` fails).
- Other platforms: Windows `msvcrt.locking`, macOS.
- Deployment and threat-model variations: multiple machines, a malicious observer, an authenticated actor model.
- Other ssh setups: ssh-keygen versions other than 9.6p1, `cert-authority` lines, revocation lists, FIDO (sk-) keys.
- Memory exhaustion at gigabyte scale (I stopped at a 100 MB journal); long soak runs; fuzzer seeds other than the defaults.
- The X3 EvidenceWorkflow baseline beyond running the campaign, and the rest of the repository.
