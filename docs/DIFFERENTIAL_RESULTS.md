# Differential testing of four sv.gate/0 implementations (2026-10-07)

> **Correction, 2026-12-25 (Record 3 below): this run found 12 disagreements, 4 of them fail-open, not 6 and 2.** The tool
> filed a case under DOMAIN as soon as one implementation declined to decide, even when the others contradicted each other.
> The numbers in Finding 2 are left as first reported.

Container (Linux x86_64, Python 3.13.16, Go 1.24.7, Rust 1.97). **S25 NOT VALIDATED.** Author session: Claude (Opus 5.5),
self-tested except where a separate agent is named.

## What was compared

| Implementation | Author / independence | Frozen 4690 vectors |
|---|---|---|
| kernel `sovereign_veritas/decision.py` | project author | the vectors are **generated from it** (`gate_contract.py --write`): agreement is a regression pin, not an independent oracle |
| verifier `tools/verify_package.py` `replay_gate` | project author | CONFORMS |
| `ports/go` | project author ("from CONTRACT.md only") | CONFORMS |
| `ports/rust_blind` | a Claude subagent given only CONTRACT.md + vectors (`ports/rust_blind/PROVENANCE.md`); same vendor, separate context | CONFORMS on its **first** run, no fixes; digest reproduced by `gate_contract.py --check-command` |

## Finding 1 — the frozen vectors do not pin parts of the contract

The Rust implementer built 8 deliberately wrong variants of its own Gate: **7 still matched all 4690 vectors**. The
runtime words `high`, `critical`, `unsafe` (thermal) and `low` (compute) appear in no vector; ties-to-even rounding is pinned
by one case. Reproduced in this session on the Python verifier: removing `"high"` from its vocabulary, the frozen vectors
still print `VERDICT  CONFORMS`.

**Decision: IMPLEMENT** `contract/gate_vectors_supplement.jsonl` (`tools/gate_supplement.py`): 53 in-contract cases
(every vocabulary word and near-misses, every status string and near-misses, rounding ties, floors, step counts), each
written only because **all four implementations agree**. Derived oracle (agreement, same vendor), labelled as such; the
frozen file and its digest are unchanged. With the `high` mutant the supplement reports
`MISMATCH S:thermal_status=high verifier ('REFUSE', ['runtime_state_unavailable'])`
(`tests/test_gate_supplement.py` keeps both halves of that check).

## Finding 2 — beyond the vectors, the implementations disagree

`tools/gate_differential.py --cases 3000 --extra ports/rust_blind/dev/probes.jsonl --cmd go=… --cmd rust=…` (seed 20261007):
3022 cases, **6 DISAGREE, 1086 DOMAIN, 1930 agree** (raw: `results/differential/gate_differential_3000.{txt,jsonl}`).

**DISAGREE** (every implementation decided, differently). All six are `ports/go` against the other three, and two are
**fail-open** in Go:

| Input (outside the types the contract lists) | kernel = verifier = rust | go |
|---|---|---|
| `capability.required_evidence = "ab"` (a string) | DEFER `missing_required_evidence:a`, `:b` | **ALLOW** |
| `capability.max_steps = 2.5`, `step_count = 3` | REFUSE `capability_max_steps_exceeded:3>2.5` | **ALLOW** |
| `capability.max_steps = false` | REFUSE `capability_max_steps_exceeded:1>False` | a later rule's REFUSE |

The blind Rust port reproduced the kernel's behaviour on all six; the same-author Go port did not. The kernel's own
behaviour here is Python leaking through (a string iterated as characters; `1>False` in a reason string): fail closed, but
not designed.

**DOMAIN** (at least one implementation raised while another decided): e.g. `record.verification = false`,
`record.action = -1`, `min_evidence_quality = 10**400`. The kernel and verifier raise (fail closed: no decision, no
execution); Go and Rust decide, sometimes **ALLOW** (`action = -1`). Part of this count is the harness adapter
(`gate_contract.kernel_gate` needs every key present), not the Gate.

**Decision: DOCUMENT ONLY for sv.gate/0; EXPERIMENT FIRST for sv.gate/1.** CONTRACT.md does not define these inputs, so no
implementation is "the bug": patching Go until it agrees with Python would be fitting one implementation to another. The
remedy is in the contract: a rule 0, "a member whose type is not the listed type → REFUSE `input_malformed:<path>`",
with vectors for each. That changes decisions (e.g. `action = -1` ALLOW in two ports), so it is a contract version, and it
should be specified, then implemented independently, then compared again.

## Contract ambiguities (from `ports/rust_blind/NOTES.md`, each with the implementer's choice there)

Rule 3 null vs `{}`; non-object values where objects are listed; registry entries `false`/`{}`; non-string `parent`; what
"differs" means in rule 6; non-array `required_evidence`; non-number floor, huge integer floor, `-0.0` printing;
non-integer `max_steps`; "array" vs "collection" in rule 12; parser behaviour (NaN, duplicate keys, lone surrogates, huge
floats); empty status; canonical JSON escapes; malformed lines. And one inconsistency: the contract's "an integer too large
for a double is ±infinity" is not CPython's behaviour (`float(10**400)` raises), so a literal Python port crashes on a
vector-adjacent input.

