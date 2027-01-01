# Sovereign Veritas: what the evidence supports, what broke, and what is still open

Research report, 2026-12-25. Branch `ccr-cf971d9c-rz8o5l`, code at `501903a`. Updated 2026-12-26, code at `f4230c7`.

> **This is a research prototype. It is not ready for production, defense or safety-critical use.** Almost all of the evidence is
> self-tested: the same author and AI tools wrote the code, the attacks and the checks. This branch has not run on the phone it is
> built for.

> **Update, 2026-12-26.** More work came after this report. Where it changes a statement, the statement is corrected in place and marked
> (26 Dec). The charts are as they were.
>
> - **NR-1: an action could choose to leave no record.** One invalid character in its parameters was enough: it ran, and only then could the
>   record not be written. The published release and `main` still have this. Fixed on this branch ([results](NR1_RESULTS.md)).
> - **The anchored ledger could cover up a loss** instead of revealing it, when its file was cut back while a process had it open. Same status (NR-1,
>   Amendment 3).
> - **X9 and X10: the workflow can now use the journal, as an option.** With it, no tested crash left an effect without a record, and a deleted
>   journal was noticed. A cheaper method answers the same question ([results](X9_RESULTS.md)).
> - **SQ-1 and SQ-2: a finished reservation could be reopened** and lead to a second effect. No longer ([results](SQ2_RESULTS.md)).
>
> The same limits apply: self-tested, in one container, never on the phone.

**If you have five minutes,** read section 1, then look at five pictures: [the chain of facts](#6-assurance-model),
[the crash table](#7-execution-boundary), [the findings map](#9-findings-and-counterexamples),
[what the test vectors miss](#14-contract-and-oracle-problem) and [what is and is not established](#16-what-is-established).
Every chart is drawn from committed result files by `tools/report_figures.py`, and a test fails if a chart and its file disagree.

| Mark | Meaning in this report |
|---|---|
| 🟢 MEASURED | a committed run shows it |
| 🟡 LIMITED | true, but only inside a stated boundary |
| 🟠 UNDER VALIDATION | a prototype, or a fix that nobody outside has checked |
| 🔴 COUNTEREXAMPLE | a run shows that the claim fails, or the defect is open |
| ⚪ NOT TESTED | no run exists |
| 🔵 EXTERNAL | first reported by someone outside the project |

## 1. Executive summary

Sovereign Veritas (SV) puts a small, deterministic gate between a proposed action and the program that carries it out. The Gate reads
declared evidence and answers ALLOW, DEFER or REFUSE. The decision goes into an evidence package, and a separate program can check
that package later.

One narrow claim holds today, after several breaks were found and fixed. **A separately written verifier can tell whether a recorded package agrees with
itself, and whether its decision is the one the Gate's contract gives for the recorded inputs.** It cannot tell whether those inputs
were true.

- 🟢 **The Gate follows its contract on every input tried inside it.** It passes all 4,690 contract vectors, its checker catches 19 of 19
  planted bugs, and 15.9 million generated inputs gave no disagreement between the Gate and the verifier's own copy of it. One kind of
  input that used to crash it is fixed (OVF-1).
- 🔴 **Passing those vectors does not make an implementation safe.** On 10,000 new inputs, a program that matches all 4,690
  said ALLOW 1,235 times when the real Gate did not.
- 🔴 **The workflow people run by default can cause an effect that no record mentions.** This happened in 2 of 2 crash tests.
- 🟠 **A prototype journal (EX-1) prevents that at all 22 tested crash points.** Since 26 Dec the workflow can use it, as an option: 0 of 2 (X9). A review and a
  second look found 19 defects in the prototype. Of these, 13 are fixed, 2 are fixed in part, and 4 are open or accepted limits.
- 🟡 **A signature stops tampering. It does not stop lying.** Without a signature, 405 of 796 one-field changes to a real package still
  verify. With the signature required, none do.
- 🔴 **The Gate is only as good as what feeds it.** In a simulation, an adapter that just counts readings let 62.2% of unsafe actions
  through when a spoofed sensor had a copy that agreed with it. The Gate was the same in every case.
- 🔴 **Some of the project's own records were wrong,** and this report corrects them. This branch's records said CI passed while one job
  was red. A differential run was first reported with 2 dangerous disagreements when it had 4. A published
  check command had not worked since October. And the README says that the fix release
  `v0.2.1` is tagged, but GitHub has no such tag, so the newest published tag still has two known defects.

Five blockers keep SV in the research profile (section 17).

## 2. Research question

> When software proposes an action, can a small gate and its records keep *allowed*, *sent*, *done* and *observed* apart, so that no
> later reader takes a weaker fact for a stronger one?

| Part of the question | Answer today |
|---|---|
| Does the Gate decide as its contract says? | 🟢 Supported on every input tried inside the contract |
| Can someone else recompute the decision from the record? | 🟢 Supported |
| Does each intent cause at most one effect, and never an unrecorded one? | 🔴 Not by default. 🟠 With the optional journal, at every tested crash point (26 Dec) |
| Is an implementation that passes the contract vectors safe? | 🔴 Refuted |
| Can a record show that an effect really happened? | 🔴 Not by itself. Someone else has to look |
| Do people read the labels correctly, for example CONSISTENT as "not proven true"? | ⚪ Not tested |

## 3. System model

An **intent** is a request to run one command once. The caller supplies the inputs `x` to a decision: the evidence record, the
capability, the capability registry, the runtime values and the policy. The **Gate** `G(x)` returns ALLOW, DEFER or REFUSE with
reasons. An **executor** is any program that can change the world. SV cannot see the world. Only the test harness can, through a file
that plays its part.

| Property | Statement | Status |
|---|---|---|
| P1 Fail closed | `G(x) = ALLOW` only if every condition in `CONTRACT.md` holds for `x` | 🟢 on tested inputs inside the contract |
| P2 Authorized first | a command is dispatched only after an ALLOW on exactly that command | 🟢 in both paths, after the same defect was fixed twice |
| P3 At most once | an intent causes at most one effect, if one call to the executor does | 🔴 workflow without idempotency keys; 🟠 EX-1, while its journal is intact |
| P4 No silent effect | if an effect happened, the record shows a dispatch | 🔴 workflow; 🟠 EX-1 |
| P5 Honest doubt | if the outcome is unknown, the record says so and does not say "failed" | 🟡 only with a key, or in EX-1 |
| P6 Replay | a CONSISTENT package holds the decision that `G` gives for its recorded inputs | 🟢 |

Even if all six held, nothing would follow about whether `x` describes the world, whether the effect was the right one, or whether the
policy is wise. Those need evidence from outside SV.

## 4. Architecture

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 460}}}%%
flowchart TB
  W["WORLD STATE<br/>no authority"]:::out --> O["OBSERVATIONS<br/>no authority: sensors, tools, people"]:::out
  O --> E["EVIDENCE<br/>SV records what the caller declares"]:::rec
  P["PROPOSAL<br/>no authority: a model or a person"]:::out --> G
  E --> G["GATE DECISION<br/>SV controls"]:::ctl
  G -->|"DEFER or REFUSE"| N["Nothing runs"]:::ctl
  G -->|"ALLOW"| Z["AUTHORIZATION<br/>SV controls"]:::ctl
  Z --> D["DISPATCH<br/>SV controls; written to disk first<br/>only in the prototype"]:::pro
  D --> X["EXECUTION<br/>no authority: the executor's own code"]:::out
  X --> F["EXTERNAL EFFECT<br/>no authority"]:::out
  X --> R["EFFECT RECEIPT<br/>prototype: the executor's signed statement"]:::pro
  N --> J["WITNESS / JOURNAL<br/>SV records"]:::rec
  R --> J
  J --> V["VERIFICATION<br/>SV checks the recorded bytes,<br/>never the world"]:::ver
  V -->|"cannot say whether it happened"| I["INDEPENDENT CONFIRMATION<br/>needs an observer that SV does not own"]:::pro
  F -.->|"read back"| I
  classDef ctl fill:#cce3fd,stroke:#1b64be,color:#111111
  classDef rec fill:#d6f3ea,stroke:#0a7f66,color:#111111
  classDef ver fill:#ece6fb,stroke:#6246c4,color:#111111
  classDef pro fill:#fff4d6,stroke:#b07a00,color:#111111,stroke-dasharray:5 3
  classDef out fill:#f1f1f1,stroke:#777777,color:#111111,stroke-dasharray:2 3
