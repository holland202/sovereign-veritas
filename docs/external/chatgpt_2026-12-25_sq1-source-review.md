# ChatGPT: source review that led to SQ-1 (2026-12-25)

> **Author: ChatGPT** (OpenAI), received 2026-12-25 via Chad Holland. **Source review only; it ran nothing.** Kept verbatim
> below the line, with one omission: section 5, an instruction block addressed to Claude, is not reproduced. The
> "My verification" column arrived empty.
>
> sha256 of the full text received, including section 5: `45276926d4f762784c5745d995c634fd721ca540c94b2c4e202fc6644d82b6c3`
>
> Each finding is sorted into known or new in [`docs/SQ1_RESULTS.md`](../SQ1_RESULTS.md).

---

Worked for 20s

Chad, I've now directly inspected the public Sovereign Veritas repository through GitHub. Claude's principal findings are correct, but I've identified additional issues worth investigating before you authorize the next phase.

### 1\. Independent source inspection

| Claude's finding                    | My verification |
| ----------------------------------- | --------------- |
| Durable reservation already exists  |                 |
| Reservation occurs before execution |                 |
| Cross-process locking exists        |                 |
| Expired reservations remain refused |                 |
| Idempotency key is optional         |                 |
| README contradicts itself           |                 |
| 542 passed, 50 skipped              |                 |
| EO-3 amendment A2                   |                 |

Source files inspected:

* [workflow.py](https://github.com/holland202/sovereign-veritas/blob/main/sovereign_veritas/workflow.py?utm_source=chatgpt.com)

* [idempotency.py](https://github.com/holland202/sovereign-veritas/blob/main/sovereign_veritas/idempotency.py?utm_source=chatgpt.com)

* [README.md](https://github.com/holland202/sovereign-veritas/blob/main/README.md?utm_source=chatgpt.com)

### 2\. The architectural weakness

Current execution path, reconstructed from workflow.py.

The workflow contains this conditional:

```python
if idempotency_key is not None:
    holder_token = self.reservations.reserve(
        idempotency_key, lease_s
    )
```

Execution follows regardless of whether a key was supplied.

That means the protection is conditional rather than an enforced execution invariant. The code itself acknowledges that the remaining record-ID check does not close concurrent execution races or failures to record an effect.

### 3\. Additional findings from my inspection

These are source-level findings and research hypotheses, not experimentally reproduced failures.

| Finding                    | Significance                                                                                                                                  |
| -------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| Optional reservation store | A supplied key does not necessarily imply persistent storage.                                                                                 |
| In-memory reservations     | Reservation state does not survive process restart.                                                                                           |
| Caller-generated keys      | Different keys for the same logical intent defeat deduplication.                                                                              |
| Directory synchronization  | File contents are synchronized using fsync, but directory metadata is not explicitly synchronized. Power-loss durability needs investigation. |
| Optional holder tokens     | Reservation transition methods accept calls without a holder token.                                                                           |
| Release authority          | The release method records an identity but does not itself authenticate that identity.                                                        |
| Target-side fencing        | Late holders can be recorded, but the reservation mechanism cannot itself prevent their external effects.                                     |

Some of these limitations are already acknowledged in the source. Claude should distinguish previously documented limitations from genuinely new findings.

### 4\. What I recommend testing

The experiment should distinguish three separate properties:

\\text{Safety: } N_{\\text{effects}}(i)\\leq 1\\text{Liveness: } N_{\\text{effects}}(i)\\geq 1\\text{Exactly-once: } N_{\\text{effects}}(i)=1

Where represents a logical action intent.

Preventing duplicate execution does not guarantee successful execution. The experiment must measure both.

| Experimental condition           | Predicted result — not tested                    |
| -------------------------------- | ------------------------------------------------ |
| No reservation key               | Duplicate effects possible                       |
| Stable key with persistent store | Duplicate effects refused under ordinary retries |
| Stable key with memory store     | Protection lost after restart                    |
| Fresh key per retry              | Logical duplicate effects possible               |
| Reservation disabled in control  | Duplicate effects detected                       |
| Crash before dispatch            | Possible unresolved reservation                  |
| Crash after dispatch             | Effect status may remain UNKNOWN                 |
| Evidence recording failure       | Effect and evidence may diverge                  |

*[Section 5 omitted: see the note above the line.]*

### Verification status

My recommendation is to approve the bounded experiment, not the architectural changes yet.

I performed a read-only source inspection. I did not modify the repository, run its tests, verify the exact commit Claude reported, or independently reproduce the 542 passing tests. The engineering directive and EO-3 amendment remain unresolved.

The additional findings above should be treated as candidates for falsification, not established vulnerabilities.
