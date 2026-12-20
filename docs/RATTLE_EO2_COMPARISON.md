# What does a successful write establish?

**Protocol recorded before the new test was written.** This is a comparison of
claims, not a compiler benchmark, an EO-3 registration or a Rattle integration.
The EO-2 implementation and its existing results were known when designing
these cases. The predictions are deductions from code, not blind forecasts.

## Two specifications

| Question | Evidence | Limit |
| --- | --- | --- |
| What must the program do? | In Rattle's [expression compiler example](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/examples/exprc/README.md#the-top-level-theorem), the generated executable must print the interpreter's result, under the model. | This property concerns output. A downstream device changing state would be a separate claim. |
| What did the observer see? | Sovereign Veritas [EO-2](EO2_RESULTS.md) checks a decision record against before/after snapshots and the expected effect. | The record ID and action digest associate the observation with a request. They do not identify the author of each change inside that window. |

Rattle's [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md#what-a-verified-build-guarantees)
locates I/O guarantees at system calls. Its [language overview](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#how-it-works)
explains the proof obligations and the scope of the backend theorem. An explicit
device model could support a different theorem with additional assumptions.
No Rattle toolchain or proof is used here. No claim about Rattle failing a test follows.

## Paired histories and controls

Base [Sovereign Veritas 2ceaadd4ac](https://github.com/holland202/sovereign-veritas/tree/2ceaadd4aca2f534975ebde085af340c15392619).
Use the existing [default EO-2 checker](../sovereign_veritas/effect_observation.py).
For each isolated history, write the same command bytes to a temporary file,
check the returned byte count and read the command back. Model the target separately.
Hold the synthetic record for A fixed at ALLOW / SUCCEEDED, requesting V1 open.
No Gate, ledger, hardware or actual concurrent process participates.

| History | Target during observation | Expected verdict |
| --- | --- | --- |
| A acts | A opens V1 | OK |
| B acts | A has no effect, B opens V1 | OK |
| No movement | V1 stays closed | NO_EFFECT |
| Already open | V1 stays open | UNOBSERVABLE |
| Other change | V1 and unrelated V2 both open from closed | WRONG_EFFECT |
| Mismatched observation | As in A acts, with a different observation record ID | BINDING_MISMATCH |

Require identical checker inputs in the first two histories despite distinct
writer histories. A failed write, mismatched command, different inputs for
the pair, or any different verdict fails the test. As a sensitivity control,
substitute a checker that always returns OK in a separate run. The four
non-OK cases must fail.

An identical input pair is enough to show why a deterministic checker of
these inputs alone cannot distinguish these two writers. This does not measure
how often such histories occur. A record of who committed a command and a
measurement of physical movement would still answer different questions.

Prepared by ChatGPT (OpenAI) at Chad Holland's request. Self-test design.
No independent validation or endorsement by Anthropic is claimed.

## Measured results • 2026-12-20

[Protocol commit](https://github.com/holland202/sovereign-veritas/commit/af6269712e2f675da7f10dab3c983b3f8a9f8931) · [Test](../tests/test_rattle_eo2_comparison.py)

On Linux x86_64, Python 3.12.16, all five test methods covering the six
histories above passed. The paired histories produced equal checker inputs
and both returned OK. Changing the observer's record ID instead yielded
BINDING_MISMATCH. The successful file writes establish command read-back
within the test process only. The target is an in-memory dictionary.

The always-OK substitution caused exactly four failures (already open,
mismatched observation, no movement, other change). All six existing
test functions in `tests/test_effect_observation.py` also passed when
invoked directly. Only these focused tests ran locally.

From the repository root, reproduce the comparison and its sensitivity check:

```sh
python -m unittest discover -s tests -p test_rattle_eo2_comparison.py -v && python - <<'PY'
import runpy, unittest, io
from unittest.mock import patch
from sovereign_veritas import effect_observation as eo
cls = runpy.run_path("tests/test_rattle_eo2_comparison.py")["CommandAndEffect"]
with patch.object(eo, "check_observed_effect", return_value="OK"):
    result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
failed = sorted(t._testMethodName for t, _ in result.failures)
print("Always OK:",failed)
assert not result.errors and result.testsRun==5 and failed==['test_already_open', 'test_mismatched_observation', 'test_no_movement', 'test_other_change']
tests = runpy.run_path("tests/test_effect_observation.py")
for n, f in tests.items():
    if n.startswith('test_'):
        f()
        print(n, "PASS")
PY
```

**Interpretation.** A correct report of the observed transition can coexist
with uncertainty about who caused it. For a stronger claim, first specify
what evidence distinguishes the two histories, such as a trusted per-writer
commit event. A physical device would still require separate evidence
linking that event to movement. No production behavior changed.
