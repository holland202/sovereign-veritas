# SQ-1 Amendment 1: could the harness hide a software failure, and what did the digest leave out?

**Status: REGISTERED, UNRUN.** Committed alone on 2026-12-25, before any change to the harness. [`SQ1_PREREG.md`](SQ1_PREREG.md)
and the recorded first run are not edited. No change to `sovereign_veritas/`.

## Why

A source review of PR #132 by ChatGPT (OpenAI), at `f4ed15b`, raised two points that reading the code confirms:

1. `child()` catches every `Exception` and treats it as "the client got no answer". A genuine bug would look like an
   ordinary retry.
2. `DIGEST` covers N, the transitions and the durability outcomes. It omits record counts, false FAILED labels, fired
   faults, deaths and key histories, so P8 and P10 are scored but not pinned.

## Change

- Every attempt logs its outcome. An exception is **expected** only if its type and message match the fault that fired in
  that attempt (E1, E2 or E3), or it is one of the two refusals (`ReservationRefused`, or the duplicate `record_id`
  `ValueError`). Anything else is UNEXPECTED, is printed, and fails the run.
- `FULL_DIGEST` covers every per-trial measurement and every attempt outcome. `DIGEST` keeps its original definition.
- `--plant`: on E1 attempts the executor raises `TypeError("planted bug")` instead of the registered `RuntimeError`.
- `--export DIR` writes the 400 trial inputs and the observed N to two separate files, so someone else can write a rule
  model from the registration and commit its predictions before opening the observed counts.

## Predictions

| ID | Prediction | Refuted if |
|---|---|---|
| R1 | 0 unexpected exceptions in all 2000 arm-trials | any |
| R2 | The original result is unchanged: 17 of 17 and the same `DIGEST` (`04a71da6…`) | any difference |
| R3 | **The original scoring was blind to this bug:** under `--plant` all 17 original predictions still hold and `DIGEST` is unchanged | either changes |
| R4 | The new check sees it: under `--plant` there is at least 1 unexpected exception in every arm, and the exit code is 1 | otherwise |
| R5 | `FULL_DIGEST` is identical in 4 runs | any difference |

If R1 is refuted, the first run's conclusions are suspect and that is reported first.

## What this does not address

The rule model and the harness still share an author. `--export` makes an independent model possible; it is not one.
Physical power loss stays untested.

## Provenance

Points 1 and 2: ChatGPT (OpenAI), source review only. Design and predictions: Claude (Anthropic, Opus 5.6), which will
build and run it → human validation: not performed → human direction and responsibility: Chad Holland.
