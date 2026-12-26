# X9: the execution journal joined to `EvidenceWorkflow`: preregistration

**Status: REGISTERED. No integration code exists.** 2026-12-26. Baseline `b980c20`. X9 was first registered, in one sentence, in
[`EX1_RESULTS.md`](EX1_RESULTS.md) (addendum 1), and X10 in addendum 2. This file adds the design, the cases and the numbers; it changes neither sentence.
Method: principia-artificialis `METHOD.md` at `e6cef08`. Simulated effects, one Linux container.

## Question

Blocker B1: today a process that dies between the effect and the ledger write leaves an effect with no record. If the EX-1 journal is
joined to the workflow, does every effect have a durable record that names its attempt, whatever dies or fails, and what does it cost?

**X9, verbatim:** "with `ExecutionCoordinator` joined to `EvidenceWorkflow`, X3's two crash cases give 0 effect-without-record cases. Refuted if either
case ends with an effect and no journal event naming its attempt."

## What will be built

`EvidenceWorkflow(..., journal=ExecutionJournal(directory))`, opt-in. Without a journal nothing changes.

1. **Order.** The Gate decides. The run's record is prepared (NR-1). Then the coordinator reserves the intent, writes AUTHORIZED with the full
   decision record inside it, writes DISPATCHED, and only then calls the executor.
2. **One record per attempt in the ledger, as today.** It also carries `execution_journal`: intent, attempt, state, and the sequence number and
   digest of the attempt's last journal event.
3. **`recover()`**, for the start of a process: every attempt that was dispatched and has no ledger record gets one, rebuilt from the journal,
   marked `recovered_from_journal`, with status `UNKNOWN`. A retry does the same for its own intent before it is refused.
4. **THE LEASE RULE: a recovery pass never writes a record for a run that is still working.** The ledger write happens while the intent's lease
   is held, in a live run and in a recovery pass alike. A lease that is held means: leave this attempt to its own run.
5. **The ledger is checked against the journal before a dispatch.** If the ledger names a journal event that the journal no longer has, the run is
   refused (X10).
6. **Refusals before anything runs:** a journal without a key; a journal together with a reservation store; a sink that cannot say which attempts it holds.
7. **An executor may offer `execute_attempt(action, context)`** and return `(result, receipt)`. It is then told which attempt it serves, and its signed
   receipt can bring the journal to EFFECT_ATTESTED. An ordinary executor's honest state stays EFFECT_UNCONFIRMED, also after a success.

## Cases and predictions

"Named" means: a DISPATCHED event in the journal carries the attempt that caused the effect. Effects are counted from the target's own file.

| ID | Prediction | Refuted if |
|---|---|---|
| **X9** | X3's two crash cases: joined 0 of 2 without a record; the workflow without a journal still 2 of 2 | see above |
| J1 | **Safety.** SQ-1's 400 recorded trials with the journal: at most 1 effect in 400 of 400 | any trial with 2 |
| J2 | **Liveness.** 0 effects in exactly **106** trials, those whose first fault other than B0 and B1 is B2 or E1, and 1 effect in the other **294**. The file store: 130 and 270, recorded | any trial differs |
| J3 | every effect in those trials is named | any is not |
| J4 | after one `recover()`, every dispatched attempt has **exactly one** ledger record, in 400 of 400. Before it, at least 1 trial has an effect without one | either half fails |
| J5 | **Sweep.** One fault at every point the joined code has (at least 20, kill and storage error, ordinary and receipt-giving executor), then a retry, a second retry and `recover()`: at most 1 effect, named, exactly one ledger record per dispatched attempt; and the retry runs whenever the fault came before DISPATCHED was durable | any case fails, or a fault does not fire |
| J6 | **The lease rule.** `recover()` in another process while the executor runs writes nothing, and the run then ends with one record, `SUCCEEDED`. If the running process is killed instead, the next `recover()` writes one record, `UNKNOWN` | either half fails |
| J7 | 4 processes submit one key at the same moment, 25 rounds: 1 effect and 1 record per round; the other three are refused | any round differs |
| J8 | **X10, asked of the workflow.** A finished journal cut back to each of its shorter lengths, deletion included: every retry is refused, 0 further effects. Control: the coordinator alone runs again after at least one of those cuts | either half fails |
| J9 | two keys, one record id, the first run killed after its effect: 2 effects, 2 records after `recover()` | any other count |
| J10 | a ledger line torn by a crash: the ledger refuses to open; once a person has removed the torn end, `recover()` completes it | either half fails |
| J11 | without a journal nothing moves: the NR-1 digest, both SQ-1 `--expect-fix` digests and the test suite | any change |
| J12 | a package built from a joined record is CONSISTENT for `tools/verify_package.py` | another verdict |
| J13 | fsync calls for one successful run: no key **1**, file store **5**, journal **6**, journal with a receipt **7** | any other number |
| J14 | each guard of the join, removed alone, makes a test fail | one survives |

