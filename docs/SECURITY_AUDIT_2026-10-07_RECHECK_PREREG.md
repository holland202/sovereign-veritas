# Re-check of the 2026-10-07 security audit against `main` — registration

**Written 2026-12-25, before the re-check tool existed and before anything was run.** Target: `main` at `980ded9`.
Predictions were made after reading the audit's documents and `main`'s source, so they are source-informed, not blind.
Author: Claude (Anthropic, Opus 5.6), at Chad Holland's direction. The same model writes, runs and judges the re-check:
**self-tested**.

## Why

The audit of 2026-10-07 (24 commits, branch `ccr-cf971d9c-rz8o5l`, head `230f3e4`) was pushed but never merged, and no pull
request was opened. `main` has since gained 208 commits, some of which fixed the same defects another way. So the audit's own
"fixed" and "open" labels describe that branch, not `main`.

## Question

For each code-level finding, does the audited behaviour occur on `main` today?

`PRESENT` = the audited behaviour is reproduced. `ABSENT` = the same attempt is refused or handled.
`COULD NOT RUN` = neither; it is never counted as either.

| ID | Audit finding | Prediction on `980ded9` |
|---|---|---|
| A01 | F1/R1: a capability revoked in the registry still ALLOWs and executes | PRESENT |
| A02 | R2: a capability with an authorized parent is REFUSED through the workflow (fails closed) | PRESENT |
| A03 | R3: a package whose registry snapshot revokes its own capability verifies CONSISTENT | PRESENT |
| A04 | F2: a repeated `record_id` through two `AnchoredFileLedger` instances gives 2 effects | PRESENT |
| A05 | F2b: an empty `record_id` gives an effect with no record | PRESENT |
| A06 | F5: two racing `release()` calls both succeed | ABSENT (SEC-005) |
| A07 | F4: the consumer accepts one package twice through a symlinked state file | PRESENT |
| A08 | F3: the consumer accepts when signature options are given without a signature | ABSENT (P-001 W1) |
| A09 | F6a: `1e400` gets past the strict parser and verifies CONSISTENT | PRESENT |
| A10 | F6b: a quality floor of `10**400` crashes the verifier with exit 1 | PRESENT |
| A11 | RP-1: processes racing on one consumer state file both accept one package | PRESENT |
| A12 | `build_package` writes a package containing NaN | PRESENT |
| A13 | KL-P5: a key listed only under `*` verifies as `SIGNED:<name>` with no sign of the pattern | PRESENT |
| A14 | KL-P4: a key revoked in a KRL still verifies SIGNED | PRESENT |
| A15 | RE-P1: a package far larger than any genuine one is read and verified | ABSENT (SEC-1 port, 16 MiB) |
| A16 | RE-P5: memory exhaustion on a huge witness log exits 1, the code for "refused" | PRESENT |
| A17 | T18: a record write that fails after `execute()` leaves an effect with no record | PRESENT |
| A18 | B101: `python -O` strips the planner's check that a capability still exists | PRESENT |
| A19 | B306: `tools/gpu4_probs.py` uses `tempfile.mktemp` | PRESENT |
| A20 | T25: CI actions are pinned by movable tag | ABSENT |
| A21 | V5: the "no vehicle" test also passes when the cause is a missing library | PRESENT |
| A22 | Differential finding 1: a verifier that forgets the word `high` still passes every frozen vector | PRESENT |
| A23 | Differential finding 2: `ports/go` ALLOWs `required_evidence: "ab"`, which the kernel DEFERs | PRESENT |

## Controls

Each `PRESENT` prediction is paired in the tool with a control showing the same attempt can come out the other way (for
example, an unrevoked capability, a literal signer, one consumer, a normal package). A failed control makes that row
`COULD NOT RUN`. Separately, the tool is run against the audit branch at `230f3e4`, where the rows the audit fixed must turn
`ABSENT`; if they do not, the tool cannot tell fixed from unfixed.

## Not re-checked

EX-1 (its prototype is not on `main`), HV-1 (a simulation of adapters outside the Gate), SK-1 (a one-off trial), key
rotation and expiry (KL-P2/P3, design limits), and the S25. No live system, device, key or account is touched.
