"""X9 (docs/X9_PREREG.md): the execution journal joined to EvidenceWorkflow. tools/x9_joined.py is the registered experiment (POSIX);
these tests cover the same guards on every platform, one at a time, and tools/x9_mutants.py shows that each guard is needed."""
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from sovereign_veritas.anchored_file_ledger import AnchoredFileLedger
from sovereign_veritas.capability import Capability
from sovereign_veritas.evidence import EvidenceRecord, LedgerSink
from sovereign_veritas.execution import CONTEXT_KEYS, ExecutionCoordinator, ExecutionJournal, IllegalTransition, JournalCorrupt, digest
from sovereign_veritas.file_ledger import FileLedger
from sovereign_veritas.idempotency import MemoryReservations, ReservationRefused
from sovereign_veritas.interfaces.contracts import ActionProposal, Prediction
from sovereign_veritas.runtime import RuntimeState
from sovereign_veritas.workflow import JOURNAL_SCOPE, EvidenceWorkflow

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
posix = pytest.mark.skipif(os.name != "posix", reason="AnchoredFileLedger needs flock")


class Mind:
    def observe(self):
        return "o"

    def predict(self, observation):
        return Prediction(value=1, uncertainty=0.1)

    def verify(self, observation, prediction):
        return {"status": "PASS"}


class Executor:
    """Counts its effects; `during` runs inside the call, after the effect."""

    def __init__(self, during=None):
        self.effects, self.during = [], during

    def execute(self, action):
        self.effects.append(action)
        return self.during() if self.during else "ok"


class Place:
    """One journal directory and one ledger, reopened for every workflow like a new process would."""

    def __init__(self, d, ledger=FileLedger):
        self.journal_dir, self.ledger_path, self.ledger = d / "journal", d / "ledger.jsonl", ledger

    def journal(self, **kw):
        return ExecutionJournal(self.journal_dir, **kw)

    def workflow(self, executor=None, sink=None, **journal):
        return EvidenceWorkflow(sensor=Mind(), predictor=Mind(), verifier=Mind(), executor=executor or Executor(),
                                evidence_sink=sink or LedgerSink(self.ledger(self.ledger_path)), journal=self.journal(**journal))

    def records(self):
        return self.ledger(self.ledger_path).all()

    def events(self, key="K"):
        journal = self.journal()
        return journal.events(journal.intent_id(*JOURNAL_SCOPE, key))

    def path(self, key="K"):
        journal = self.journal()
        return journal.path(journal.intent_id(*JOURNAL_SCOPE, key))


@pytest.fixture
def place(tmp_path):
    return Place(tmp_path)


def run(workflow, record_id="r1", key="K", **kw):
    kw = {"input_digest": "d", "metadata": None, "authorized": True, **kw}
    return workflow.run(record_id=record_id, input_digest=kw["input_digest"], capability=Capability("pay", authorized=kw["authorized"]),
                        runtime=RuntimeState("x", "3"), action=ActionProposal("pay", "transfer", {"n": 1}), metadata=kw["metadata"],
                        idempotency_key=key)


def note(record):
    return record.metadata["execution_journal"]


# ---- the ordinary run -----------------------------------------------------------------------------------------------------------
def test_the_dispatch_is_on_disk_before_the_executor_is_called(place):
    seen = []
    executor = Executor(lambda: seen.extend(e["to"] for e in place.events()))
    result = run(place.workflow(executor))
    assert seen == ["RESERVED", "AUTHORIZED", "DISPATCHED"]
    assert result.executed and [e["to"] for e in place.events()] == [*seen, "EFFECT_UNCONFIRMED"]


def test_the_record_and_the_journal_name_each_other(place):
    result = run(place.workflow())
    [record], events = place.records(), place.events()
    assert record.to_dict() == result.evidence.to_dict()  # the first record: nothing before it in the chain
    assert dict(note(record)) == {"intent": events[0]["intent"], "attempt_id": events[2]["attempt_id"], "state": "EFFECT_UNCONFIRMED", "seq": 3,
                                  "head": events[3]["event_digest"]}
    assert record.metadata["execution_status"] == "SUCCEEDED" and record.metadata["idempotency_key"] == "K"
    stored = events[1]["detail"]["authorization"]
    assert stored["record_id"] == "r1" and stored["decision"] == "ALLOW" and digest(stored) == events[1]["detail"]["authorization_digest"]


