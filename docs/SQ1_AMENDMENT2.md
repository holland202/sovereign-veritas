# SQ-1 Amendment 2: does the result survive the new `main`?

**Status: REGISTERED, UNRUN on the new code.** Committed alone, 2026-12-25, before merging `main` into this branch.

SQ-1 and Amendment 1 ran on `980ded9`. PR #130 merged into `main` as `22d5b5b` while they were in progress and changed
`sovereign_veritas/workflow.py`: it refuses empty ids, can take the capability from a registry, and adds custody metadata.
`idempotency.py` is unchanged. From reading the diff, the order reserve, execute, complete, record is the same.

| ID | Prediction, after merging `22d5b5b` | Refuted if |
|---|---|---|
| R6 | 17 of 17, the same `DIGEST` (`04a71da6…`), the same `FULL_DIGEST` (`f9582d64…`), 0 unexpected exceptions | any difference |
| R7 | The open problems are still there: T1, T2 and T3 HELD, and D1 HELD | any is not |
| R8 | `--sabotage` and `--plant` still exit 1 | either exits 0 |

A different digest is a finding about the new code and will be reported as one, not repinned silently.

Provenance: Claude (Anthropic, Opus 5.6) → human validation: not performed → human direction and responsibility: Chad Holland.