## What this does and does not establish

Agreement of four implementations on 4690 + 53 cases, one written with a separate context, is evidence that CONTRACT.md is
implementable as written **on those inputs**. It is not independent validation: all four are the project author's or the
same vendor's, and the frozen vectors are the kernel's output. The missing check remains an implementation by an unaffiliated
person, compared on the supplement and on differential cases.

## Record 2 (2026-12-25): the port was renamed

This document was written when the port lived in `ports/rust`. `main` had meanwhile added its own Rust port there (C7), so
the blind port moved to `ports/rust_blind` in the merge with `main` at `980ded9`; the paths above were updated. The Go
divergences reported above were found in the Go port as it was at `709da9e`. `main` changed that port later (OVF-1).

## Record 3 (2026-12-25): the tool under-counted, and six implementations instead of four

**What was wrong.** `classify()` returned DISAGREE only if *every* implementation had decided. One that refuses malformed
input therefore hid the disagreements among the rest. Found when the run was repeated with a sixth implementation that is
strict about types (`ports/python_independent`, PR #86): the tool reported **0 DISAGREE**, with the known Go divergences still in its
records. The rule now looks only at the implementations that decided. `tests/test_gate_differential.py` has the case the old
rule got wrong.

**The 2026-10-07 run, judged again from its stored records** (`python tools/gate_differential.py --reclassify
results/differential/gate_differential_3000.jsonl`; output in `results/differential/reclassified_2026-12-25.txt`):

| | as reported | corrected |
|---|---|---|
| DISAGREE | 6 | **12** |
| of which fail-open (one says ALLOW, another does not) | 2 | **4** |
| DOMAIN | 1086 | 1080 |
| agree, or nobody decides | 1930 | 1930 |

The two fail-open cases the first report missed are both Go: `min_evidence_quality = true` with quality 0.9, and
`max_steps = true` with `step_count = 2`.

**The same 3022 cases on the merged tree, six implementations** (kernel, verifier, Go, `ports/rust` (C7), `ports/rust_blind`,
`ports/python_independent`; all six print `VERDICT  CONFORMS` on the 4690 vectors):
**10 DISAGREE (4 FAIL-OPEN), 1558 DOMAIN, 1454 agree** (`results/differential/gate_differential_3000_six.{txt,jsonl}`).

| Fail-open input | kernel, verifier, `rust_blind` | Go | `ports/rust` (C7) | `python_independent` |
|---|---|---|---|---|
| `required_evidence = "ab"` | DEFER | **ALLOW** | **ALLOW** | refuses the input |
| `min_evidence_quality = true`, quality 0.9 | DEFER | **ALLOW** | DEFER | refuses the input |
| `max_steps = 2.5`, `step_count = 3` | REFUSE | **ALLOW** | REFUSE | refuses the input |
| `max_steps = true`, `step_count = 2` | REFUSE | **ALLOW** | REFUSE | refuses the input |

- **All four fail-open cases come from the 22 probes the blind Rust implementer wrote by hand. None comes from the 3000
  random mutations.** The other six disagreements are a DEFER against a REFUSE (1) and different reason text (5). So the
  size of a random campaign says little about this class.
- The DOMAIN count grew because `python_independent` declines malformed input that the others judge. It is the only one of the
  six that already does what a rule 0 for sv.gate/1 would require.
- `main`'s large campaigns (LR-001, BT-001) are not affected by this mistake: `experiments/DIFF-001/diff_fuzz.py` compares
  errors as outcomes.

The decision is unchanged: DOCUMENT ONLY for sv.gate/0, EXPERIMENT FIRST for a rule 0 in sv.gate/1. No port was edited to agree.
Self-tested by the author session (Claude, Opus 5.6). Container only; S25 NOT VALIDATED.

### Note, 2026-12-25: 6 of the 1558 DOMAIN cases also contain an ALLOW

DOMAIN means that at least one implementation raised or refused the input and the rest agreed. In 6 of those cases the rest agreed on
**ALLOW**, so "4 FAIL-OPEN" understates the class. From `results/differential/gate_differential_3000_six.jsonl`:

| Input | kernel | verifier | Go, `ports/rust`, `rust_blind` | `python_independent` |
|---|---|---|---|---|
| `capability.parent` deleted | KeyError | ALLOW | **ALLOW** | ALLOW |
| `record.action = -1` | AttributeError | AttributeError | **ALLOW** | refuses the input |
| `required_evidence = null` | TypeError | ALLOW | **ALLOW** | refuses the input |
| `min_evidence_quality = "0.5"` | TypeError | TypeError | **ALLOW** | refuses the input |
| `max_steps = "3"`, `step_count = 5` | TypeError | TypeError | **ALLOW** | refuses the input |
| `policy = []` | ALLOW | ALLOW | **ALLOW** | refuses the input |

An error in the kernel executes nothing, so these are not failures of the Python workflow. They are inputs on which a port that conforms
to every vector would let an action through. The decision above is unchanged: they need the same rule 0.