def test_a_repeat_is_refused_and_records_nothing(place):
    run(place.workflow())
    executor = Executor()
    with pytest.raises(ReservationRefused, match="EFFECT_UNCONFIRMED: refused before execution"):
        run(place.workflow(executor), "r2")
    assert not executor.effects and len(place.records()) == 1


def test_a_refused_decision_leaves_the_key_free(place):
    assert not run(place.workflow(), authorized=False).executed
    assert place.events() == [] and run(place.workflow(), "r2").executed


@pytest.mark.parametrize("error", [RuntimeError("boom"), KeyboardInterrupt(), RuntimeError("bad \udcff")], ids=["error", "interrupt", "odd text"])
def test_whatever_the_executor_raises_is_recorded_and_raised(place, error):
    def fail():
        raise error
    executor = Executor(fail)
    with pytest.raises(BaseException) as e:
        run(place.workflow(executor))
    assert e.value is error and len(executor.effects) == 1
    [record] = place.records()
    assert record.metadata["execution_status"] == "UNKNOWN" and record.metadata["execution_error"]
    assert place.workflow().recover() == [] and place.events()[-1]["to"] == "EFFECT_UNCONFIRMED"
    with pytest.raises(ReservationRefused):
        run(place.workflow(), "r2")


# ---- a real process death ----------------------------------------------------------------------------------------------------------
DIES = """
import os, sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], os.path.join(sys.argv[1], "tests")]
from test_x9_joined import Executor, LedgerSink, Place, run
place, where = Place(Path(sys.argv[2])), sys.argv[3]
class Sink(LedgerSink):
    def record(self, record):
        if where == "before the ledger write": os._exit(9)
        super().record(record)
        if where == "after the ledger write": os._exit(9)
def die(): os._exit(9)
run(place.workflow(Executor(die if where == "in the executor" else None), Sink(place.ledger(place.ledger_path))))
"""


@pytest.mark.parametrize("where,before", [("in the executor", 0), ("before the ledger write", 0), ("after the ledger write", 1)])
def test_an_effect_whose_process_died_gets_exactly_one_record(place, tmp_path, where, before):
    p = subprocess.run([sys.executable, "-c", DIES, ROOT, str(tmp_path), where], capture_output=True, text=True)
    assert p.returncode == 9, p.stderr
    assert len(place.records()) == before
    recovered = place.workflow().recover()
    assert len(recovered) == 1 - before and place.workflow().recover() == []
    [record] = place.records()
    if not before:
        assert record.metadata["execution_status"] == "UNKNOWN" and record.metadata["recovered_from_journal"] is True
        assert record.record_id == "r1" and record.to_dict()["action"]["parameters"] == {"n": 1}
    executor = Executor()
    with pytest.raises(ValueError, match="refused before execution"):
        run(place.workflow(executor), "r2")
    assert not executor.effects


# ---- the lease rule: a recovery pass never describes a run that is still working -------------------------------------------------------
def test_recovery_leaves_a_running_executor_alone(place):
    written = []
    run(place.workflow(Executor(lambda: written.extend(place.workflow().recover()))))
    assert written == [] and [r.metadata["execution_status"] for r in place.records()] == ["SUCCEEDED"]


def test_recovery_leaves_a_run_alone_until_its_ledger_record_is_written(place):
    """The outcome is in the journal already, so only the lease says that somebody is still working on it."""
    written, sink = [], LedgerSink(FileLedger(place.ledger_path))
    real = sink.record

    def record(evidence):
        assert place.events()[-1]["to"] == "EFFECT_UNCONFIRMED"
        written.extend(place.workflow().recover())
        return real(evidence)

    sink.record = record
    run(place.workflow(sink=sink))
    assert written == [] and [r.metadata["execution_status"] for r in place.records()] == ["SUCCEEDED"]


