Worked for 5s

### EO-3 A2 — Independent reproduction

Target: [PR #129](https://github.com/holland202/sovereign-veritas/pull/129?utm_source=chatgpt.com), revision `b51ebef`.

Prior-exposure disclosure: I proposed these cases and have already seen the summary results, including the reported S10 outcome of UNKNOWN for the unchanged B event and the refutation of Q4. This is an independent implementation and reproduction exercise, not a blind experiment.

I will keep the author's A2 test implementation and recorded results separate from my own reproduction.

### 1\. Source inspection completed

I retrieved the two required files through GitHub:

* [EO3_PREREG.md — Amendment A2](https://github.com/holland202/sovereign-veritas/blob/b51ebef/docs/EO3_PREREG.md?utm_source=chatgpt.com)

* [Unchanged test_eo3.py](https://github.com/holland202/sovereign-veritas/blob/b51ebef/tests/test_eo3.py?utm_source=chatgpt.com)

The source confirms seven attribution substitutions and four resource substitutions. Each must be evaluated against all 22 cases: eleven original histories, nine new variants and two unchanged-event controls.

That gives 242 substitution-case evaluations, excluding baseline and instrument controls.

### 2\. Source-derived expectations

These are the exact values required by the registration, not independently executed results.

| Substitution | Case        | Required value    |
| ------------ | ----------- | ----------------- |
| S1           | 12a         | B                 |
| S1           | 12b         | A                 |
| S4           | 14a         | A                 |
| S4           | 14b         | A                 |
| S5           | 15a         | A                 |
| S5           | 15b         | A                 |
| S10          | Unchanged B | B (Q4 prediction) |

### 3\. S10 discrepancy analysis

Reading the unchanged source confirms the mechanism behind your reported Q4 refutation.

When S10 forces the resource to name A as the writer, the unchanged B event retains token `gb` but carries writer `A`.

The grant mapping requires:

```python
"gb": ("B", "V1", "open", 0)
```

Consequently, the attribution check rejects that event and returns `UNKNOWN`, rather than `B`.

This explains the reported refutation at the source-code level. It does not constitute independent runtime reproduction.

### 4\. Execution and evidence disclosure

| Activity                        | Status               |
| ------------------------------- | -------------------- |
| Read Amendment A2               | Completed            |
| Read unchanged A1 tests         | Completed            |
| Read effect_observation.py      | Completed            |
| Independently trace S10         | Completed            |
| Build substitution runner       | Not completed        |
| Execute all 242 evaluations     | Not completed        |
| Compare against run1.txt        | Not performed        |
| Read author's A2 implementation | Deliberately avoided |
| Read EO3_RESULTS.md             | Deliberately avoided |

Blocker: Extended execution capability remains temporarily unavailable. I will not substitute manual source tracing for an actual experimental run or manufacture a mismatch count.

Disposition: PR #129 remains unverified. The original files and recorded results remain uncontaminated by further inspection. Nothing has been published, modified or merged.
