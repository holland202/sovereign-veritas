# NR-1 results: the workflow could act and leave no record without any crash. While the process runs and the ledger can be written, it no longer can

Registration [`NR1_PREREG.md`](NR1_PREREG.md) (`d8022ed`), [Amendment 1](NR1_AMENDMENT1.md) (`7375667`), [Amendment 2](NR1_AMENDMENT2.md)
(`78079c4`) and [Amendment 3](NR1_AMENDMENT3.md) (`2312c2d`), each pushed before the change it covers. Change and scored run at `571d658`, ledger
repair at `da122ca`, ledger memory at `f4230c7`. Linux x86_64
container. CI: the Windows jobs passed at `b980c20`; the macOS jobs had not started when this was written. **NOT VALIDATED on the S25.**

## Bad news first

- **Whoever chooses the parameters could make an action leave no record, at will.** One lone surrogate in a string (`"\ud800"`, which `json.loads` accepts)
  or one particular nesting depth was enough: the action ran, and only then did the record turn out to be unwritable. Confirmed on the published
  release `v0.2.0` and on `main` at `881f4f9`.
- **One deep record could make later, harmless runs lose theirs,** and **one failed ledger write made every later record unreadable** after a restart,
  while each of those runs reported success (Amendments 1 and 2). The first registered change did not cover either. Both were found while writing it.
- **The anchored ledger covered up the loss it was built to reveal.** If its file was deleted, emptied or cut back while a process had it open, the next write was
  accepted and a new anchor was written that agreed with the shortened file. The earlier records were gone without a trace. `v0.2.0` and `main` do this
  too. Every existing rollback test opened a new ledger object after the damage, the one case that worked. **This was found only after these
  results had been written,** by looking for one more way (Amendment 3).
- **A cheaper method does as well on the question asked.** Writing a "dispatched" record to the ledger before the effect left no effect without a
  record in any case, the open ones included. It costs two records per action. See the decision at the end.
- **Still open:** a ledger write that itself fails (O1), an interrupt during that write (O2), and a process that dies. All three need a durable write
  before the effect: [X9](X9_RESULTS.md), which is optional.
- **Self-tested.** Claude (Opus 5.6) found, registered, built, ran and judged this.
- **"Nothing else moves" was too much to say, and CI caught it, not I.** P5 named nine things to compare, and I compared 17. XB-2 was in neither list, and it moved: it imitates
  a crash with an exception, which the workflow now records. With processes that really die (`--real-deaths`, added for this) its registered table is unchanged,
  35 of 35. The complete list of CI steps was then run locally as well; see the update at the end.
- **A mutant survived the first mutation run:** the anchored ledger's anchor and lock could still land in the wrong directory. The harness now checks
  that nothing is written where the executor went.

## Result: 3 of 3 as registered (`results/nr1/run_registered.txt`)

```
  search: 4000 runs, 1434 with an effect, 336 of those carried a bad value
  violations: 0  {}
  P1                           HELD
  P2                           HELD
  P4                           HELD
VERDICT 3 of 3 as registered
DIGEST 4500769cd235b7b7d010e0b3f0d3493e16759df34630b2b5dae0cd1362fee639
```

The same harness on the code before the change (`--before`, `results/nr1/run_before.txt`):

```
  N1  depths 1..1000: deepest that runs {'list': 495, 'dict': 983}; effect without a record at [('dict', 982), ('dict', 983)]; ...
  violations: 1195  {'V1': 870, 'V2': 272, 'V5': 187, 'V3': 293}
VERDICT 3 of 3 as registered for the code before the change
```

| ID | Prediction | Result |
|---|---|---|
| P1 | every cell of the matrix, with and without a key | HELD: 48 registered cells, N1, N2 and R2, and 6 cells added later |
| P2 | 0 violations in 4,000 generated runs | HELD |
| P3 | the old code shows every "before" cell and at least 100 violations | HELD: 1,195 |
| P4 | ordinary records keep their exact bytes | HELD |
| P5 | nothing else moves: SQ-1, RK-2, XB-1, EO-1, EO-2, FI and the test suite | HELD for those it names, and for 11 more. **Not for XB-2, which it does not name** (above) |
| P6 | each change reverted alone is noticed | HELD after the correction above: 15 of 15 |
| Rivals | as registered | HELD |
| L1–L4 | the ledger after a failed write (Amendment 2) | HELD: 10 of 13 tests failed on the old ledger, all pass now |
| G1–G6 | the ledger file changes underneath a run (Amendment 3) | HELD: 22 of 25 tests failed on the old ledgers, all pass now. With L1–L4: 18 of 18 mutants killed |

