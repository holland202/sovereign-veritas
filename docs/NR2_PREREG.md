# NR-2: records of things that did not happen: preregistration

**Status: REGISTERED. Nothing is built.** Committed before the change and before the harness exist. 2026-12-26. Baseline `a5ff118`.
Method: principia-artificialis `METHOD.md` at `e6cef08`. Simulated effects only, one Linux container.

## Question

Can a run's record, or a run that ends normally, say that something happened which did not? Two sources:

- **A promise taken for a result.** A component's method returns before its work is done: `async def`, `yield`, a future.
- **A caller's metadata** under the names that Sovereign Veritas (SV) itself uses to say what it did.

This is NR-1's registered next step (T40). It is wider than registered there, because the exploration found more.

## Seen before registering (exploration, disclosed: `results/nr2/exploration/`)

On the code at `a5ff118`:

| Situation | Seen |
|---|---|
| the executor is `async`, a generator, or hands its work to a thread pool | 0 effects, a record that says `SUCCEEDED`, `executed=True` |
| the evidence sink's `record()` is `async` | 1 effect, **0 records**, `run()` returns normally, `executed=True`. With a journal the same |
| the reservation store's `reserve()` is `async` | **2 effects under one key**, both runs return normally |
| the sensor is `async`, and the predictor does not look at what it gets | the action runs, and the sensor never did |
| predictor, verifier or adversary is `async` | an error before the effect. Closed already |
| the caller's metadata contains `execution_status`, `execution_error`, `idempotency_key` or `adversarial` | the record carries the caller's words as if they were SV's |
| the caller passes its metadata as a list of pairs, or the dictionary changes after the call has begun | the two names that X9 does refuse get through |
| the last one, in a run that the Gate refuses, naming the lost attempt of a process that died | **`recover()` never writes that effect's record and reports nothing.** Naming an intent that does not exist makes every later `recover()` raise |

**This refutes two statements of mine.** "No effect without a record while the process keeps running" (NR-1, C39) fails for an asynchronous sink.
"Every effect has exactly one record after `recover()`" (X9, C38) fails for a caller who passes pairs. The first three rows were also run on the published `v0.2.0` and on
`main` at `881f4f9`, with the same result (`old_versions.py`).

A likely way into this without any bad intent: somebody copies the metadata of an earlier record into a new run, or adapts an `async` database client.

## What will be built

**Unfinished** means, here: any awaitable (a coroutine, a task), a generator, an async generator, or a `concurrent.futures.Future`.

1. **A method declared `async` or with `yield` is refused before anything runs**, if it would be called at or after the effect: the executor's, the sink's
   `record`, the store's `complete` and `unknown`.
2. **What a component returns is checked** at `observe`, `reserve`, `execute`, `complete` and `record`. An unfinished value raises `UnfinishedWork`: for the first two
   before the effect. A generator from the sensor is accepted, because a stream of readings is an ordinary observation.
3. **An executor that returned a promise is recorded as `UNKNOWN`**, with or without a key: the call may have done something before it returned. What can still be
   stopped is stopped (closed or cancelled). A promise from `record` or `complete` is not stopped, because the write may still arrive.
4. **The caller's metadata is copied once, when the run starts, and the copy is checked and recorded.**
5. **Nine names are refused** in a caller's metadata: the eight that the workflow writes (`execution_status`, `execution_error`, `idempotency_key`, `adversarial`,
   `capability_source`, `caller_capability_differs_from_registry`, `execution_journal`, `recovered_from_journal`) and `governance_action`, which marks the records of
   `CapabilityGovernor`. The same check protects `authorize()` and `revoke()`, whose records go into the same ledger.

## Promise table, derived

Ten kinds: **declared** = `async def`, `yield`, `async def` with `yield`, `AsyncMock`; **returned** = an ordinary function that returns a coroutine, an object with
`async __call__`, a future whose work is queued, a future whose work is running, an asyncio task (the workflow is then called inside a running event loop); and **a function**
to be called later, which nothing here recognises. "Later" is what happens after `run()` has ended. X seen, D derived.

| Component | Kinds | Before | After |
|---|---|---|---|
| executor: no key, file store, journal | all ten | 0 effects, `SUCCEEDED`, returns (X; file store, task and running future D). Later: 1 effect for the two futures and the task | declared: refused, no record, key not used. Returned: `UNKNOWN`, `UnfinishedWork`, a second run with the key refused; later 1 effect for the running future only. **A function: as before, open** |
| `execute_attempt` (journal): `async def`; returns a coroutine; returns a pair whose result is a coroutine | | D: `TypeError` and `UNKNOWN`, the same, `SUCCEEDED` | refused; `UNKNOWN`; `UNKNOWN` |
| sink `record`: without and with a journal | all ten | 1 effect, 0 records, returns (X, D). Later: 1 record for futures and task | declared: refused, 0 effects. Returned: 1 effect, `UnfinishedWork`; later 1 record for futures and task. With a journal, `recover()` then leaves exactly one record. **A function: open** |
| sink `record`, in a run that the Gate refuses | a function that returns a coroutine | returns, and the refusal is not recorded (D) | `UnfinishedWork` |
| sink `record`, in `recover()` | `async def`; a function that returns a coroutine | returns a record that was never written (D) | refused; `JournalCorrupt` that names the intent. A later `recover()` with a sound sink writes it |
| store `reserve` | all ten | two runs, 2 effects (X, D) | refused, 0 effects. **A function: open** |
| store `complete` | all ten | 1 effect, `SUCCEEDED`, returns; a second run is refused (X for `async def`, D) | declared: refused, 0 effects. Returned: 1 effect, `SUCCEEDED`, `UnfinishedWork`. A second run is refused in every case. A function: as before |
| sensor | all ten | 1 effect although the sensor had not finished (X, D) | refused, 0 effects. **`yield` and a function: as before, open** |
| predictor, verifier, adversary, Gate, `has_record`, both registries | `async def` | an error, 0 effects (X for the first three and `has_record`, D) | the same |
| a three-step plan with an `async` executor | | D: 0 effects, 3 steps "executed", completed | stopped at step 1, 0 executed |