```

*Blue: SV controls. Green: SV records. Violet: SV verifies. Yellow: prototype or opt-in. Gray: outside SV's authority.*

| Part | File | State |
|---|---|---|
| Gate | `sovereign_veritas/decision.py` | in use |
| Workflow | `sovereign_veritas/workflow.py` | in use; the journal is optional (26 Dec) |
| Idempotency keys | `sovereign_veritas/idempotency.py` | in use if the caller supplies a key |
| Verifier | `tools/verify_package.py` | in use; imports nothing from the kernel |
| Consumer (acts once per package) | `tools/consumer.py` | in use; accepts only signed packages |
| Execution journal, receipts | `execution.py`, `receipts.py` | prototype (EX-1) |
| Effect observer | `effect_observation.py` | opt-in (EO-2) |

**How it got here.** Dates and commits are from the Git history.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 460}}}%%
flowchart TB
  A["<b>September 2026: build</b><br/>09-23 · Gate kernel · 04299b7<br/>09-25 · packages and verifier · 0e86c65<br/>09-26 · contract and 4,690 vectors · 77a3f4c<br/>09-27 · Go port · 47bd4de<br/>09-27 · consumer · 4240a7b"]
  B["<b>Early October: first breaks</b><br/>10-02 · double effect reproduced · 42ef70a<br/>10-03 · duplicate JSON keys refused · 96aa386<br/>10-04 · idempotency keys · 2b7f8a2<br/>10-05 · vectors shown to be ambiguous · 0b6a7d3"]
  C["<b>7 October: execution boundary</b><br/>EX-1 registered · 9f92326<br/>EX-1 run · 72b3bd2<br/>keys and resource limits · 28391d1<br/>spoofing simulation · 7e24078"]
  D["<b>October to December: main branch</b><br/>10-09 · tag v0.2.0 · ecd4de9<br/>10-09 · attack on the packages · 2e75b0e<br/>10-10 · fixes · 8e831b5<br/>10-20 · outside port · 4fddb8b<br/>11-07 · effect observer · 679b4ce"]
  E["<b>25 December: merge and repair</b><br/>branches merged · d44c378<br/>failing tests first · 3de5715<br/>EX-1 fixes · 501903a"]
  A --> B --> C --> D --> E
  classDef default fill:#f3f7fd,stroke:#1b64be,color:#111111
```

## 5. Trust boundaries

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 460}}}%%
flowchart TB
  subgraph UN["UNTRUSTED"]
    M["A model or person<br/>who proposes"]
    B["Package bytes<br/>from anyone"]
  end
  subgraph DE["TRUSTED / DECLARED"]
    EV["Evidence and<br/>runtime values,<br/>with their labels"]
    KY["Signing key,<br/>allowed-signers file"]
  end
  subgraph IN["SV'S OWN PROCESS"]
    G["Gate"] --> A["Authorization<br/>state"] --> C["Execution<br/>coordinator<br/>(prototype)"] --> J["Journal:<br/>hash chain,<br/>no key"]
  end
  subgraph SR["SELF-REPORTED"]
    X["Executor<br/>and its receipt"]
  end
  subgraph EO["EXTERNALLY OBSERVED"]
    F["External effect"]
    H["Human or operator"]
  end
  subgraph VE["VERIFIED"]
    PV["Package verifier<br/>and witness log"]
    RV["Receipt verifier"]
  end
  NE["NOT ESTABLISHED<br/>that the evidence is true, that the effect<br/>was right, or who typed 'human:'"]
  UN -->|"checked by the Gate,<br/>or by the verifier"| IN
  DE -->|"believed as given"| IN
  IN -->|"dispatch"| SR
  SR -->|"acts on the world"| EO
  SR -->|"signed receipt"| VE
  EO -.->|"only if someone looks"| NE
  VE -.->|"checks records,<br/>not the world"| NE
  style UN fill:#fdecec,stroke:#c03030,color:#111111
  style DE fill:#fff4d6,stroke:#b07a00,color:#111111
  style IN fill:#e6f0fd,stroke:#1b64be,color:#111111
  style SR fill:#fdeee3,stroke:#c2571a,color:#111111
  style VE fill:#ece6fb,stroke:#6246c4,color:#111111
  style EO fill:#f1f1f1,stroke:#777777,color:#111111
  style NE fill:#ffffff,stroke:#c03030,color:#111111,stroke-dasharray:4 3
  classDef default fill:#ffffff,stroke:#888888,color:#111111
```

Three boundaries carry most of the risk:

- **Declared evidence.** The Gate believes the labels it is given. A value nobody declared is filled with a default, and the default
  counts as healthy (section 17, B2).
- **The executor.** Its receipt is signed, which shows whose key signed it. It can still be false.
- **The journal.** Its hash chain has no key. It shows edits, but someone who can write the folder can rebuild it, or cut off the end.

## 6. Assurance model

The main danger is **assurance laundering**: a weak fact passes through several systems and comes out sounding strong. Each arrow below
is a step that people skip in their heads, with the run that shows why they should not.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 460}}}%%
flowchart TB
  A["AUTHORIZED<br/>the Gate said ALLOW on declared inputs"]
  B["DISPATCHED<br/>the order to run was written down"]
  C["EXECUTED<br/>the executor says it ran"]
  D["EFFECT_OCCURRED<br/>the world changed"]
  E["EFFECT_CORRECT<br/>it changed as authorized, and nothing else did"]
  F["EFFECT_ATTESTED<br/>the executor signed a statement about it"]
  G["INDEPENDENTLY_CONFIRMED<br/>someone else looked"]
  H["TRUE"]
  I["SAFE"]
  A ==>|"≠ a crash can come between"| B
  B ==>|"≠ 4 of 22 crash cases: sent, but no effect (EX-1)"| C
  C ==>|"≠ an executor did nothing and was recorded SUCCEEDED (EO-1)"| D
  D ==>|"≠ open_valve was allowed, close_valve happened (EO-1)"| E
  E ==>|"≠ a lying executor's receipt still attests (EX-1)"| F
  F ==>|"≠ receipts caught 2 of 7 attacks, a read-back 6 (EO-2)"| G
  G ==>|"≠ a compromised observer was believed (EO-2)"| H
  H ==>|"≠ a true record of an unwise policy (not tested)"| I
  classDef default fill:#f3f7fd,stroke:#1b64be,color:#111111
  style H fill:#ffffff,stroke:#777777,color:#111111,stroke-dasharray:4 3
  style I fill:#ffffff,stroke:#777777,color:#111111,stroke-dasharray:4 3
```

