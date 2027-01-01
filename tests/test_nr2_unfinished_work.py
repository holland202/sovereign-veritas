"""NR-2 (docs/NR2_PREREG.md, docs/NR2_AMENDMENT1.md): a promise is not a result, and a caller cannot write Sovereign Veritas's own words.
The cases are the tables of tools/nr2_probe.py itself, so there is one definition of them. Below them: what the tables do not name."""
import os
import sys
from concurrent.futures import Future
from unittest.mock import Mock

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import nr2_probe as nr2  # noqa: E402
from sovereign_veritas.capability import Capability  # noqa: E402
from sovereign_veritas.interfaces.contracts import UnfinishedWork, finished  # noqa: E402
from sovereign_veritas.workflow import EvidenceWorkflow  # noqa: E402

pytestmark = pytest.mark.filterwarnings("ignore:.*was never awaited:RuntimeWarning")


def run(d, parts, journal=False, **more):
    kw = {"record_id": "r", "input_digest": "d", "capability": Capability("pay", authorized=True), "runtime": nr2.RUNTIME, "action": nr2.ACTION}
    if journal:
        return nr2.journaled(d, parts, more.pop("sink", None)).run(**{**kw, "idempotency_key": "K", **more})
    sink, store = more.pop("sink", None) or nr2.ledger_at(d), more.pop("store", None)
    return EvidenceWorkflow(sensor=parts, predictor=parts, verifier=parts, executor=parts, evidence_sink=sink, reservations=store).run(**{**kw, **more})


# ---- the registered tables ------------------------------------------------------------------------------------------------
def test_the_scenes_are_ordinary_runs_when_every_component_is_correct():
    assert nr2.controls() == []


@pytest.mark.parametrize("component,kind,setting", nr2.ROWS)
def test_every_cell_of_the_promise_table(component, kind, setting):
    seen = nr2.look(component, kind, setting)
    assert nr2.agrees(seen, nr2.registered(component, kind, setting, after=True)), seen


@pytest.mark.parametrize("what", nr2.GOVERNED)
@pytest.mark.parametrize("kind", nr2.KINDS)
def test_the_registry_does_not_change_on_a_promise(kind, what):
    seen = nr2.governor_sink(kind, what)
    assert nr2.agrees(seen, nr2.registered_governor(kind, what, after=True)), seen


def test_the_names_are_refused_in_every_form():
    assert [(what, seen) for what, ok, seen in nr2.names_as_registered(nr2.name_tables(), after=True) if not ok] == []


@pytest.mark.parametrize("name", nr2.NAMES)
def test_a_key_that_denies_being_equal_is_refused_too(name):
    assert nr2.sly(name, True) == nr2.sly(name, False) == ["refused", 0, False, False]


def test_nothing_legitimate_is_refused_or_changed():
    assert [what for what, ok in nr2.legitimate() if not ok] == []


# ---- what the tables do not name --------------------------------------------------------------------------------------------
def test_a_class_with_async_methods_is_refused_before_the_sensor_is_asked():
    class Asynchronous(nr2.Parts):
        async def execute(self, action):
            self.effects += 1

    with nr2.scratch() as d:
        parts = Asynchronous()
        with pytest.raises(UnfinishedWork, match=r"execute\(\) is declared `async`.*refused before execution"):
            run(d, parts)
        assert (parts.observed, parts.effects, nr2.written(d)) == (0, 0, [])


@pytest.mark.parametrize("method", ["complete", "unknown"])
@pytest.mark.parametrize("kind", nr2.DECLARED)
def test_a_store_that_cannot_settle_a_key_is_refused_before_it_is_taken(method, kind):
    with nr2.scratch() as d:
        parts, store = nr2.Parts(), nr2.FileReservations(os.path.join(d, "keys"))
        setattr(store, method, nr2.promising(kind, getattr(store, method), nr2.Held()))
        with pytest.raises(UnfinishedWork, match="refused before execution"):
            run(d, parts, store=store, idempotency_key="K")
        assert (parts.observed, parts.effects, store.state("K")) == (0, 0, None)
        run(d, parts, store=store)  # without a key the store is not used, so nothing about it matters
        assert parts.effects == 1