def test_recovery_looks_again_once_it_holds_the_lease(place, monkeypatch):
    """A run that ended after recovery had read the ledger, and before it took the lease, must not be recorded twice."""
    run(place.workflow(), "first", "K1")
    workflow = place.workflow()
    real, reads = workflow.evidence_sink.journal_notes, []

    def notes():
        reads.append(1)
        return [] if len(reads) == 1 else real()  # the first read came before the run had finished

    monkeypatch.setattr(workflow.evidence_sink, "journal_notes", notes)
    assert workflow.recover() == [] and len(place.records()) == 1


# ---- failures after the effect that do not kill the process ----------------------------------------------------------------------------
class Full(LedgerSink):
    def record(self, record):
        raise OSError(28, "No space left on device")


def fails_once(point):
    left = [1]

    def fault(at):
        if at == point and left:
            left.pop()
            raise OSError(28, "No space left on device")
    return fault


def test_a_failed_outcome_event_does_not_cost_the_ledger_record(place):
    with pytest.raises(OSError):
        run(place.workflow(fault=fails_once("before_append:EFFECT_UNCONFIRMED")))
    [record] = place.records()
    assert record.metadata["execution_status"] == "SUCCEEDED" and note(record)["state"] == "DISPATCHED"
    assert place.workflow().recover() == []


def test_a_failed_ledger_write_is_made_up_for_by_the_retry(place):
    with pytest.raises(OSError):
        run(place.workflow(sink=Full(FileLedger(place.ledger_path))))
    assert place.records() == []
    with pytest.raises(ReservationRefused):
        run(place.workflow(), "r2")
    [record] = place.records()
    assert record.record_id == "r1" and record.metadata["execution_status"] == "UNKNOWN"


def test_a_journal_that_breaks_under_the_run_does_not_cost_the_ledger_record(place):
    def tear():
        with open(place.path(), "ab") as fh:
            fh.write(b'{"half')
    with pytest.raises(ValueError):
        run(place.workflow(Executor(tear)))
    [record] = place.records()
    assert record.metadata["execution_status"] == "SUCCEEDED" and note(record)["state"] is None and "torn" in note(record)["problem"]
    with pytest.raises(JournalCorrupt):
        run(place.workflow(), "r2")
    with pytest.raises(JournalCorrupt, match="need a person"):
        place.workflow().recover()


def test_damage_to_the_journal_during_the_ledger_write_is_loud(place):
    class Tearing(LedgerSink):
        def record(self, record):
            super().record(record)
            with open(place.path(), "ab") as fh:
                fh.write(b'{"half')
    with pytest.raises(JournalCorrupt):
        run(place.workflow(sink=Tearing(FileLedger(place.ledger_path))))
    assert [r.metadata["execution_status"] for r in place.records()] == ["SUCCEEDED"]


def test_a_journal_that_vanishes_under_the_run_is_noticed_by_the_retry(place):
    executor = Executor(lambda: place.path().unlink())
    with pytest.raises(IllegalTransition):
        run(place.workflow(executor))
    [record] = place.records()
    assert "head" not in note(record) and note(record)["attempt_id"]
    again = Executor()
    with pytest.raises(JournalCorrupt, match="gone"):
        run(place.workflow(again), "r2")
    assert not again.effects


# ---- X10: the ledger remembers the journal ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("keep", [3, 2, 1, None, 0], ids=["3 events", "2 events", "1 event", "deleted", "emptied"])
def test_a_journal_that_was_cut_back_is_refused_and_reported(place, keep):
    run(place.workflow())
    path = place.path()
    lines = path.read_bytes().splitlines(keepends=True)
    path.unlink() if keep is None else path.write_bytes(b"".join(lines[:keep]))
    executor = Executor()
    with pytest.raises(JournalCorrupt):
        run(place.workflow(executor), "r2")
    assert not executor.effects
    with pytest.raises(JournalCorrupt, match="need a person"):
        place.workflow().recover()


