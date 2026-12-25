# NR-1: effects nobody hears about, in a process that keeps running: preregistration

**Status: REGISTERED. Nothing is built.** Committed before the change and before the harness exist. 2026-12-25. Baseline
`bd7de69` (working branch, `main` `881f4f9` merged in). Method: principia-artificialis `METHOD.md` at `e6cef08`.
Simulated effects only, one Linux container, nothing on a phone or against a real target.

## Question

In a process that keeps running, can `EvidenceWorkflow` call the executor and then return or raise, without the ledger ever
holding a record of that run, or while telling its caller that nothing was executed?

Blocker B1 (T18) is about a process that dies between the effect and the record. XB-1 X5 is about a ledger write that fails.
This question needs neither.

## Seen before registering (exploration, disclosed)

`results/nr1/exploration/` holds the scripts and raw output. On the code at `bd7de69`:

| Situation | Effects | Records | How `run()` ends |
|---|---|---|---|
| a lone surrogate (`"\ud800"`) in the action's parameters, the metadata, the record id or the input digest | 1 | **0** | `UnicodeEncodeError` |
| the executor raises an exception whose text cannot be produced | 1 | **0** | that second error |
| Ctrl-C or `SystemExit` while the executor runs | 1 | **0** | the interrupt |
| the reservation store's `complete()` fails | 1 | **0** | `OSError` |
| the executor changes the working directory, and the ledger path is relative | 1 | **0** in the ledger that was opened | returns normally, `executed=True` |
| parameters nested to one particular depth (490 on Python 3.11, 987 on 3.12, 986 on 3.13) | 1 | **0** | `RecursionError` |
| the executor returns `None` | 1 | 1, `SUCCEEDED` | returns with `executed=False` |

**Someone else can choose the first and the sixth.** `json.loads` accepts `"\ud800"`, so a planner's ordinary JSON reply can carry
it into the parameters. The depth can be found by trying: deeper is refused, shallower is recorded.

A text search of this repository and of the open audit branch found none of these on record.

## What will be built

In `EvidenceWorkflow.run()`, with no new parameter and still one record per run:

1. **The record is prepared before the effect.** The complete success record is built and serialised, with 50 stack frames to
   spare, before the key is reserved and before the executor is called. If that fails, the run is refused.
2. **Error text can always be recorded.** It never raises, and what UTF-8 cannot carry is escaped.
3. **Every way the executor can end is recorded,** `BaseException` included. The original exception is then raised again.
4. **A failing `complete()` no longer skips the record.** The failure is still raised.
5. **Paths are made absolute when the object is created:** ledger, anchor, lock and reservation directory.
6. **`WorkflowResult.executed` follows the record:** true exactly when it says `SUCCEEDED`.

## Case matrix, derived

`E/R` is effects / records in the ledger named at construction. "Before": known from the exploration (X) or derived by reading
(D). "After": the prediction. With a key the status of a raised run is `UNKNOWN`, without one `FAILED`, as today.

| # | Situation | Before | After | After: status, ending |
|---|---|---|---|---|
| C0 | ordinary run | 1/1 X | 1/1 | SUCCEEDED, returns, executed |
| C1 | executor raises `RuntimeError` after the effect | 1/1 D | 1/1 | UNKNOWN or FAILED, that error |
| C2 | Gate refuses | 0/1 D | 0/1 | no status, returns, not executed |
| S1–S4 | surrogate in parameters, metadata, record id, input digest | 1/0 X | **0/0** | refused before execution |
| S5 | surrogate in the verifier's answer | 1/0 D | **0/0** | refused |
| S6 | surrogate in the prediction's value | 1/0 D | **0/0** | refused |
| S7 | surrogate in the adversary's answer | 1/0 D | **0/0** | refused |
| S8 | surrogate in the key, memory store | 1/0 D | **0/0** | refused, and the key is not reserved |
| S9 | a Gate whose reasons are not JSON | 1/0 D | **0/0** | refused |
| N1 | parameters nested to every depth from 1 to 1000, lists and dictionaries | a window, X | **none** with an effect and no record | |
| E1 | error text holds a surrogate | 1/0 D | **1/1** | UNKNOWN or FAILED, that error |
| E2 | producing the error text raises | 1/0 X | **1/1** | the same, the original error |
| E3–E6 | `KeyboardInterrupt`, `SystemExit`, `GeneratorExit`, `asyncio.CancelledError` | 1/0 X (first two), D | **1/1** | the same, that exception |
| K1 | `complete()` raises `OSError` | 1/0 X | **1/1** | SUCCEEDED, that error |
| P1 | working directory changed, relative `FileLedger` path | 1/0 X | **1/1** | SUCCEEDED, returns |
| P2 | the same, relative `AnchoredFileLedger` path (not on Windows) | 1/0 D | **1/1** | SUCCEEDED, returns |
| P3 | the same, relative reservation directory, absolute ledger | 1/0 D | **1/1** | SUCCEEDED, returns |
| R1 | executor returns `None` | 1/1 X, executed False | 1/1 | SUCCEEDED, **executed True** |
| R2 | 3-step plan in `BoundedMultiStepPlanner`, executor returns `None` | 1 effect, `steps_executed` 0, `allow_without_execution` D | 3 effects | `steps_executed` 3, completed |
| O1 | the ledger write itself raises `OSError` | 1/0 D | **1/0, stays open** | that error |
| O2 | an interrupt lands while the record is being written | 1/0 D | **1/0, stays open** | that interrupt |