The digest is the same on Python 3.11, 3.12 and 3.13. Preparing the record first costs about 50 microseconds per run (145 before, 195 now, with a ledger in
memory); one disk sync costs a millisecond or more.

## What a user will notice

| Situation | Before | Now |
|---|---|---|
| parameters, metadata or ids that cannot be written as UTF-8 JSON, or nest more than 50 levels | the action ran, then an error | refused before anything runs; the key is not used up |
| Ctrl-C while the executor runs | no record | a record (`FAILED`, or `UNKNOWN` with a key), then the interrupt |
| the same record id is tried again after that interrupt | the action ran a second time | refused, like after any recorded failure |
| the executor returns `None` | `executed` was False although it had run | `executed` is True |
| **a plan whose executor returns `None`** | **stopped after step 1 with "allow_without_execution"** | **runs all its steps.** More actions run than before |
| one ledger write fails, the process goes on | the ledger could not be opened after a restart | only that record is missing, and its caller was told |
| the ledger file is deleted or cut back while it is open | runs went on; the loss was hidden (anchored) or the ledger broken (plain) | every later run is refused before its effect until a person has looked |
| two ledger objects write to one file, one after the other | the plain ledger could not be opened again | both continue one chain |

## Seen and not changed (`results/nr1/exploration/not_fixed_output.txt`)

- **An `async def execute`** is called but never awaited. Nothing happens, and the record says `SUCCEEDED`.
- **A caller's own metadata** can put `execution_status: SUCCEEDED` on a refused record. The package verifier rejects such a package; a reader of the ledger
  sees a contradiction (REFUSE with SUCCEEDED).
- **Without a key an interrupted run is recorded as `FAILED`,** although its effect may have happened (known since RK-1).

## Deviations

- "Any store failure" in the INCONCLUSIVE rule means `complete()` and `unknown()` (Amendment 1).
- Added after the registration and marked so in the harness: cases C3, E7 and P4, the check for stray files (V5), and a type name where an error has no text.
- Changing the ledger's path handling and its repair touches `file_ledger.py` and `anchored_file_ledger.py`, not only the workflow.

## Shows, and does not show

- **Shows, for this code and these inputs:** every way found to reach an effect and miss its record, in a process that goes on and can write, is closed.
- **Does not show:** that no other way exists (I found one more after I thought I was done); that a recorded effect happened (EO-1); two runs at the same moment
  with one record id, where the second record is still refused after its effect (XB-1 X4); anything on the phone.

## Decision for Chad

Whether the ledger should hold a "dispatched" record before every effect. It would close O1, O2 and process death for everybody, with about ten lines
and no journal, and it would change what every reader of the ledger sees. The journal keeps the ledger's form and is optional.

## Unrun next step

The two false `SUCCEEDED` records above: refuse an awaitable result, and refuse the workflow's own field names in a caller's metadata.

## Update, 2026-12-26: every CI step, run locally (`results/nr1/ci_steps_local.txt`)

After XB-2 had moved, all steps that CI runs on Linux were run on the final tree, 85 of them beside EO-1, SEC-006 and the slow verifier check, which were run on their own.
82 ended as CI expects. The other three were mutation checks of this work that could no longer do their job, because later changes had moved the lines they
edit: NR-1's mutants and rivals, and one X9 mutant. They are repaired and pass. The X9 mutant also showed a missing test: that reading an anchored ledger
waits for a writer who is in the middle of a line. A mutation check that cannot run now exits 2, not 1.

## Correction, 2027-01-01 (NR-2)

The next step above is done, and it refuted this document's claim as I had worded it: with an `async` evidence sink an effect had no record although
the process went on and the ledger could be written. See `docs/NR2_RESULTS.md`. Case C3 is now refused, so the registered run exits 1; `--after-nr2` is the run for
today's code.

## Provenance

Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland. Review level: direction only.