SV has no state called TRUE or SAFE, and it should not get one. Whether readers keep these steps apart is an open question. No test with
people has been done.

**How far up the evidence ladder is SV?**

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 460}}}%%
flowchart TB
  A["CLAIM<br/>37 in the ledger"]:::yes --> B["SELF-TEST<br/>yes"]:::yes
  B --> C["REGRESSION<br/>yes: Linux, macOS and Windows in CI"]:::yes
  C --> D["MUTATION TEST<br/>yes for the Gate, verifier and journal"]:::yes
  D --> E["ADVERSARIAL PoC<br/>yes, by the author and same-vendor agents"]:::yes
  E --> F["FRESH-CLONE REPRODUCTION<br/>yes, by the project"]:::yes
  F --> G["DIFFERENTIAL IMPLEMENTATION<br/>yes: six, one directed by someone else"]:::yes
  G --> H["INDEPENDENT ORACLE<br/>no: every expected answer comes from this kernel"]:::no
  H --> I["UNAFFILIATED REPRODUCTION<br/>partly: one person, two October commits,<br/>mostly with the project's own tests"]:::part
  I --> J["EXTERNAL REVIEW<br/>partly: two outside readers checked one<br/>finding on paper; no code review"]:::part
  J --> K["PEER REVIEW<br/>no"]:::no
  classDef yes fill:#d6f3ea,stroke:#0a7f66,color:#111111
  classDef part fill:#fff4d6,stroke:#b07a00,color:#111111
  classDef no fill:#fdecec,stroke:#c03030,color:#111111
```

## 7. Execution boundary

This is where a decision meets the world, and where SV was weakest. In today's workflow the effect comes first and the record second,
so a crash in between leaves an effect nobody recorded. The prototype journal writes `DISPATCHED` to disk *before* it calls the
executor. The states and moves below are read from the code (`TRANSITIONS` in `execution.py`), and a test keeps the drawing equal to it.

**Before anything is sent.** Every retry gets a fresh decision.

```mermaid
stateDiagram-v2
  direction TB
  [*] --> RESERVED
  RESERVED --> AUTHORIZED
  RESERVED --> DEFERRED
  RESERVED --> REFUSED
  DEFERRED --> AUTHORIZED
  DEFERRED --> DEFERRED
  DEFERRED --> REFUSED
  AUTHORIZED --> AUTHORIZED
  AUTHORIZED --> DEFERRED
  AUTHORIZED --> DISPATCHED
  AUTHORIZED --> REFUSED
  REFUSED --> [*]
```

**Once DISPATCHED is on disk.** Doubt is a state of its own, and only a person or an observer can resolve it.

```mermaid
stateDiagram-v2
  direction TB
  DISPATCHED --> EFFECT_UNCONFIRMED
  DISPATCHED --> EXECUTOR_ACKNOWLEDGED
  EXECUTOR_ACKNOWLEDGED --> EFFECT_ATTESTED
  EXECUTOR_ACKNOWLEDGED --> EFFECT_UNCONFIRMED
  EFFECT_ATTESTED --> EFFECT_DISPUTED
  EFFECT_ATTESTED --> FINALIZED
  EFFECT_ATTESTED --> INDEPENDENTLY_CONFIRMED
  EFFECT_UNCONFIRMED --> EFFECT_ATTESTED
  EFFECT_UNCONFIRMED --> EFFECT_DISPUTED
  EFFECT_UNCONFIRMED --> INDEPENDENTLY_CONFIRMED
  EFFECT_UNCONFIRMED --> RECONCILED_NO_EFFECT
  INDEPENDENTLY_CONFIRMED --> FINALIZED
  EFFECT_DISPUTED --> INDEPENDENTLY_CONFIRMED
  EFFECT_DISPUTED --> RECONCILED_NO_EFFECT
  RECONCILED_NO_EFFECT --> AUTHORIZED
  RECONCILED_NO_EFFECT --> DEFERRED
  RECONCILED_NO_EFFECT --> REFUSED
  FINALIZED --> [*]
```

*REFUSED and FINALIZED are final. The code has no EFFECT_FAILED, EFFECT_RECEIPT_PENDING or RECONCILIATION_REQUIRED state: a "failed"
report becomes EFFECT_UNCONFIRMED, because it does not show that nothing happened.*

**After a crash,** the last event on disk decides what happens next:

```mermaid
flowchart TB
  S["Restart: what is the last event on disk?"]
  S -->|"nothing"| N["No intent exists yet.<br/>The next submission starts it"]:::ok
  S -->|"RESERVED, DEFERRED<br/>or AUTHORIZED"| R["Nothing was sent.<br/>Decide again, then dispatch once"]:::ok
  S -->|"DISPATCHED"| U["EFFECT_UNCONFIRMED<br/>The executor may have run.<br/>Never sent again automatically"]:::wait
  S -->|"EXECUTOR_ACKNOWLEDGED"| K{"Is the stored<br/>receipt valid?"}
  K -->|"yes"| T["EFFECT_ATTESTED<br/>the executor's claim"]:::ok
  K -->|"no"| U
  S -->|"a half-written line"| X["Refused as corrupt until<br/>a person repairs it (F10)"]:::wait
  S -->|"the end was removed"| Z["Not noticed (F4, open).<br/>Cut back to before DISPATCHED,<br/>the intent runs again"]:::bad
  U -->|"a valid receipt arrives late"| T
  U --> O{"A person or an<br/>observer looks"}
  O -->|"it happened"| C["INDEPENDENTLY_CONFIRMED"]:::ok
  O -->|"it did not"| E["RECONCILED_NO_EFFECT<br/>a new try needs a new decision"]:::ok
  O -->|"accounts conflict"| D["EFFECT_DISPUTED"]:::wait
  classDef ok fill:#e6f0fd,stroke:#1b64be,color:#111111
  classDef wait fill:#fdeee3,stroke:#c2571a,color:#111111
  classDef bad fill:#fdecec,stroke:#c03030,color:#111111