def test_events_added_after_the_record_are_no_alarm(place):
    run(place.workflow())
    journal = place.journal()
    intent = journal.intents()[0]
    journal.append(intent, "INDEPENDENTLY_CONFIRMED", "human:operator", {"basis": "seen at the bank"})
    assert place.workflow().recover() == []
    with pytest.raises(ReservationRefused, match="INDEPENDENTLY_CONFIRMED"):
        run(place.workflow(), "r2")


# ---- more than one attempt, more than one intent ---------------------------------------------------------------------------------------------
def test_after_a_person_rules_the_effect_out_the_intent_runs_again_with_its_own_record(place):
    run(place.workflow())
    journal = place.journal()
    journal.append(journal.intents()[0], "RECONCILED_NO_EFFECT", "human:operator", {"basis": "the bank never saw it"})
    assert run(place.workflow(), "r2").executed
    first, second = place.records()
    assert note(first)["attempt_id"] != note(second)["attempt_id"] and place.workflow().recover() == []


def test_two_keys_may_not_lose_a_record_to_one_record_id(place):
    with pytest.raises(OSError):
        run(place.workflow(sink=Full(FileLedger(place.ledger_path))), "r", "K1")
    run(place.workflow(), "r", "K2")
    [recovered] = place.workflow().recover()
    assert recovered.record_id == f"r#{note(recovered)['attempt_id']}" and [r.record_id for r in place.records()] == ["r", recovered.record_id]


def test_one_damaged_journal_does_not_stop_the_others(place):
    for key in ("K1", "K2", "K3"):
        with pytest.raises(OSError):
            run(place.workflow(sink=Full(FileLedger(place.ledger_path))), f"r-{key}", key)
    place.path("K2").write_bytes(b"garbage\n")
    with pytest.raises(JournalCorrupt, match=r"1 intent\(s\) need a person"):
        place.workflow().recover()
    assert sorted(r.record_id for r in place.records()) == ["r-K1", "r-K3"]


def test_a_dispatch_without_a_stored_record_is_reported(place):
    ExecutionCoordinator(place.journal(), decide=lambda c: ("ALLOW", []), executor=Mute(), verify=lambda r, c: (False, "", [])).submit(
        "other", "p", "K", {"x": 1}, "sha256:a")
    with pytest.raises(JournalCorrupt, match="without a stored record"):
        place.workflow().recover()


class Mute:
    def execute(self, command, context):
        return None


def test_an_authorization_must_be_the_one_its_digest_names(place):
    journal = place.journal()
    intent, _ = journal.reserve("d", "p", "K", {"x": 1}, "a")
    detail = {"decision": "ALLOW", "authorization_digest": digest({"amount": 1}), "authorization": {"amount": 100}}
    with pytest.raises(IllegalTransition, match="another authorization"):
        journal.append(intent, "AUTHORIZED", "a", detail, "attempt")


# ---- receipts -----------------------------------------------------------------------------------------------------------------------------------
class Receipted(Executor):
    def __init__(self, change=()):
        super().__init__()
        self.change = dict(change)

    def execute_attempt(self, action, context):
        self.effects.append(action)
        return "ok", {**{k: context[k] for k in CONTEXT_KEYS}, "signed": True, **self.change}


def verify(receipt, expected):
    ok = receipt.get("signed") is True and all(receipt[k] == expected[k] for k in CONTEXT_KEYS)
    return ok, "", [] if ok else ["not this attempt"]


@pytest.mark.parametrize("change,state", [({}, "EFFECT_ATTESTED"), ({"signed": False}, "EFFECT_UNCONFIRMED"), ({"attempt_id": "x"}, "EFFECT_UNCONFIRMED")])
def test_only_a_receipt_for_this_attempt_attests(place, change, state):
    result = run(place.workflow(Receipted(change), verify=verify))
    assert result.executed and result.execution_result == "ok" and note(result.evidence)["state"] == state


def test_a_receipt_nobody_can_verify_does_not_attest(place):
    assert note(run(place.workflow(Receipted())).evidence)["state"] == "EFFECT_UNCONFIRMED"


