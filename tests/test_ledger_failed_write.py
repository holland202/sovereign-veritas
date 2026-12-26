"""NR-1 Amendment 2 (docs/NR1_AMENDMENT2.md): one failed ledger write must not cost the records after it. L1 to L3 failed for FileLedger, and L1
for AnchoredFileLedger, on the code at 189516a. tools/ledger_mutants.py shows that each part of the repair is needed."""
import errno
import os

import pytest

from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger, fcntl
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import EvidenceRecord, LedgerSink
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import EvidenceWorkflow

REAL_FSYNC = os.fsync


@pytest.fixture(params=[FileLedger, pytest.param(AnchoredFileLedger, marks=pytest.mark.skipif(fcntl is None, reason="needs flock"))])
def kind(request):
    return request.param


class Mind:
    def __init__(self):
        self.effects = 0

    def observe(self):
        return "o"

    def predict(self, observation):
        return Prediction(value=1)

    def verify(self, observation, prediction):
        return {"status": "PASS"}

    def execute(self, action):
        self.effects += 1
        return "ok"


def run(ledger, record_id, mind):
    workflow = EvidenceWorkflow(sensor=mind, predictor=mind, verifier=mind, executor=mind, evidence_sink=LedgerSink(ledger))
    return workflow.run(record_id=record_id, input_digest="d", capability=Capability("p", authorized=True), runtime=RuntimeState("x", "3"),
                        action=ActionProposal("p", "t", {}))


def half(fd):
    os.ftruncate(fd, os.fstat(fd).st_size - 40)
    raise OSError(errno.ENOSPC, "No space left on device")


def nothing(fd):
    os.ftruncate(fd, 0)
    raise OSError(errno.ENOSPC, "No space left on device")


def not_synced(fd):
    raise OSError(errno.EIO, "Input/output error")


def interrupted(fd):
    REAL_FSYNC(fd)
    raise KeyboardInterrupt


def interrupted_half_way(fd):
    os.ftruncate(fd, os.fstat(fd).st_size - 40)
    raise KeyboardInterrupt


def once(monkeypatch, fault):
    """The next fsync fails as `fault` says; the ones after it work."""
    def fsync(fd):
        monkeypatch.setattr(os, "fsync", REAL_FSYNC)
        return fault(fd)
    monkeypatch.setattr(os, "fsync", fsync)


@pytest.mark.parametrize("fault,error,kept", [(half, OSError, ["r0", "r2"]), (not_synced, OSError, ["r0", "r1", "r2"]),
                                              (interrupted, KeyboardInterrupt, ["r0", "r1", "r2"]),
                                              (interrupted_half_way, KeyboardInterrupt, ["r0", "r2"])], ids=["L1", "L2", "L3", "L1 with Ctrl-C"])
def test_the_records_after_a_failed_write_stay_readable(kind, tmp_path, monkeypatch, fault, error, kept):
    path, mind = tmp_path / "ledger.jsonl", Mind()
    ledger = kind(path)
    run(ledger, "r0", mind)
    once(monkeypatch, fault)
    with pytest.raises(error):
        run(ledger, "r1", mind)
    assert run(ledger, "r2", mind).executed
    assert [r.record_id for r in kind(path).all()] == kept == [r.record_id for r in ledger.all()]


def test_the_very_first_write_may_fail_too(kind, tmp_path, monkeypatch):
    path, mind = tmp_path / "ledger.jsonl", Mind()
    ledger = kind(path)
    once(monkeypatch, half)
    with pytest.raises(OSError):
        run(ledger, "r0", mind)
    run(ledger, "r1", mind)
    assert [r.record_id for r in kind(path).all()] == ["r1"]


def test_l4_a_ledger_that_cannot_be_repaired_stops_the_next_run_before_its_effect(kind, tmp_path, monkeypatch):
    path, mind = tmp_path / "ledger.jsonl", Mind()
    ledger = kind(path)
    run(ledger, "r0", mind)
    monkeypatch.setattr(os, "fsync", not_synced)  # and it stays that way
    with pytest.raises(OSError):
        run(ledger, "r1", mind)
    before = path.read_bytes()
    monkeypatch.setattr(os, "fsync", REAL_FSYNC)
    with pytest.raises(ValueError, match="could not be repaired"):
        run(ledger, "r2", mind)
    with pytest.raises(ValueError, match="could not be repaired"):
        ledger.append(EvidenceRecord(record_id="r3", input_digest="d"))
    assert mind.effects == 2 and path.read_bytes() == before


def test_only_the_bytes_of_the_failed_write_are_cut(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    ledger = FileLedger(path)
    ledger.append(EvidenceRecord(record_id="r0", input_digest="d"))
    before = path.read_bytes()
    once(monkeypatch, half)
    with pytest.raises(OSError):
        ledger.append(EvidenceRecord(record_id="r1", input_digest="d", metadata={"text": "é" * 50}))
    assert path.read_bytes() == before


def test_a_file_that_was_emptied_under_the_ledger_is_not_grown_again(tmp_path, monkeypatch):
    """The file is shorter than where this write began: somebody else changed it. Cutting "back" would fill it with zero bytes."""
    path = tmp_path / "ledger.jsonl"
    ledger = FileLedger(path)
    ledger.append(EvidenceRecord(record_id="r0", input_digest="d"))
    once(monkeypatch, nothing)
    with pytest.raises((OSError, ValueError)):
        ledger.append(EvidenceRecord(record_id="r1", input_digest="d"))
    assert path.read_bytes() == b""
    with pytest.raises(ValueError, match="could not be repaired"):
        ledger.append(EvidenceRecord(record_id="r2", input_digest="d"))


def test_a_ledger_that_could_not_be_opened_is_not_damaged(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    ledger = FileLedger(path)
    ledger.append(EvidenceRecord(record_id="r0", input_digest="d"))
    with monkeypatch.context() as m:
        m.setattr(type(path), "open", lambda *a, **k: (_ for _ in ()).throw(OSError(errno.EMFILE, "Too many open files")))
        with pytest.raises(OSError):
            ledger.append(EvidenceRecord(record_id="r1", input_digest="d"))
    ledger.append(EvidenceRecord(record_id="r1", input_digest="d"))
    assert [r.record_id for r in FileLedger(path).all()] == ["r0", "r1"]