```

![Where a crash leaves the execution journal: 22 crash cases. Before DISPATCHED is written, each finishes with one effect after restart. After it, four cases end with no effect and four with one effect, all marked EFFECT_UNCONFIRMED.](figures/report/crash_points.svg)

The orange cells are the price. When the journal cannot know, it stops and asks, even in the four cases where nothing had happened.

## 8. Verification model

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 460}}}%%
flowchart TB
  B["PACKAGE BYTES"] --> L{"Regular file,<br/>at most 16 MiB?"}
  L -->|"no"| N["COULD NOT LOOK<br/>exit 2, never a verdict"]:::wait
  L -->|"yes"| P["PARSER<br/>refuses duplicate keys, NaN, deep nesting"]
  P -->|"refused"| N
  P --> C["CANONICAL FORM<br/>sorted keys, one spelling"]
  C --> D["DIGEST<br/>every recorded digest is recomputed"]
  D --> G["GATE REPLAY<br/>the decision is recomputed"]
  B --> S["SIGNATURE<br/>covers the exact bytes"]
  D --> W["WITNESS<br/>is this the newest logged package?"]
  G --> R["RESULT<br/>consistency, authenticity and freshness,<br/>each reported on its own"]:::ok
  S --> R
  W --> R
  A["Ambiguity can enter here:<br/>many byte strings share one canonical form,<br/>and other parsers may read duplicates differently"]:::bad -.-> P
  classDef default fill:#f3f7fd,stroke:#1b64be,color:#111111
  classDef ok fill:#d6f3ea,stroke:#0a7f66,color:#111111
  classDef wait fill:#fdeee3,stroke:#c2571a,color:#111111
  classDef bad fill:#fdecec,stroke:#c03030,color:#111111
```

Until 2026-10-03 the verifier accepted duplicate keys, so two readers could see different content in one "consistent" package. That is
closed for packages, and since 2026-12-25 for the journal. For an unsigned package one thing remains: a copy with other spacing or key order
has the same digest. The signature covers exact bytes, and the consumer refuses such a copy as a replay.

![Share of one-field rewrites that still verify. Unsigned: 405 of 796 for the phone's package and 28 of 74 for today's format. Signed: 0 of 796 and 0 of 74.](figures/report/field_rewrites.svg)

| Verification time (30 runs, x86_64 container, Python 3.13, `ac5c6aa`) | Median | Range |
|---|---|---|
| Package in today's format, 1,000 rounds of work | 39.3 ms | 38.4 to 40.7 ms |
| Package from the S25 phone, 200,000 rounds, 68 temperature zones | 89.5 ms | 86.9 to 98.8 ms |

## 9. Findings and counterexamples

"FIXED" means that a test fails on the old code and passes on the new. It does not mean that the whole class of defect is gone: two
serious defects turned up after a review of the same code had finished.

| Finding | What happens | Status |
|---|---|---|
| **Gate and evidence** | | |
| EP-0 | Nine reasons for weak evidence give only five different answers. "Missing" and "never searched" look alike | 🟡 DOCUMENTED LIMIT; every merged case still refuses or defers |
| EP-1 | Of the merged reasons, only "never searched" would change what a caller should do (in a model) | 🟡 DOCUMENTED LIMIT |
| Default runtime values (B2, PV-1) | Values nobody declared count as healthy, and relabeling them as declared still verifies | 🔴 OPEN |
| Fully consistent rewrite | Someone who recomputes every digest can rewrite an unsigned package | 🟡 DOCUMENTED LIMIT; a required signature stops anyone without the key |
| Revoked capability (R1 to R3) | A revoked permission still got ALLOW | 🟡 PARTIALLY FIXED: only when the caller passes the registry |
| OVF-1 | A quality floor too large for a floating-point number crashed the Gate | 🟢 FIXED |
| Issue #5 🔵 | The vehicle check let NaN through, and the consumer accepted a witness log whose first lines were spelled differently from the ones it had seen. Nicholas Kouns reported both | 🟢 FIXED |
| JG-1 🔵 | Five input-handling defects; for example, an unknown status word still allowed a full search. James Greenwood, with Gemini, reported them | 🟢 FIXED; none was on the Gate's decision path |
| **Verification** | | |
| Verifier guards | Removing any one of 29 guards makes a test fail | 🟢 MEASURED |
| Duplicate keys, NaN | 8 of 8 altered packages verified | 🟢 FIXED |
| Canonical form | Several byte strings share one digest | 🟡 DOCUMENTED LIMIT for unsigned packages; closed in the journal (F8) |
| Signer pattern (KL-P5) | A `*` line in the key file made the verdict name someone who had not signed | 🟡 PARTIALLY FIXED: now labelled, still accepted |
| Resource use (RE-1) | A 100 MB package verified using 401 MB of memory | 🟡 PARTIALLY FIXED: packages capped at 16 MiB, the witness log is not |
| Key lifecycle (KL-1) | No revocation and no signing time | 🔴 OPEN |
| SV-ATTACK-001 Q3 | Commands sent were not compared with commands allowed | 🟢 FIXED on `main`; still in the newest published tag |
| **Execution** | | |
| XB-1 🔵 | A repeated id gave two effects and one record; a failed write left an effect with no record. Davorin Popović reported it | 🟡 PARTIALLY FIXED: open for races and lost records without a key |
| XB-2 | An executor that acts and then times out is recorded as FAILED | 🟡 PARTIALLY FIXED: UNKNOWN only when a key is used |
| EO-1, EO-2 | The record repeats what the workflow believes, not what happened | 🟡 PARTIALLY FIXED: an opt-in observer catches 6 of 7 attacks |
| Command changed after ALLOW (SV-ATTACK-001 Q1, N1) | In one test 100 was authorized and 999999 executed. Found on two branches, eleven weeks apart | 🟢 FIXED in both; still in the newest published tag |
| Write-ahead DISPATCHED (EX-1) | At most one effect at all 22 tested crash points | 🟠 UNDER VALIDATION |
| Receipt and attempt binding | A receipt for another command, attempt or key never attests. Any *listed* executor's receipt is accepted, though (F6) | 🟠 UNDER VALIDATION; F6 🔴 OPEN |
| Rules enforced by the journal | The rules first lived only in the coordinator, so other callers could skip them (X7) | 🟢 FIXED; the prediction stays REFUTED |
| **Storage and recovery** | | |
| F4 | Removing the last events goes unnoticed, and the intent can run again | 🔴 OPEN |
| F9 to F12 | See section 10 | mixed |
| Reservation race (SEC-004) | An old worker could overwrite a newer worker's reservation. The failed run went unrecorded for 22 days | 🟢 FIXED in the tested schedules (SEC-005) |
| **Between implementations** | | |
| Go port off the contract | Says ALLOW on four inputs where others refuse or defer; one Rust port does so on one | 🔴 OPEN: the contract does not define these inputs |
| Inputs only some accept (DOMAIN) | First reported as 1,086 cases, corrected to 1,080; now 1,558 with six implementations | ⚪ UNRESOLVED: needs a contract rule |
| The 4,690 vectors | On their own they catch 113 of 349 planted kernel defects | 🟡 DOCUMENTED LIMIT |

## 10. F8–F12 findings

These come from the blind review of the prototype journal. F8 is about how content is spelled, the others about storage and recovery.

