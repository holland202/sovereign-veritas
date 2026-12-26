"""NR-1 Amendment 3 (docs/NR1_AMENDMENT3.md): the ledger file changes while a run is in its executor. A ledger object never forgets what it has
seen. Every test here failed on the code at da122ca, except G4 for the anchored ledger. tools/ledger_mutants.py shows that each part is needed."""
import json
import os

import pytest

from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger, fcntl
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import EvidenceRecord, LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

needs_flock = pytest.mark.skipif(fcntl is None, reason="AnchoredFileLedger needs flock")


@pytest.fixture(params=[FileLedger, pytest.param(AnchoredFileLedger, marks=needs_flock)])
def kind(request):
    return request.param


def record(record_id):
    return EvidenceRecord(record_id=record_id, input_digest="d")


def lines(path):
    return path.read_bytes().splitlines(keepends=True)


class World:
    """A workflow on `path` whose executor does `change` to the ledger's files, once, after its effect."""

    def __init__(self, kind, path):
        self.effects, self.change, self.ledger = 0, None, kind(path)

    def observe(self):
        return "o"

    def predict(self, observation):
        return Prediction(value=1)

    def verify(self, observation, prediction):
        return {"status": "PASS"}

    def execute(self, action):
        self.effects += 1
        if self.change is not None:
            change, self.change = self.change, None
            change()
        return "ok"

    def run(self, record_id):
        return EvidenceWorkflow(sensor=self, predictor=self, verifier=self, executor=self, evidence_sink=LedgerSink(self.ledger)).run(
            record_id=record_id, input_digest="d", capability=Capability("p", authorized=True), runtime=RuntimeState("x", "3"),
            action=ActionProposal("p", "t", {}))


def anchor_of(path):
    anchor = path.with_name(path.name + ".anchor")
    return json.loads(anchor.read_text())["count"] if anchor.exists() else None


DAMAGE = {"G1 deleted": lambda path: path.unlink(), "G2 emptied": lambda path: path.write_bytes(b""),
          "G3 cut back by one": lambda path: path.write_bytes(b"".join(lines(path)[:-1])),
          "G3 an older copy": lambda path: path.write_bytes(lines(path)[0])}


@pytest.mark.parametrize("damage", DAMAGE)
def test_g1_to_g3_lost_records_are_noticed_and_never_covered_up(kind, tmp_path, damage):
    path = tmp_path / "ledger.jsonl"
    world = World(kind, path)
    for record_id in ("a", "b", "c"):
        world.run(record_id)
    anchored = anchor_of(path)
    world.change = lambda: DAMAGE[damage](path)
    with pytest.raises(ValueError):
        world.run("r1")
    left = path.read_bytes() if path.exists() else None
    for again in ("r2", "r3"):  # and it keeps refusing, before any effect
        with pytest.raises(ValueError):
            world.run(again)
    assert world.effects == 4
    assert anchor_of(path) == anchored and (path.read_bytes() if path.exists() else None) == left
    with pytest.raises(ValueError):
        world.ledger.append(record("direct"))


@pytest.mark.parametrize("damage", DAMAGE)
def test_a_ledger_whose_only_record_is_lost_is_noticed_too(kind, tmp_path, damage):
    """The ledger was new when it was opened, so there was no anchor to remember."""
    path = tmp_path / "ledger.jsonl"
    world = World(kind, path)
    world.run("r0")
    world.change = lambda: DAMAGE["G1 deleted" if "older" in damage else damage](path)
    with pytest.raises(ValueError):
        world.run("r1")
    with pytest.raises(ValueError):
        world.run("r2")
    assert world.effects == 2


def test_g4_a_second_object_on_the_same_file_does_not_break_the_chain(kind, tmp_path):
    path = tmp_path / "ledger.jsonl"
    world = World(kind, path)
    world.run("r0")
    world.change = lambda: kind(path).append(record("written by the executor"))
    assert world.run("r1").executed and world.run("r2").executed
    expected = ["r0", "written by the executor", "r1", "r2"]
    assert [r.record_id for r in kind(path).all()] == expected == [r.record_id for r in world.ledger.all()]


def test_a_record_id_written_by_another_object_is_refused_before_the_effect(kind, tmp_path):
    path = tmp_path / "ledger.jsonl"
    world = World(kind, path)
    kind(path).append(record("r1"))
    with pytest.raises(ValueError, match="duplicate record_id refused before execution"):
        world.run("r1")
    assert world.effects == 0


@needs_flock
def test_g5_deleting_the_anchor_as_well_does_not_help(tmp_path):
    path = tmp_path / "ledger.jsonl"
    world = World(AnchoredFileLedger, path)
    world.run("r0")
    world.change = lambda: (path.unlink(), path.with_name(path.name + ".anchor").unlink())
    for record_id in ("r1", "r2"):
        with pytest.raises(ValueError):
            world.run(record_id)
    assert world.effects == 2 and not path.exists()


@needs_flock
def test_g6_the_anchor_on_disk_counts_not_the_one_read_at_the_start(tmp_path):
    path = tmp_path / "ledger.jsonl"
    AnchoredFileLedger(path).append(record("r0"))
    early = AnchoredFileLedger(path)
    AnchoredFileLedger(path).append(record("r1"))
    path.write_bytes(lines(path)[0])  # r1 is cut off; `early` has never seen it, but the anchor on disk has
    with pytest.raises(ValueError, match="truncated"):
        early.append(record("r2"))
    with pytest.raises(ValueError, match="truncated"):
        early.contains("r2")
    assert anchor_of(path) == 2 and len(lines(path)) == 1


def test_a_changed_record_is_noticed(kind, tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger, other = kind(path), tmp_path / "other.jsonl"
    ledger.append(record("r0"))
    FileLedger(other).append(record("somebody else's first record"))
    path.write_bytes(other.read_bytes())  # a valid chain, but another one
    with pytest.raises(ValueError):
        ledger.append(record("r1"))
    assert [r.record_id for r in ledger.all()] == ["r0"]  # what was seen is kept


def test_an_unchanged_file_is_not_read_again(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    ledger = FileLedger(path)
    ledger.append(record("r0"))
    monkeypatch.setattr(FileLedger, "_load", lambda self: pytest.fail("read again"))
    ledger.append(record("r1"))
    assert ledger.contains("r1") and os.path.getsize(path) > 0