def test_an_executor_that_answers_nonsense_is_recorded_as_unknown(place):
    class Odd(Executor):
        def execute_attempt(self, action, context):
            self.effects.append(action)
            return None
    executor = Odd()
    with pytest.raises(TypeError):
        run(place.workflow(executor))
    assert len(executor.effects) == 1 and place.records()[0].metadata["execution_status"] == "UNKNOWN"


# ---- refusals before anything runs ------------------------------------------------------------------------------------------------------------------
def test_a_journal_and_a_store_together_are_refused(place):
    with pytest.raises(ValueError, match="not both"):
        EvidenceWorkflow(sensor=Mind(), predictor=Mind(), verifier=Mind(), executor=Executor(), evidence_sink=LedgerSink(FileLedger(place.ledger_path)),
                         journal=place.journal(), reservations=MemoryReservations())


def test_a_sink_that_cannot_say_what_it_holds_is_refused(place):
    class Plain:
        def record(self, record):
            return record
    with pytest.raises(ValueError, match="which attempts it holds"):
        place.workflow(sink=Plain())


@pytest.mark.parametrize("kw,match", [({"key": None}, "needs an idempotency_key"), ({"key": ""}, "non-empty"), ({"metadata": {"n": float("nan")}}, "journaled"),
                                      ({"metadata": {"execution_journal": {}}}, "may not contain"),
                                      ({"metadata": {"recovered_from_journal": True}}, "may not contain")])
def test_what_cannot_be_journaled_is_refused_before_execution(place, kw, match):
    executor = Executor()
    with pytest.raises(ValueError, match=match) as e:
        run(place.workflow(executor), **kw)
    assert "refused before execution" in str(e.value)
    assert not executor.effects and place.records() == [] and list(place.journal_dir.glob("*.jsonl")) == []


def test_recover_without_a_journal_says_so(tmp_path):
    workflow = EvidenceWorkflow(sensor=Mind(), predictor=Mind(), verifier=Mind(), executor=Executor(),
                                evidence_sink=LedgerSink(FileLedger(tmp_path / "l")))
    with pytest.raises(ValueError, match="no execution journal"):
        workflow.recover()


def test_an_executor_that_moves_does_not_move_the_journal(tmp_path, monkeypatch):
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.chdir(tmp_path)
    place = Place(Path("."))
    assert run(place.workflow(Executor(lambda: os.chdir("elsewhere")))).evidence.metadata["execution_status"] == "SUCCEEDED"
    os.chdir(tmp_path)
    assert os.listdir("elsewhere") == [] and place.events()[-1]["to"] == "EFFECT_UNCONFIRMED"


@posix
def test_an_anchored_ledger_is_read_from_disk(tmp_path):
    place = Place(tmp_path, AnchoredFileLedger)
    early = AnchoredFileLedger(place.ledger_path)
    run(place.workflow())
    assert [n["state"] for n in early.journal_notes()] == ["EFFECT_UNCONFIRMED"]  # `early` was opened before the record existed


@posix
def test_reading_an_anchored_ledger_waits_for_a_writer_in_the_middle_of_a_line(tmp_path):
    place = Place(tmp_path, AnchoredFileLedger)
    run(place.workflow())
    reader, writer = AnchoredFileLedger(place.ledger_path), AnchoredFileLedger(place.ledger_path)
    whole, got = open(place.ledger_path, "rb").read(), []
    lock = writer._locked()  # another process has the lock and has written half of its line
    with open(place.ledger_path, "ab") as fh:
        fh.write(whole[:50])
    thread = threading.Thread(target=lambda: got.append(len(reader.journal_notes())))
    thread.start()
    thread.join(0.3)
    waited = thread.is_alive()
    with open(place.ledger_path, "wb") as fh:  # it finishes (here: takes the half line back)
        fh.write(whole)
    lock.close()
    thread.join(10)
    assert waited and got == [1]


def test_the_ledger_line_is_plain_json(place):
    run(place.workflow())
    [line] = open(place.ledger_path, encoding="utf-8").read().splitlines()
    assert json.loads(line)["record"]["metadata"]["execution_journal"]["seq"] == 3
    assert isinstance(FileLedger(place.ledger_path).all()[0], EvidenceRecord)