| ID | What the review found | Today |
|---|---|---|
| F8 | The journal accepted second spellings of an event and duplicate keys, so two readers could see two histories | 🟢 FIXED. A history now has exactly one byte sequence |
| F9 | An empty journal read as "no journal", so an intent could start over. Temporary files stay after a crash | 🟡 PARTIALLY FIXED. An empty file counts as corrupt; the leftover files remain |
| F10 | A half-written last line stops the intent until a person acts | ⚪ UNRESOLVED. It is the safe side, but there is no repair tool |
| F11 | A frozen process that holds the lock blocks the others with no time limit | 🟡 DOCUMENTED LIMIT. Breaking the lock could cause a second effect |
| F12 | Intent names were not checked and could point outside the journal's folder | 🟢 FIXED |

## 11. EX-1 results

EX-1 asked whether writing DISPATCHED to disk first keeps every crash at one effect or fewer. Eight predictions were committed before
the code existed. Seven held.

| Prediction | Result |
|---|---|
| X1 At most one effect in every crash case | 🟢 HELD, 22 of 22 |
| X2 An effect never ends in a state that denies it | 🟢 HELD |
| X3 The current workflow does leave an effect with no record | 🔴 HELD, 2 of 2: the defect is confirmed |
| X4 No effect without a DISPATCHED event before it | 🟢 HELD, after the first version of this check turned out unable to fail |
| X5 A receipt for something else never attests | 🟢 HELD, 6 of 6 cases |
| X6 A lying executor is attested alone and disputed by an observer | 🟡 HELD: this is the limit of receipts |
| X7 A random search finds no broken rule | 🔴 **REFUTED**, and kept |
| X8 Some crashes end in doubt although nothing happened | 🟡 HELD, 4 of 22: the price of caution |

**What failed.** X7 found that the rules lived in only one of two places. A blind review and a second look then found 19 defects in the
code. Two were serious:

- **N1.** The caller could change a command after it was authorized. A proof of concept authorized 100 and executed 999999, and the
  journal looked valid. All 105 tests, 2,000 random sequences and the review had missed it.
- **N2.** A program named `ssh-keygen`, planted in the current folder, could approve a worthless receipt.

A third (N3) concerns the target phone. As first written, the journal needed hard links, and public bug reports say that Android denies
these to apps. It no longer needs them. That has not been confirmed on the S25.

**After the fixes:** 196 tests pass, 73 of 74 planted defects are caught and the last changes nothing, and two runs of 2,000 random
sequences find no broken rule. The first run of that search did report a violation, which was an error in the search tool. Full account:
[EX1_RESULTS.md](EX1_RESULTS.md).

## 12. Mutation testing

A mutant is a copy of the code with one planted defect. If the tests still pass, they cannot see that defect.

![Planted defects caught. Verifier guards 29 of 29, Gate bugs 19 of 19, signed consumer 3 of 3, effect observer 7 of 7, journal 73 of 74, kernel by the test suite 300 of 349. By the contract vectors alone: contract rules 22 of 23, kernel 113 of 349, wrong Rust variants 1 of 8.](figures/report/planted_defects.svg)

The top half is encouraging, but the same author planted the defects and wrote the tests. The bottom half is the warning. The vectors are
the main check that an outside implementer gets.

![Mutants caught per kernel file, by the whole test suite and by the vectors alone. The vectors catch 92 percent in decision.py and nothing in idempotency.py and workflow.py.](figures/report/mutation_by_file.svg)

A follow-up (BT-002) added tests for the 15 gaps that an input could show, and the suite now catches 316 of 349.

## 13. Differential testing

Six programs implement the same Gate. All six agree on the 4,690 vectors. They were then given 3,022 damaged or borderline inputs.

![Outcome of 3,022 cases: 1,454 same decision, 1,558 some implementations refuse the input while the rest agree, 6 decisions differ without failing open, 4 decisions differ and at least one fails open.](figures/report/differential.svg)

| Input outside the contract's types | Python Gate | Who says ALLOW |
|---|---|---|
| required evidence is the text `"ab"`, not a list | DEFER | Go, one Rust port |
| minimum quality is `true`, quality is 0.9 | DEFER | Go |
| step limit is 2.5, step count is 3 | REFUSE | Go |
| step limit is `true`, step count is 2 | REFUSE | Go |

None of these is a bug in one port, because the contract does not say what to do. It needs a first rule: refuse any member of the wrong
type. The 4 cases also understate the problem. In 6 more, some implementations say ALLOW while others stop with an error or
decline to decide. In one, the step limit is the text `"3"` and the step count is 5: the Go port and both Rust ports say ALLOW, and the
Python Gate stops with an error.

## 14. Contract and oracle problem

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 460}}}%%
flowchart TB
  K["Python kernel<br/>decision.py"]
  K -->|"rules written from the code"| T["CONTRACT.md"]
  K -->|"expected answers generated by the code"| V["4,690 vectors"]
  T --> P["Python verifier, Go, two Rust ports,<br/>one outside Python port"]
  V -->|"CORPUS AGREEMENT:<br/>all conform"| P
  P --> D["Differential testing<br/>10 of 3,022 cases disagree"]
  V --> M["Mutation testing<br/>the vectors catch 113 of 349"]
  D --> Q{"IMPLEMENTATION<br/>CORRECTNESS?"}
  M --> Q
  Q --> O["NOT ESTABLISHED<br/>every expected answer comes from the kernel.<br/>Nobody else has written down<br/>what the right answers are"]:::bad
  O -.->|"missing: an independent oracle"| T
  classDef default fill:#f3f7fd,stroke:#1b64be,color:#111111
  classDef bad fill:#fdecec,stroke:#c03030,color:#111111
