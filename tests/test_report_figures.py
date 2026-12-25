"""The report's figures and numbers are what the committed result files give (tools/report_figures.py --check)."""
import importlib.util
import json
import os
import re
import shutil

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("report_figures", os.path.join(ROOT, "tools", "report_figures.py"))
rf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rf)


def committed(name):
    return open(os.path.join(rf.OUT, name), encoding="utf-8").read()


def test_committed_figures_match_the_results():
    files = rf.build()
    assert set(files) == set(os.listdir(rf.OUT))
    assert [f for f, body in files.items() if body != committed(f)] == []


def test_a_changed_result_changes_the_figure(tmp_path, monkeypatch):
    """The control: a figure that ignored its source would pass the test above for ever."""
    for name, entry in json.loads(committed("data.json")).items():
        for source in entry["sources"]:
            src, dst = os.path.join(ROOT, source), tmp_path / source
            if os.path.isdir(src):
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, dst)
    monkeypatch.setattr(rf, "ROOT", str(tmp_path))
    assert rf.build()["crash_points.svg"] == committed("crash_points.svg")
    log = tmp_path / "results/ex1/addendum2/campaign_registered.txt"
    text = log.read_text(encoding="utf-8")
    assert text.count("effects=1 final=EFFECT_ATTESTED") > 1
    log.write_text(text.replace("effects=1 final=EFFECT_ATTESTED", "effects=2 final=EFFECT_ATTESTED", 1), encoding="utf-8")
    assert "2 effects" in rf.build()["crash_points.svg"]


def test_a_source_the_pattern_no_longer_fits_stops_the_script():
    with pytest.raises(SystemExit, match="COULD NOT DRAW"):
        rf.every(r"^VERDICT (\d+)$", "no verdict here")
    with pytest.raises(SystemExit, match="COULD NOT DRAW"):
        rf.one(r"^VERDICT (\d+)$", "no verdict here")


def test_a_label_is_escaped():
    card = rf.Card("a < b & c", "how", "d")
    assert "a &lt; b &amp; c" in card.svg("note")


REPORT = os.path.join(ROOT, "docs", "FINAL_REPORT.md")


def test_the_state_diagrams_show_exactly_the_transitions_in_the_code():
    """Section 7 draws the lifecycle. A state or arrow that the code does not have must not be drawn, nor one be missing."""
    from sovereign_veritas import execution
    text = open(REPORT, encoding="utf-8").read()
    drawn = set()
    for block in re.findall(r"```mermaid\nstateDiagram-v2\n(.*?)```", text, re.S):
        drawn |= set(re.findall(r"^\s*(\S+) --> (\S+)$", block, re.M))
    code = {(s or "[*]", d) for s, nexts in execution.TRANSITIONS.items() for d in nexts}
    code |= {(s, "[*]") for s, nexts in execution.TRANSITIONS.items() if not nexts}
    assert drawn == code


def test_the_claim_ledger_in_the_report_is_claims_json():
    text = open(REPORT, encoding="utf-8").read()
    rows = re.findall(r"^\| (C\d+) \| (.*?) \| \S+ ([A-Z ]+) \| (.*) \|$", text, re.M)
    claims = json.load(open(os.path.join(ROOT, "docs", "claims.json"), encoding="utf-8"))["claims"]
    assert rows == [(c["id"], c["claim"].replace("|", "\\|"), c["status"].replace("_", " "), c["gap"].replace("|", "\\|")) for c in claims]
