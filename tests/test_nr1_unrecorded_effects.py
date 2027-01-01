"""NR-1 (docs/NR1_PREREG.md, docs/NR1_AMENDMENT1.md): while the process keeps running, every effect has its record and the caller is told about it.
The cases are the matrix of tools/nr1_probe.py itself, so there is one definition of them."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import nr1_probe as nr1  # noqa: E402


@pytest.mark.parametrize("name,store", [(name, store) for name, store, _, _ in nr1.variants(nr1.CASES_AFTER_NR2)])
def test_every_cell_of_the_matrix(name, store):
    c = nr1.CASES_AFTER_NR2[name]  # C3 is refused since NR-2; every other case is as registered for NR-1
    seen = nr1.observe({**c["spec"], "store": store})
    assert nr1.matches(seen, c, store), seen


def test_generated_runs_break_no_invariant():
    _, bad, after_effect, carried, _ = nr1.search(range(910001, 910401))
    assert not bad, bad[:3]
    assert sum(after_effect.values()) > 100 and carried > 10  # the search did reach effects, some of them with an odd value


def test_ordinary_records_keep_their_bytes():
    assert nr1.golden() == nr1.GOLDEN


def test_a_plan_counts_the_steps_whose_executor_returns_none():
    assert nr1.plan(None) == nr1.PLANS["after"]


def test_no_nesting_depth_gives_an_effect_without_a_record():
    deepest, lost, runs = nr1.depths()
    assert not lost and runs == [True, False]
    assert set(deepest.values()) == {47}  # record, action and parameters are the first three of the 50 levels


@pytest.mark.parametrize("first", [46, 480])
def test_a_deep_record_cannot_make_a_later_run_lose_its_own(first):
    assert nr1.later_runs(first) == []


def test_the_code_before_the_change_fails_this_matrix():
    code, out = nr1.rerun(["--matrix-only"], files=sorted(os.listdir(nr1.BEFORE)))
    differs = {line.split()[0] for line in out.splitlines() if "DIFFERS" in line}
    assert code == 1 and {"E1", "E3", "K1", "P1", "S1"} <= differs, out[-600:]