def test_only_the_method_that_will_be_called_has_to_be_synchronous():
    async def unused(*args):
        raise AssertionError("must not be called")

    with nr2.scratch() as d:
        told, plain = nr2.Told(), nr2.Parts()
        told.execute, plain.execute_attempt = unused, unused
        assert run(d, told, journal=True).executed and run(d, plain, record_id="r2").executed
        assert (told.effects, plain.effects) == (1, 1)


def test_a_second_run_with_the_key_is_refused_when_the_record_was_only_promised():
    with nr2.scratch() as d:
        parts, sink = nr2.Parts(), nr2.ledger_at(d)
        sink.record = nr2.promising("returns a coroutine", sink.record, nr2.Held())
        with pytest.raises(UnfinishedWork, match="nobody knows how its work ended"):
            run(d, parts, journal=True, sink=sink)
        with pytest.raises(ValueError, match="refused before execution"):
            run(d, parts, journal=True, record_id="r2")
        assert parts.effects == 1


def test_a_promised_complete_may_still_settle_the_key():
    with nr2.scratch() as d:
        parts, held, store = nr2.Parts(), nr2.Held(), nr2.FileReservations(os.path.join(d, "keys"))
        store.complete = nr2.promising("queued future", store.complete, held)
        with pytest.raises(UnfinishedWork, match=r"complete\(\) returned a promise"):
            run(d, parts, store=store, idempotency_key="K")
        before = store.state("K")
        held.release()
        assert (before, store.state("K"), parts.effects) == ("IN_FLIGHT", "COMPLETED", 1)


@pytest.mark.parametrize("form", ["pairs", "denies"])
@pytest.mark.parametrize("what", nr2.GOVERNED)
def test_the_governor_sees_every_form(form, what):
    with nr2.scratch() as d:
        registry, call = nr2.governor_with(nr2.ledger_at(d), what, metadata=nr2.FORMS[form]({"governance_action": nr2.MARK}))
        before = registry.get("pay")
        with pytest.raises(ValueError, match="may not contain governance_action.*refused before execution"):
            call()
        assert registry.get("pay") == before and not nr2.written(d)


def test_the_callers_dictionary_is_not_changed_and_every_taken_name_is_told():
    given = {"execution_status": 1, "note": "n", "adversarial": 2}
    with nr2.scratch() as d:
        with pytest.raises(ValueError, match="may not contain execution_status or adversarial, which only"):
            run(d, nr2.Parts(), metadata=given)
        assert given == {"execution_status": 1, "note": "n", "adversarial": 2}
        fine = {"note": "n"}
        run(d, nr2.Parts(), metadata=fine)
        assert fine == {"note": "n"} and nr2.written(d)[0]["metadata"]["note"] == "n"


def test_a_promise_is_stopped_unless_its_work_is_still_wanted():
    stopped, wanted = Future(), Future()
    with pytest.raises(UnfinishedWork):
        finished(stopped, "execute")
    with pytest.raises(UnfinishedWork):
        finished(wanted, "record", stop=False)
    assert stopped.cancelled() and not wanted.cancelled()


def test_a_promise_that_cannot_be_stopped_is_still_refused():
    stubborn = Future()
    stubborn.cancel = Mock(side_effect=RuntimeError("no"))
    with pytest.raises(UnfinishedWork):
        finished(stubborn, "execute")
    assert stubborn.cancel.called


def test_a_future_that_has_finished_is_not_its_result():
    done = Future()
    done.set_result("ok")
    with pytest.raises(UnfinishedWork, match=r"execute\(\) returned a promise \(Future\), not a result"):
        finished(done, "execute")


def test_unfinished_work_is_not_taken_for_a_refusal_before_the_effect():
    assert not issubclass(UnfinishedWork, ValueError)