O1 and O2 are not fixed here. They need a durable write before the effect, which is X9's question.

## Random search

4,000 generated runs, seeds 1 to 4000. Each run draws: where one bad value goes (nowhere, or one of the nine places the record is
built from); which bad value (surrogate, NaN, bytes, an object, a non-string key, mixed keys, a 5,000-digit integer, nesting); how
the executor ends (returns a value or `None`, or raises one of eight exceptions before or after the effect); which store and
whether one of its calls fails; whether the ledger write fails; and whether paths are relative while the executor changes
directory. Seeds from 900001 are for building the harness and are never scored.

- **V1.** An effect, and no planned failure of the ledger write, means exactly one record of that run in the ledger named at
  construction.
- **V2.** If `run()` returns, `executed` is true exactly when the record says `SUCCEEDED`.
- **V3.** If the executor raised and the ledger write did not fail, `run()` raises that same exception object.
- **V4.** No effect means that no record says `SUCCEEDED`, unless the executor returned normally without causing one (not generated).

## Predictions

| ID | Prediction | Refuted if |
|---|---|---|
| P1 | every "After" cell of the matrix, with a key and without one | any cell differs |
| P2 | 0 violations in 4,000 generated runs | any |
| P3 | **control:** the same harness on the code before the change (`--before`) gives every "Before" cell, at least 100 violations, and exit 1 | either half fails |
| P4 | C0, C1, C2 and a run with an adversary give byte-identical records before and after, timestamp aside | any difference |
| P5 | nothing else moves: SQ-1 `DIGEST` and `FULL_DIGEST`, RK-2 10 of 10, XB-1 `--expect-fix`, EO-1, EO-2, FI and the test suite end as they do at `bd7de69` | any change |
| P6 | each of the six changes, reverted alone, makes the matrix fail | one survives |

## Rivals, run as arms

- **Serialise first, and nothing else** (change 1 alone). Predicted to close S1 to S9 and N1, and to leave E1 to E6, K1, P1 to P3 and
  R1 open.
- **Write to the ledger first.** A wrapper around the executor appends a "dispatched" record before calling it; the old workflow is
  untouched. Predicted: no effect without any record in every row above, O1 and O2 included, because a failing first write stops
  the action. **So on the question as asked this rival does as well as the change, or better.** Its price is two records per
  action in a chain whose readers expect one, and the second one, with the outcome, can still go missing. Changing what the
  ledger holds is Chad's decision, so it is not built here.

## Pre-mortem

- **The bad values may all be refused early,** and V1 is then never tested. The harness prints how many runs had an effect and how
  many of those carried a bad value. It is INCONCLUSIVE if any executor ending or any store failure never occurred after an effect.
- **Changing directory can redirect the harness's own files.** Its paths are absolute, and it goes back after every run.
- **Catching `BaseException` can swallow an interrupt.** V3 compares the exception object.
- **The matrix and the change share an author.** Cases marked D were not run before this registration, but the same person chose them.

## Triggered controls

| Trigger | Answer |
|---|---|
| Feasibility | yes: V1 needs bad values that reach the executor. Counted and printed |
| Noise | no: no model, network or timing. Python's recursion limit is fixed per version |
| Statistics | no: counts over an author-made generator, never a rate |
| Evidence | no: the question is whether a record exists, not whether its inputs are true |
| Independence | no such claim. **Self-tested** |
| External | no |
| Device | yes: container only. Other platforms only as far as CI runs the tests. **NOT VALIDATED on the S25** |
| Verdict code | yes: the harness exits 0, 1, or 2 for "could not run"; `--before` must exit 1 |
| Exploration | yes: disclosed above |
| Method comparison | no |
| People's data | no |
| Design | no claim beyond this code and these inputs |
| Held-out | yes: development seeds are separate from scored seeds |
| Generated inputs | yes: 20 generated runs are read before the results are written |

## Limits

Process death, a failing ledger write and an interrupt during that write stay open. A sink of the caller's own that needs more
than 50 stack frames is not covered. Nothing here shows that a recorded effect happened (EO-1). No concurrency.

## Unrun next step

X9: the same table with the execution journal joined to the workflow, O1, O2 and process death included.

## Provenance

Found, designed and registered by Claude (Anthropic, Opus 5.6), who will also build, run and judge it → human validation: not
performed → human direction and responsibility: Chad Holland. Review level: direction only.
