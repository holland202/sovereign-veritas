"""tools/gate_differential.py: what counts as a disagreement (docs/DIFFERENTIAL_RESULTS.md, Record 3)."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gate_differential", ROOT / "tools" / "gate_differential.py")
gd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gd)

ALLOW, DEFER, DEFER2 = ("ALLOW", []), ("DEFER", ["missing_required_evidence:a"]), ("DEFER", ["something_else"])
REFUSED, RAISED = ("REFUSED_INPUT", []), ("RAISE:TypeError", [])


@pytest.mark.parametrize("row,kind,opened", [
    ([ALLOW, ALLOW, ALLOW], None, False),
    ([DEFER, ALLOW, DEFER], "DISAGREE", True),
    ([DEFER, DEFER2, DEFER], "DISAGREE", False),            # same word, different reasons
    ([DEFER, ALLOW, REFUSED], "DISAGREE", True),            # the case the first version reported as DOMAIN
    ([RAISED, DEFER, ALLOW, REFUSED], "DISAGREE", True),
    ([DEFER, DEFER, REFUSED], "DOMAIN", False),
    ([ALLOW, REFUSED, RAISED], "DOMAIN", False),
    ([REFUSED, RAISED], None, False),                       # nobody decided
])
def test_a_refusing_implementation_does_not_hide_a_disagreement(row, kind, opened):
    assert gd.classify(row) == kind
    assert gd.fail_open(row) is opened