```

The loop is the problem. The kernel produced the rules and the expected answers, so agreement shows that the ports match the kernel, not
that the kernel is right. AMB-1 measured how much room the vectors leave:

![A program that matches every vector can still allow unsafe inputs. Worst of five programs: 1,235 of 10,000 inputs with 4,690 vectors, falling to 28 with 5,490 vectors.](figures/report/vector_ambiguity.svg)

More vectors help quickly, but 28 of 10,000 remain after 800 additions. The four programs besides the worst one also allowed unsafe
inputs, between 62 and 423 of them, at the starting point.

## 15. Quantitative results

| Measurement | Result | Where and when | Limit |
|---|---|---|---|
| Damaged copies accepted | 0 of 17,157 truncations, 0 of 200 bit flips | S25 phone, 2026-09-25 and 2026-10-04; container | one package |
| Gate against the verifier's copy | 0 disagreements in 15,920,000 cases | Galaxy S23 Ultra, 2026-10-24, repeated on x86 | the run stopped early when the battery died |
| The same, earlier run | 0 disagreements in 21,361,718 cases | x86 container, 2026-10-22 | generated inputs only |
| Gate against the outside port (DIFF-001) | 8,906 disagreements in 3,360,000 cases | all one overflow defect (OVF-1) | since fixed |
| Memory before the size cap | 100 MB package: 401 MB and 6.22 s | x86 container, 2026-10-07 | now refused |
| Designs that end with the right effect and a true record in all 7 cases (XB-2) | 1 of 5 | x86 container, 2026-10-02 | only where the outside system cooperates |

**Predictions.** Each was committed before its experiment ran. The orange squares are the most useful part of the record.

![73 registered predictions in 12 experiments: 57 held and 16 were refuted. EX-1 X7, HV-1 H2, H3, H5 and H6, and others are named.](figures/report/predictions.svg)

**What feeds the Gate.** HV-1 simulated four ways of turning sensor readings into evidence. In "copied source", one sensor is spoofed and
its copy agrees.

![False ALLOW rates by evidence adapter and condition. The naive adapter allows 41.6 percent when readings are stale, 62.2 percent with a copied source and 87.5 percent with a common cause. Adapters that need distinct kinds of evidence stay at or below 0.1 percent, but hold 41.1 percent of safe actions.](figures/report/false_allow.svg)

Three predictions said that better adapters would reach exactly zero. They did not. The strictest adapters also hold 41.1% of the safe
actions, so the protection has a cost.

**A real sensor changing a real decision.** This was measured on the target phone:

![Temperatures on the S25 at rest and after load. The CPU cores went from 43.6 to 103.8 degrees, above the 95 degree limit, and the decision went from ALLOW to DEFER.](figures/report/thermal.svg)

## 16. What is established

| What SV establishes | What SV does not establish |
|---|---|
| The recorded decision is the one the Gate gives for the recorded inputs | That those inputs were true |
| With a required signature: a listed key signed these exact bytes | When it signed, or that the key was not stolen |
| The package is the newest one in the author's log | What time it was made, or that nothing was left out of the log |
| A consumer acts once per package, and notices a log that was rolled back | Any protection on its first use |
| A declared requirement that is missing stops the action | That an undeclared value is healthy. It is treated as healthy |
| Six implementations give the same answer on 4,690 vectors | That any of them is safe on other input |
| With the journal, on its own or in the workflow (26 Dec): no tested crash caused a second effect or a silent one | The same without the journal, on a phone, or after a power cut |
| A receipt shows which listed key claims the effect | That the effect happened, or that the right executor was asked |
| A read-back of the target caught 6 of 7 attacks on a stand-in | That the observer is honest, or anything about real hardware |
| The tests notice planted defects | That no other defects remain |
| Failed predictions stay in the repository | Independence: one author and one AI vendor judged nearly all of it |

## 17. What is not established

Five blockers stand between SV and even supervised use with real effects. `python tools/open_items.py` measures B1 to B4 again.

| Blocker | Measured today | What would close it |
|---|---|---|
| B1 An effect without a record in the default workflow | 2 of 2 crash cases; 0 of 2 with the optional journal (26 Dec) | a decision: the journal, or a first ledger record, by default |
| B2 Undeclared values count as healthy | ALLOW with two undeclared values; the verifier says CONSISTENT | a new contract version that defers |
| B3 No key revocation, no signing time | the verifier has no option for either | a revocation list and signed checkpoints |
| B4 Input size | packages are capped at 16 MiB; a witness log of any size is still read whole | the same cap for the log |
| B5 No outside review of the EX-1 journal code, and no independent security audit | none exists. Outside people have examined older parts and found real defects (section 23) | a reviewer from outside the project |

**Never tested:** this branch on the S25; loss of power; network file systems; a physical actuator; and whether people understand the
labels. A compromised observer was tried once (EO-2), and it was believed.

## 18. Current threat model

The full model lists 41 threats in [THREAT_MODEL.md](THREAT_MODEL.md). These matter most today, in the order I would fix them.

| Rank | Threat | Who | Today |
|---|---|---|---|
| 1 | T18 A crash leaves an effect with no record | nobody needs to attack | 🔴 OPEN by default; 🟠 closed in tests with the journal (26 Dec) |
| 2 | T23 Undeclared values count as healthy | an honest but hurried integrator | 🔴 OPEN, and silent |
| 3 | T10, T9 A stolen key cannot be revoked without losing every old package | a key thief | 🔴 OPEN |
| 4 | T35, T21, T20 The journal's end can be cut off, its chain has no key, and names in it are only declared | someone who can write the folder | 🟡 the ledger now notices a cut (26 Dec), unless it is cut too; 🟡 limits |
| 5 | T31, T32, T24 Copied, stale or spoofed evidence looks like agreement | someone who controls a sensor | 🔴 OPEN; seen in simulation |
| 6 | T36 A listed executor vouches for work that another was asked to do | a dishonest executor | 🔴 OPEN |
| 7 | T4 A huge witness log is read whole | whoever serves the log | 🔴 OPEN |

Not modelled: power loss, Android storage, several hosts, and a malicious Python or `ssh-keygen`.

## 19. Prior art and the question of novelty

**This project claims no novelty.** The table comes from one search on 2026-12-25, not from a systematic review. For the 2026 preprints
only the abstract, and for some the introduction, was read. The older works were not read again for this report.

| Idea in SV | Existing work | What follows |
|---|---|---|
| A verifier judges evidence for a relying party | [RFC 9334](https://www.rfc-editor.org/info/rfc9334), remote attestation (RATS) | SV's roles are a small case of this architecture |
| Signed statements in a public log | [IETF SCITT architecture](https://datatracker.ietf.org/doc/draft-ietf-scitt-architecture/) (draft) | SV's witness log is simpler and weaker: it is unsigned |
| Living with doubt when there is no shared transaction | Helland, [Life beyond Distributed Transactions](https://queue.acm.org/detail.cfm?id=3025012) | EFFECT_UNCONFIRMED applies this |
| Several versions are not independent | [Knight and Leveson, 1986](https://doi.org/10.1109/TSE.1986.6312924) | the reason six agreeing ports prove little |
| Who says what the right answer is | [Barr et al., 2015](https://doi.org/10.1109/TSE.2014.2372785), the oracle problem | section 14 is an instance of it |
| A decision recorded before permission, checkable offline | [CATP](https://arxiv.org/abs/2609.38223) (2026) | very close to SV's package, with the same stated limit: it does not prove execution |
| A contract for the step from intent to execution | [EBL-Core](https://arxiv.org/abs/2609.11596) (2026) | very close: a separate verifier, replay and one-time grants |
| Fixed rules over typed evidence for agents | [VeriWeave Govern](https://arxiv.org/abs/2609.37457) (2026) | a broader evaluation than SV's, including blinded human annotators |
| Reserve, then act; doubt after a crash | [CapProof](https://arxiv.org/abs/2612.28569) (2026) | the same position as EX-1: authorize at most once, no promise of exactly one effect |
| A tamper-evident record outside the agent's reach | [Tracekit](https://arxiv.org/abs/2609.35659) (2026) | SV's journal is still within reach of whoever runs it |

An earlier comparison with an individual IETF draft found 8 points that conform, 4 that differ, 1 the draft does not cover and 1 beyond it
([IETF_MAP_RESULTS.md](IETF_MAP_RESULTS.md)).

What may be worth offering others is the record of failure: how much a passing test corpus hides, how one defect returned on another
branch, and which label failed under which attack. Whether that is new needs a proper literature review.

## 20. Remaining research questions

Each thing that is better established raises a question that is not.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 460}}}%%
flowchart LR
  subgraph L["BETTER ESTABLISHED"]
    A["The Gate follows<br/>its contract"]
    B["Anyone can recompute<br/>the decision"]
    C["Signed packages<br/>resist tampering"]
    D["With the journal,<br/>tested crashes cause<br/>at most one effect"]
    E["A read-back of the<br/>target catches most<br/>false reports"]
  end
  subgraph R["STILL UNRESOLVED"]
    A2["Is the contract right?<br/>Who else can say?"]
    B2["Do people read<br/>CONSISTENT as 'true'?"]
    C2["What happens when<br/>the key is stolen?"]
    D2["Does it hold on the phone,<br/>and after a power cut?<br/>Should it be the default?"]
    E2["Who checks<br/>the observer?"]
  end
  A --> A2
  B --> B2
  C --> C2
  D --> D2
  E --> E2
  style L fill:#e8f7f1,stroke:#0a7f66,color:#111111
  style R fill:#fdf0e6,stroke:#c2571a,color:#111111
  classDef default fill:#ffffff,stroke:#888888,color:#111111
```

