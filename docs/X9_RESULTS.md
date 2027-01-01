# X9 results: with the journal joined to the workflow, no crash left an effect without a record. It is optional, and a cheaper method answers the same question

Registration: [`X9_PREREG.md`](X9_PREREG.md), committed alone and pushed at `d945fc8` before any of this code existed. Code and recorded run at
`d2115d4`. Linux x86_64 container, Python 3.11, 3.12 and 3.13 with the same digest. **NOT VALIDATED on the S25.**

## Bad news first

- **Nothing changes for anyone who does not ask for it.** Without `journal=...` the workflow still leaves an effect with no record in 2 of 2 crash cases. Blocker
  B1 is answered, not closed.
- **One prediction was refuted, through my own error.** J4 said that some trial would show a gap before `recover()`. None did: a retry already
  repairs its own intent. The prediction stays refuted.
- **The simplest rival answers B1 as well as the journal does.** Writing a "dispatched" record to the ledger before the effect also left no effect without a
  record, in 400 of 400 trials, with no change to the kernel. See "Journal or rival".
- **J4 was a weak criterion.** It counts dispatched attempts, so it cannot see an effect that was never dispatched, and it held even under
  sabotage. The number that matters was added after the registration: effects without a ledger record after recovery, **0 of 400 trials**
  (45 of 400 under sabotage).
- **The first run of the harness had two mistakes of its own** (J5 and J12 failed because of them), and the first sabotage run exited 1 because the harness
  crashed, not because it had found anything. Both outputs are described or kept (`results/x9/run_first_harness_errors.txt`); a crash of
  the harness now exits 2.
- **Self-tested.** The effect counter and the ledger reader share no code with the join, but they have the same author.

## Result: 15 of 16 (`results/x9/run_registered.txt`)

```
  X3's crash cases, no journal: [['after_execute', 1, 0], ['after_complete', 1, 0]]
  X3's crash cases, joined [place, exit, effects, named]: [['after_execute', 137, 1, True], ['after_complete', 137, 1, True]]
  400 trials with the journal: effects {0: 106, 1: 294}; not named 0; an effect without a ledger record before recover() 0; after it 0; not exactly one record each after it 0; ...
  400 trials with the rival (ledger first): effects {0: 130, 1: 270}; an effect without any record 0; an effect without an outcome record 160
  sweep: 21 points, 68 cases, faults fired 68, failed 0
  both cut back together: 2 effects (a stated limit)
VERDICT 15 of 16 as registered
DIGEST 4ee4dcd78da18b0a79c9736a314516cf9a0d2f0fb0992e6dfa37202a46ddfc71
```

| ID | Prediction | Result |
|---|---|---|
| **X9** | the two crash cases of EX-1 | **HELD: 0 of 2 without a record. Without a journal still 2 of 2** |
| J1 | at most one effect | HELD, 400 of 400 |
| J2 | no effect in exactly 106 trials, one in 294 | HELD, trial by trial. The file store: 130 and 270 |
| J3 | the journal names every effect | HELD |
| J4 | exactly one ledger record per dispatched attempt after `recover()` / at least one gap before it | HELD / **REFUTED** |
| J5 | one fault at every point, then retries and recovery | HELD, 68 of 68 cases at 21 points |
| J6 | **the lease rule:** recovery never describes a run that is still working | HELD, while the executor runs and just before the ledger write; killed instead, it is recorded once, as `UNKNOWN` |
| J7 | four processes, one key | HELD, 25 of 25 rounds |
| J8 | X10, asked of the workflow: a cut-back or deleted journal is refused | HELD, 11 of 11 cuts, and `recover()` reports each. The coordinator alone ran again after 6 of them |
| J9, J10 | one record id for two keys; a torn ledger line | HELD |
| J11 | without a journal nothing moves | HELD: NR-1 and SQ-1 digests, the test suite, every EX-1 experiment and its controls |
| J12 | a package from a joined record is CONSISTENT | HELD |
| J13 | fsync calls per run: no key 1, file store 5, journal 6, with a receipt 7, rival 6 | HELD |
| J14 | every guard is needed | HELD after one missing test was added: 32 of 32 mutants killed |

**Control.** With the executor called before DISPATCHED is written, 41 of 400 trials act more than once and 45 have an effect that nobody names. X9, J1, J2,
J3, J5 and J9 are REFUTED, exit 1. The registration also expected J4 to fail there; its first half did not, as explained above.

## Journal or rival

| | Journal (X9) | Ledger first (rival) | Today's file store |
|---|---|---|---|
| Effect without any record, 400 trials | 0 | 0 | 160 (SQ-1) |
| Effect whose outcome is never recorded | 0 (recovery writes `UNKNOWN`) | 160 | 160 |
| Intents that never run | 106 | 130 | 130 |
| Ledger records per finished action | 1 | 2 | 1 |
| Notices a cut-back or deleted key store | yes, through the ledger | no | no |
| Can hold a signed receipt | yes | no | no |
| fsync calls per run | 6 | 6 | 5 |
| Code | about 200 lines, optional | about 10 lines | none |

The rival changes what every reader of the ledger sees. The journal is a second store that has to be kept with its ledger.

## How to use it

```python
workflow = EvidenceWorkflow(..., evidence_sink=LedgerSink(FileLedger("state/ledger.jsonl")), journal=ExecutionJournal("state/journal"))
workflow.recover()                                   # once, when the process starts
workflow.run(..., idempotency_key="invoice-7")       # the key is now required
```

- `recover()` raises `JournalCorrupt` when something needs a person, after it has recovered everything else.
- **Keep the journal and the ledger together.** With a new or rotated ledger, `recover()` writes every old attempt again as `UNKNOWN`.
- An executor that offers `execute_attempt(action, context)` is told which attempt it serves and may return `(result, receipt)`.
- A record that contains NaN is refused before anything runs, because the journal takes only standard JSON.

## Limits

- Power loss, Android storage and network file systems: not tested. fsync and file locks are trusted.
- Cut the journal and the ledger back together, and the intent runs again (shown above). Journal events written after the ledger record are not covered.
- A torn journal line or ledger line needs a person.
- A record proves a dispatch, not an effect. An ordinary executor's state stays `EFFECT_UNCONFIRMED`, also after a success.
- An executor that never returns holds its intent until its process ends.

## Decisions for Chad

1. Should the workflow do one of the two by default: the journal, or the ledger-first record? Until then B1 stays open for everyone who does not choose.
2. If neither: should an ALLOW without a key be allowed to run at all (SQ-1, fix 3)?

## Unrun next step

The sweep of J5 on the S25, on its own file system. It needs a process that can fork, which Termux has.

## Correction, 2027-01-01 (NR-2)

NR-2 refuted "every effect has exactly one record after `recover()`" as I had worded it: metadata passed as a list of pairs got past the check for reserved
names and could hide a lost effect for good, or make every later `recover()` raise. X9 checked one object and recorded another. Closed by NR-2
(`docs/NR2_RESULTS.md`), which checks and records the same copy.

## Provenance

Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland. Review level: direction only.