## Rival, run as an arm on the same 400 trials

**Write to the ledger first:** today's file store, plus an executor wrapper that appends a "dispatched" record before the effect. No kernel change.
Predicted: 0 effects without any ledger record, like the journal. 130 trials with no effect, like the file store. 160 effects whose outcome record never
comes, because nothing completes it. Two records for every completed action; 6 fsync calls.

So the rival is predicted to answer B1 as well as the journal does. What the journal should add: 24 more intents that run (J2), a ledger that is
completed with one record per attempt (J4), and the detection of a cut-back journal (J8).

## Control

`--sabotage` calls the executor before DISPATCHED is written, in the joined code. X9, J3 and J4 must then be REFUTED and the exit code 1.

## Pre-mortem

- **A fault point may not fire.** Every injected fault leaves a mark; a missing mark makes the run INCONCLUSIVE.
- **The harness and the rule model share an author.** J2's number is derived from the recorded inputs before any code exists. The effect counter and the
  ledger reader share no code with the join.
- **`recover()` could hide a gap by writing records for effects that never happened.** J4 counts records against dispatched attempts, not against effects,
  and a recovered record says `UNKNOWN`, never `SUCCEEDED`.

## Triggered controls

| Trigger | Answer |
|---|---|
| Feasibility | no: every case is constructed, and J2's counts are derived from recorded inputs |
| Noise | J6 and J7 depend on timing: J6 waits on marks, not on sleeps; J7 needs 25 of 25 |
| Statistics | no rate is claimed |
| Evidence | yes, for X10: the ledger's copy is checked against the journal. Fresh, cut back, deleted, and both cut back together (a limit, below) |
| Independence | no such claim. **Self-tested** |
| External | no |
| Device | yes: Linux container, plus what CI runs. **NOT VALIDATED on the S25** |
| Verdict code | yes: the join decides whether an action may run. Every new branch refuses |
| Exploration | the counts in J2 were computed from `trial_inputs.json` with the rule stated there. No X9 code has run, because none exists |
| Method comparison | no |
| People's data | no |
| Design | no claim beyond this code |
| Held-out | no tuning: the trials are SQ-1's, recorded before this design |
| Generated inputs | the same 400 trials, whose generator is SQ-1's |

## Limits, stated now

- **Opt-in.** The default workflow keeps blocker B1.
- **The journal and its ledger are a pair.** A new or rotated ledger makes `recover()` write every old attempt again, as `UNKNOWN`.
- **Cut both back together and nothing notices,** unless the ledger has an anchor of its own. Events written after the ledger record are not covered either.
- fsync is trusted. One machine, a local file system with working locks. A torn journal line needs a person (EX-1).
- A record proves a dispatch, not an effect. Only a receipt or an observer says more, and neither proves it.

## Unrun next step

The sweep of J5 on the S25, on its own file system.

## Provenance

Design, derivation and predictions: Claude (Anthropic, Opus 5.6), who will also build, run and judge this → human validation: not performed → human
direction and responsibility: Chad Holland. Review level: direction only.