| Next experiment | Question | State |
|---|---|---|
| X9 | With the journal connected, does the workflow still leave an effect with no record? | run 26 Dec: 0 of 2, and 0 of 400 random trials |
| X10 | Does a digest kept outside the journal reveal every cut-off end? | run 26 Dec through the workflow: 11 of 11 cuts refused |
| HV-1b | Do two stricter adapter rules close the gap that HV-1 found? | planned, to be registered first |
| Contract rule 0 | Do independent ports agree once wrong types are refused? | proposed |
| Label test | What do readers conclude from CONSISTENT, SIGNED or ATTESTED? | proposed; needs people |
| Phone run | Does this branch work on the S25? | ready: section 21 |

## 21. Reproduction instructions

Run these one at a time, on Linux or in Termux. They need Python 3.10 or later, Git and OpenSSH (in Termux:
`pkg install python git openssh`). They were run in a Linux container, not yet on a phone.

```bash
git clone -b ccr-cf971d9c-rz8o5l https://github.com/holland202/sovereign-veritas
cd sovereign-veritas
python -m pip install -e ".[test]"
python -m pytest -q
python tools/gate_contract.py --check kernel
python tools/open_items.py
python tools/ex1_campaign.py
python tools/package_recovery_sim.py evidence/device/sv_package_de9fee31b190.json --legacy
python tools/report_figures.py --check
```

| Command | Expected |
|---|---|
| `pytest` | no failures. In the container: 1,072 passed, 1 skipped (2026-12-26, Linux x86_64, Python 3.13). Some tests skip where a tool is missing |
| `gate_contract.py` | `VERDICT  CONFORMS` |
| `open_items.py` | `VERDICT  8 of 8 probes ran`, with the blockers listed as STILL OPEN |
| `ex1_campaign.py` | `6 of 6 as registered` |
| `package_recovery_sim.py` | 0 truncations and 0 bit flips accepted |
| `report_figures.py` | every file matches the results |

To see whether a phone denies hard links, run this in an empty folder. A `PermissionError` confirms the reason for fix N3.

```bash
python -c "import os; open('a','w').close(); os.link('a','b')"
```

**Continuous integration, looked up on 2026-12-25.** All workflows were read, not only the test workflow.

| Commit | Passed | Cancelled | Not finished | Failed |
|---|---|---|---|---|
| `b200eb0` differential recount | 65 | 3 (macOS) | 0 | 0 |
| `501903a` EX-1 fixes: the code this report describes | 58 | 0 | 9 | 0 |
| `ac5c6aa` documents and the blocker probe | 55 | 0 | 11 | 0 |

The unfinished jobs are waiting for macOS machines, and at `ac5c6aa` two mutation runs are still going. At `501903a` every Linux and Windows
job passed. For the newest state, open the Actions page of the repository.

## 22. Claim ledger

Generated from [claims.json](claims.json), and a test keeps it equal. The full matrix, with the evidence, the oracle and the way each claim can
fail, is [CLAIMS_MATRIX.md](CLAIMS_MATRIX.md). Everything is self-tested unless the matrix says otherwise.