Rules that judge the same rows without the table. A violation is: **V1** a record says `SUCCEEDED` and the executor's work was not done when `run()` ended; **V2** an effect,
no record, and `run()` returned normally; **V3** two effects under one key; **V4** an effect although the sensor's work was not done; **V5** a record says `FAILED` and
the effect comes later. Predicted counts over the rows for executor, `execute_attempt`, sink (first row), store and sensor, before → after: V1 31 → 3, V2 20 → 2, V3 10 → 1,
V4 10 → 2, V5 0 → 0.

## Name tables, derived

- **Workflow:** nine names × (Gate allows, Gate refuses) × (a dictionary, a list of pairs, a mapping that denies having the name, a dictionary that the sensor fills in after
  the call began). Before: the caller's value stands in the record in 11, 15, 15 and 15 of 18 cells. After: 0 of 72. The first three forms are refused before anything
  runs. In the fourth the run goes on and the late entry is not recorded.
- **Governor:** nine names × (authorize, authorize something unregistered, revoke). Before: 24 of 27. After: 0, no record, and the registry unchanged.
- **Recovery after a process died:** another run names the lost attempt not at all, in a dictionary, in pairs, in pairs in a refused run, or with an intent that does not
  exist. After: `recover()` writes the lost record in all five, and a second `recover()` writes nothing and raises nothing.

## Predictions

| ID | Prediction | Refuted if |
|---|---|---|
| P1 | every "After" cell of the promise table, and the five counts | any differs |
| P2 | every "After" cell of the name tables | any differs |
| P3 | nothing legitimate is refused or changed: 15 ordinary return values (`None`, `0`, text, containers, an exception object, a `Mock`, an iterator over a list, and what a wrapper that waits for a coroutine returns), metadata with similar or nested names, and NR-1's six record digests | any is |
| P4 | **control:** the same harness on the code at `a5ff118` (`--before`) gives every "Before" cell and exits 1 | either fails |
| P5 | every other CI step ends as recorded, with one planned exception: NR-1's case C3 is a run whose metadata claims `SUCCEEDED`, and it is now refused | any other change |
| P6 | each change reverted alone makes the harness or a test fail | one survives |

NR-1's registered digest contains C3, so its harness gets a second mode for the code after NR-2. The registered mode and its digest stay as they are.

## Rivals, run as arms

- **The next step as NR-1 worded it:** refuse an awaitable result of the executor, and look for the names in what the caller passed. Predicted to leave open: `yield`, `async def` with
  `yield` and both futures at the executor, everything at the sink, the store and the sensor, and all forms of metadata but the first.
- **Wait for it.** An adapter of a few lines around each component, outside the kernel, finishes the work: runs the coroutine, waits for the future. Predicted, on the
  **old** kernel: an ordinary correct run for eight of the ten kinds at every component. **For somebody who knows that a component is asynchronous this is better than
  refusing it, because the action then really runs.** It fails inside a running event loop, and it helps nobody who does not know.
- **Drop the names instead of refusing.** Predicted to remove every false claim as well. It breaks no caller. It also tells no caller that something was thrown away, and X9 refuses
  already, so refusing is kept.

## Pre-mortem

- **"Later" could depend on timing.** The harness uses events, not waiting times: work that is queued stays queued until `run()` has ended.
- **Ordinary values could look like promises.** That is P3. A future that has already finished is refused too: the component should return its result.
- **`inspect` differs between Python versions.** CI runs 3.10, 3.12 and 3.14.
- **The table and the change have the same author.** The five rules judge the rows without the table.

## Triggered controls

| Trigger | Answer |
|---|---|
| Feasibility | no: every case is constructed |
| Noise | no: no model, network or timing |
| Statistics | no: complete enumeration of a small table, never a rate |
| Evidence | yes, it is the subject: whether the record's own statements are true |
| Independence | no such claim. **Self-tested** |
| External | no |
| Device | yes: Linux container, plus what CI runs. **NOT VALIDATED on the S25** |
| Verdict code | yes: exit 0, 1, or 2 for "could not run". Every new branch refuses or raises |
| Exploration | yes: disclosed above |
| Method comparison | no |
| People's data | no |
| Design | no claim beyond this code and these inputs |
| Held-out | no: nothing is chosen from scored results |
| Generated inputs | no |

## Limits

`SUCCEEDED` will mean "the executor returned a finished value", not "the effect happened" (EO-1). Not recognised: a function, a started thread or process, the handle of a task queue. An executor
that reports failure in what it returns, instead of raising, is still recorded as `SUCCEEDED`, and a sink that swallows its own errors still loses records. The package verifier calls
every record with `UNKNOWN` inconsistent (RK-2, limit 5), so a package made from one of the new `UNKNOWN` records fails too. Code that runs in the
same process can do more than any of this.

## Unrun next step

**Does the verifier see what the predictor saw?** The same observation object goes to the predictor, the adversary and the verifier, one after the other. A stream that can be read
only once, or an observation that an earlier reader changes, reaches the verifier used up or changed.

## Provenance

Found, designed and registered by Claude (Anthropic, Opus 5.6), who will also build, run and judge it → human validation: not performed → human direction and responsibility:
Chad Holland. Review level: direction only.