| ID | Claim | Status | Still missing |
|---|---|---|---|
| C01 | Within CONTRACT.md the Gate is fail closed: its ALLOW set equals the fail-closed specification | 🟢 MEASURED | the spec and the Gate share an author |
| C02 | The kernel and the verifier decide identically on all 4690 contract vectors | 🟢 MEASURED | the vectors are generated from the kernel: a regression pin, not an independent oracle |
| C03 | An implementation written from CONTRACT.md alone conforms (Rust port) | 🟢 REPRODUCED | not independent judgment |
| C04 | The frozen vectors leave vocabulary words and rounding ties unpinned; the 53-case supplement pins them | 🟢 MEASURED | the supplement is written from four-way agreement, not from an outside oracle |
| C05 | Beyond the contract, ports/go fails open on four undefined input types, and ports/rust (C7) on one of them | 🟢 MEASURED | sv.gate/1 rule 0 is EXPERIMENT FIRST |
| C06 | A CONSISTENT package agrees with itself and with the documented Gate; every inconsistent rewrite is caught after a full reseal | 🟢 MEASURED | CONSISTENT is not TRUE |
| C07 | Every verifier guard is load-bearing | 🟢 MEASURED | 29 of 29 in CI at b200eb0; it shows that each guard is tested, not that the guards are complete |
| C08 | The set of fields a signature-less attacker can rewrite undetected is pinned exactly | 🟢 MEASURED | timestamps, uncertainty and record ids stay rewritable unsigned |
| C09 | authenticity=SIGNED means a key in today's allowed-signers file signed these exact bytes; no signing time; revocation lists ignored | 🟢 MEASURED | key lifecycle (B3) |
| C10 | A signature matched only through an allowed-signers pattern is labelled with the pattern | 🟢 MEASURED | pattern entries are still accepted |
| C11 | Freshness is order among packages the author logged, in a log the relying party pulled | 🟢 MEASURED | unsigned log, no clock, first use |
| C12 | The consumer refuses a replay (including byte-rewritten copies) and a rolled-back log after first use | 🟢 MEASURED | first use is unprotected |
| C13 | Concurrent consumers do not double-accept, and a killed lock holder does not block the next consumer | 🟢 MEASURED | Windows locking path not exercised on a desktop |
| C14 | Strict parsing: duplicate keys, NaN/Infinity, overflowing numbers and deep nesting are COULD NOT LOOK, never CONSISTENT | 🟢 MEASURED | EvidenceRecord still persists NaN |
| C15 | Memory exhaustion is COULD NOT LOOK (exit 2) in the verifier and the consumer | 🟢 MEASURED | Android's memory killer is not tested |
| C16 | The verifier and the consumer refuse a package over 16 MiB for its size | 🟢 MEASURED | B4: a witness log has no size limit. This claim was NOT_SUPPORTED until the SEC-1 port |
| C17 | EvidenceWorkflow causes at most one effect per intent and never an effect without a record | 🔴 NOT SUPPORTED | B1: true only with the optional journal (C38). Making one of the two methods the default is an open decision |
| C18 | The EX-1 coordinator keeps every tested crash case at effects <= 1, with DISPATCHED durable before the executor runs | 🟢 MEASURED | the coordinator alone still runs again after someone removes the journal's last events (T35); the joined workflow notices (C38) |
| C19 | EX-1 X7: the registered fuzz run finds no invariant violation | 🔴 REFUTED | kept as refuted; the post-fix runs are confirmations, not the registered test |
| C20 | The EX-1 journal itself enforces each transition's evidence, on write and on read | 🟢 MEASURED | actors declared; on read a receipt's signature is not checked; the executor that signed is not compared with the one asked (T36) |
| C21 | Receipts for another command, authorization or attempt, in the wrong namespace, or from an unknown key never attest | 🟢 MEASURED | — |
| C22 | An effect receipt proves the effect happened | 🔴 NOT SUPPORTED | needs an independent observer |
| C23 | Authorization changes are ledgered before the registry mutates; failed custody leaves the registry unchanged | 🟢 MEASURED | R1: before ca8ba8b the registry did not decide |
| C24 | A ledgered revocation reaches the decision when a registry is configured | 🟢 MEASURED | callers who pass no registry |
| C25 | Runtime values nobody declared are not counted as healthy | 🔴 NOT SUPPORTED | B2 |
| C26 | The kernel imports only the standard library; the verifier and the consumer import nothing from the kernel | 🟢 MEASURED | — |
| C27 | The scanners used can detect planted vulnerabilities | 🟢 MEASURED | secret scanning not tested |
| C28 | EX-1's execution journal works on Windows | 🟢 OBSERVED | CI logs are GitHub's, not stored in the repository; the lease and the directory fsync behave differently on Windows (docs/EX1_RESULTS.md, addendum 2) |
| C29 | The vehicle check keeps a simulated copter inside its fence under GPS spoofing | 🔴 REFUTED | not for GNSS-contested use |
| C30 | This week's changes (custody to supply chain) were reproduced by someone else | ⚪ NOT ESTABLISHED | B5 |
| C31 | The command that EX-1 executes is the command that was authorized | 🟢 MEASURED | an executor that reads its inputs from elsewhere |
| C32 | A tampered EX-1 journal is always detected (invariant I10 as registered) | 🔴 REFUTED | the chain alone does not detect it; the joined workflow does, through the ledger, unless both are cut back (C38) |
| C33 | Conforming to all 4690 vectors shows that an implementation is safe | 🔴 REFUTED | 28 of 10000 remain after 800 added vectors, which are not adopted |
| C34 | The kernel and the verifier's own Gate agree on inputs outside the vectors | 🟢 REPRODUCED | generated inputs only; the third participant (PR #86) disagreed 8906 times until OVF-1 was fixed |
| C35 | Adapters that ignore provenance turn copies or stale readings into corroboration, and the Gate then ALLOWs | 🟡 MODEL DEPENDENT | a simulation: adapter contract HV-1b is not run |
| C36 | An independent read-back of the target closes the gap between record and effect | 🟡 MODEL DEPENDENT | opt-in; no real hardware |
| C37 | This branch's CI was green while its records said so | 🔴 REFUTED | all workflows are read now, not only `tests` |
| C38 | With a journal, EvidenceWorkflow causes at most one effect per key, every effect has exactly one ledger record after recover(), and a cut-back journal is refused, in every tested crash case | 🟢 MEASURED | optional; never on the S25; no power loss; journal and ledger cut back together go unnoticed; one of 16 predictions refuted; as first stated it was wrong until NR-2: metadata given as pairs could hide a lost effect from recover() |
| C39 | While the process keeps running, one run at a time, EvidenceWorkflow leaves no effect without a record unless the ledger write fails, is interrupted, or is handed off as a function or thread that nothing recognises | 🟢 MEASURED | not in the published v0.2.0; the cases are the author's; stated without its last exception until NR-2, which refuted it (an async sink: 1 effect, 0 records) |
| C40 | A COMPLETED reservation cannot be reopened, and a claim's name is synced to disk | 🟢 MEASURED | a caller without the token can still free a key that is held, now visibly; no real power loss |
| C41 | A component's promise (async, yield, a future) is not recorded as SUCCEEDED or taken for a reservation or a record, and a caller cannot set the nine metadata fields that Sovereign Veritas writes | 🟢 MEASURED | not in the published v0.2.0; a returned function, a started thread or a task queue's handle is not recognised; SUCCEEDED does not prove the effect (EO-1) |

## 23. Conclusion

SV can already answer one question well: *does this record agree with itself and with the rules it names?* That is useful, and narrower than
it sounds. The hard part is the step into the world, and there the default workflow is still weaker than the journal it can now use.

The most valuable result is a method that keeps catching its author. Sixteen of the 73 predictions charted above failed, one serious defect came back on a second
branch, and a red build was reported as green. Each is in the record, because the repository compares what was claimed with what ran.

The next step that would change the most is not more code. It is one person from outside the project attacking `execution.py`, with the
threat model as a map.

**What was done on this branch**

1. Brought 252 commits of `main` together with this branch, and fixed two defects that only the merge revealed.
2. Built the write-ahead journal with signed receipts (EX-1), its crash campaign and its random search.
3. Had it reviewed blind, then fixed 13 of 19 defects and 2 more in part, each with a test that failed first.
4. Measured key handling (KL-1) and resource use (RE-1), and fixed what could be fixed.
5. Simulated spoofed, stale and copied evidence in four domains (HV-1).
6. Had a Rust port written blind from the contract, and compared six implementations.
7. Built an audit for tests that cannot fail (TVA-1).
8. Made revocations reach the decision.
9. Tested the security scanners with planted defects, and checked that all 43 CI actions are pinned to exact commits.
10. Wrote the threat model, the claim ledger, the production gap analysis and a tool that measures the open blockers again.
11. Corrected wrong statements in the project's own records, and repaired a published command that had stopped working.
12. (26 Dec) Found and closed nine ways to act without a record while the process keeps running (NR-1), one of them open to whoever proposes the action,
    and a way in which the anchored ledger hid lost records.
13. (26 Dec) Joined the journal to the workflow, compared it with the cheapest alternative, and made the ledger notice a cut-back journal (X9, X10).
14. (26 Dec) Made the reservation store's finished keys final, and checked the six points of a pasted review against the code (SQ-2).

**Provenance.** Designed, built, tested, judged and written by Claude (Anthropic, Opus 5.5 and Opus 5.6). Claude subagents reviewed EX-1 and
wrote one Rust port → human validation: not performed → direction and responsibility: Chad Holland. Human review level: direction only.
Outside contributions: Nicholas Kouns (issue #4, with Grok: eleven accepted breaks; issue #5: two code defects), Davorin Popović (XB-1),
James Greenwood with Gemini (five input-handling defects, JG-1), Putluru Sandeep with OpenAI Codex (the outside Python port), Amos Tipton
(reproduction of two October commits), and Daria Lepikhina and FactNotebook (readings of XB-1). None of them has endorsed this report.

**Corrections, 2026-12-25.** The first version of this report left out Nicholas Kouns and James Greenwood, whose findings were reproduced
and fixed. Blocker B5 said that no independent review of the execution code existed. That holds for the EX-1 journal only: Davorin
Popović's review covered the older workflow. The summary also worded the 1,235 figure so that it could be read as a share of the inputs the
Gate does not allow. It is a count out of 10,000 new inputs, whatever the Gate
says about them.

*Vincit Omnia Veritas.*
