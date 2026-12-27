from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Collection

from .capability import Capability, CapabilityRegistry
from .decision import Decision, Gate
from .evidence import EvidenceRecord, _thaw, caller_metadata, recordable_text
from .execution import AUTHORIZED, DISPATCHED, ExecutionCoordinator, ExecutionJournal, JournalCorrupt, digest
from .idempotency import _refusal
from .interfaces.contracts import (
    ActionExecutor,
    ActionProposal,
    Adversary,
    EvidenceSink,
    Predictor,
    Sensor,
    UnfinishedWork,
    Verifier,
    finished,
    refuse_async,
)
from .receipts import SignatureUnavailable, deeper_than
from .runtime import RuntimeState
from .verifier_registry import VerifierRegistry, VerifierValidationStatus

# NR-1 (docs/NR1_PREREG.md, docs/NR1_AMENDMENT1.md). The package verifier reads at most 64 nested levels, and a package adds a few.
MAX_RECORD_DEPTH = 50
SPARE_FRAMES = 150  # enough stack for the sink to check this record, and every earlier one of at most MAX_RECORD_DEPTH, after the effect
# X9 (docs/X9_PREREG.md). Domain and principal are part of every intent's identity: change them and the journal forgets every key.
JOURNAL_SCOPE = ("evidence-workflow", "any-caller")


def _from_deeper(frames: int, call: Callable[[], Any]) -> Any:
    """call() from `frames` further down the stack."""
    return call() if frames == 0 else _from_deeper(frames - 1, call)


def _with_outcome(record: EvidenceRecord, status: str, key: str | None, **extra: Any) -> EvidenceRecord:
    keyed = {} if key is None else {"idempotency_key": key}
    return record.with_updates(metadata={**record.metadata, "execution_status": status, **keyed, **extra})


def _success_record(evidence: EvidenceRecord, key: str | None) -> EvidenceRecord:
    """NR-1: the record of a run that succeeds, built and checked before the effect. A record that could not be written used to be noticed
    only after it, and whoever chose the parameters could cause that at will: one lone surrogate, or one particular nesting depth."""
    try:
        record = _with_outcome(evidence, "SUCCEEDED", key)
        if deeper_than(record.to_dict(), MAX_RECORD_DEPTH):
            raise ValueError(f"nested more than {MAX_RECORD_DEPTH} levels deep")
        _from_deeper(SPARE_FRAMES, lambda: record.record_digest)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError(f"the evidence record cannot be written ({recordable_text(exc)}): refused before execution") from exc
    return record


def _called_with(executor: ActionExecutor, journal: ExecutionJournal | None) -> str:
    """The name of the executor's method for this run. With a journal it may want to know which attempt it serves."""
    return "execute_attempt" if journal is not None and getattr(executor, "execute_attempt", None) is not None else "execute"


def _no_receipt_verifier(receipt: Any, context: dict[str, str]) -> tuple[bool, str, list[str]]:
    return False, "UNVERIFIED", ["the journal has no receipt verifier"]


class _Dispatch:
    """The coordinator's executor for one run: calls the workflow's executor and keeps how that ended (X9)."""

    def __init__(self, executor: ActionExecutor, method: str) -> None:
        self.executor, self.method, self.attempt, self.result, self.error = executor, method, None, None, None

    def execute(self, command: dict[str, Any], context: dict[str, str]) -> dict[str, Any] | None:
        self.attempt = context["attempt_id"]
        action = ActionProposal(command["capability"], command["requested"], command["parameters"])
        try:
            if self.method == "execute":
                result, receipt = self.executor.execute(action), None
            else:
                result, receipt = finished(self.executor.execute_attempt(action, context), self.method)
            self.result = finished(result, self.method)
            return receipt
        except BaseException as exc:
            self.error = exc
            raise


@dataclass(frozen=True)
class WorkflowResult:
    observation: Any
    prediction: Any
    verification: dict[str, Any]
    evidence: EvidenceRecord
    decision: Decision
    execution_result: Any | None = None

    @property
    def executed(self) -> bool:
        """Whether the executor was called and returned. NR-1: this was `execution_result is not None`, which said "not executed" about
        every effect whose executor returns None."""
        return self.decision.decision == "ALLOW" and self.evidence.metadata.get("execution_status") == "SUCCEEDED"


class EvidenceWorkflow:
    """Deterministic sense → predict → verify → gate → execute → record workflow.

    With `journal` (X9, docs/X9_PREREG.md) the dispatch is durable before the executor is called, so an effect has a record even if
    this process dies, or the ledger write fails, right after it. Every run then needs an idempotency key, the journal and the
    ledger belong together, and recover() has to be called when a process starts. Without it, a crash between the effect and the
    ledger write leaves an effect with no record (EX-1, X3).

    Components are called synchronously (interfaces/contracts.py). One that only promises its work, `async` or with a future, raises
    UnfinishedWork: before anything runs if that can be seen beforehand, else with the status UNKNOWN (NR-2, docs/NR2_PREREG.md)."""

    def __init__(
        self,
        *,
        sensor: Sensor,
        predictor: Predictor,
        verifier: Verifier,
        adversary: Adversary | None = None,
        executor: ActionExecutor,
        evidence_sink: EvidenceSink,
        gate: Gate | None = None,
        verifier_registry: VerifierRegistry | None = None,
        reservations: Any | None = None,
        capability_registry: CapabilityRegistry | None = None,
        journal: ExecutionJournal | None = None,
    ) -> None:
        if journal is not None and reservations is not None:
            raise ValueError("an execution journal reserves the key itself: give a journal or a reservation store, not both")
        if journal is not None and not (hasattr(evidence_sink, "journal_notes") and hasattr(evidence_sink, "has_record")):
            raise ValueError("an execution journal needs a sink that can say which attempts it holds, like LedgerSink")
        self.sensor = sensor
        self.predictor = predictor
        self.verifier = verifier
        self.adversary = adversary
        self.executor = executor
        self.evidence_sink = evidence_sink
        self.gate = gate or Gate()
        self.verifier_registry = verifier_registry
        # RK-2 (docs/RK2_PREREG.md): optional idempotency-key store (sovereign_veritas/idempotency.py).
        self.reservations = reservations
        # Custody (docs/CUSTODY_RESULTS.md): with a registry, the registry's current entry decides, not the object the
        # caller holds, so a revocation reaches the decision; and the Gate gets the registry, so parents are checked.
        # Without one, the caller-supplied Capability decides (issue #4, B2) and the record says so.
        self.capability_registry = capability_registry
        self.journal = journal

    def run(
        self,
        *,
        record_id: str,
        input_digest: str,
        capability: Capability | None,
        runtime: RuntimeState,
        action: ActionProposal | None = None,
        policy: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        verifier_id: str | None = None,
        idempotency_key: str | None = None,
        lease_s: float = 30.0,
    ) -> WorkflowResult:
        noted = caller_metadata(metadata)
        # NR-2: whatever is called at or after the effect has to be known to finish its work before anything runs.
        refuse_async(self.executor, _called_with(self.executor, self.journal))
        refuse_async(self.evidence_sink, "record")
        if idempotency_key is not None:
            refuse_async(self.reservations, "complete", "unknown")
        # XB-1 (docs/EXECUTION_BOUNDARY_RESULTS.md): the sink's duplicate check runs inside record(),
        # i.e. after execute(), so a repeated record_id produced a second external effect before the
        # ledger refused it. Refuse it here, before anything runs. Covers sequential repeats only: a
        # concurrent race (X4) and an effect whose record fails to write (X5) are NOT closed by this.
        # Review 2026-10-07, F2b: an empty or non-string record_id/input_digest passed has_record (False), the Gate ALLOWed,
        # execute() ran, and only then did the ledger reject the record: an effect with no record, every time.
        if not (isinstance(record_id, str) and record_id and isinstance(input_digest, str) and input_digest):
            raise ValueError("record_id and input_digest must be non-empty strings: refused before execution")
        has_record = getattr(self.evidence_sink, "has_record", None)
        if has_record is not None and has_record(record_id):
            raise ValueError(f"duplicate record_id refused before execution: {record_id}")
        # RK-2: a key without a store would silently protect nothing. Refuse before anything runs.
        if idempotency_key is not None and self.reservations is None and self.journal is None:
            raise ValueError("idempotency_key given but no reservation store: refused before execution")
        if idempotency_key is None and self.journal is not None:
            raise ValueError("an execution journal needs an idempotency_key: refused before execution")

        observation = finished(self.sensor.observe(), "observe", before_effect=True, stream=True)
        prediction = self.predictor.predict(observation)

        # FI-FIX F3 (docs/FI_FIX_PREREG.md; finding U9 in docs/FI_RESULTS.md): a NaN or infinite uncertainty
        # was allowed through and the action executed. Refuse before the gate and before any effect.
        uncertainty = prediction.uncertainty
        if (
            isinstance(uncertainty, (int, float))
            and not isinstance(uncertainty, bool)
            and not math.isfinite(uncertainty)
        ):
            raise ValueError(f"non-finite prediction uncertainty refused before execution: {uncertainty!r}")

        adversarial = None
        if self.adversary is not None:
            adversarial = self.adversary.attack(observation, prediction)

        if adversarial is not None:
            verify_with_adversarial = getattr(
                self.verifier,
                "verify_with_adversarial",
                None,
            )
            requires_adversarial_verification = bool(
                adversarial.get(
                    "requires_adversarial_verification",
                    False,
                )
            )

            if (
                requires_adversarial_verification
                and verify_with_adversarial is None
            ):
                raise RuntimeError(
                    "adversarial verification required but verifier "
                    "does not implement verify_with_adversarial"
                )
        else:
            verify_with_adversarial = None

        registry_verification: dict[str, Any] | None = None
        if verifier_id is None and self.verifier_registry is not None:
            # A configured registry cannot be bypassed by omitting the id.
            registry_verification = {
                "status": "INSUFFICIENT_EVIDENCE",
                "verifier_id": None,
                "registry_reason": "verifier_id_missing",
            }
        elif verifier_id is not None:
            if self.verifier_registry is None:
                registry_verification = {
                    "status": "INSUFFICIENT_EVIDENCE",
                    "verifier_id": verifier_id,
                    "registry_reason": "verifier_registry_missing",
                }
            else:
                validation = self.verifier_registry.validation(verifier_id)
                if validation is None:
                    registry_verification = {
                        "status": "INSUFFICIENT_EVIDENCE",
                        "verifier_id": verifier_id,
                        "registry_reason": "verifier_not_registered",
                    }
                elif validation.status is VerifierValidationStatus.FAILED:
                    registry_verification = {
                        "status": "FAIL",
                        "verifier_id": verifier_id,
                        "registry_reason": "verifier_validation_failed",
                    }
                elif validation.status is not VerifierValidationStatus.VALIDATED:
                    registry_verification = {
                        "status": "INSUFFICIENT_EVIDENCE",
                        "verifier_id": verifier_id,
                        "registry_reason": "verifier_not_validated",
                    }

        if registry_verification is not None:
            verification = registry_verification
        elif (
            verify_with_adversarial is not None
            and adversarial is not None
        ):
            verification = verify_with_adversarial(
                observation,
                prediction,
                adversarial,
            )
        else:
            verification = self.verifier.verify(
                observation,
                prediction,
            )

        action_dict = None
        if action is not None:
            action_dict = {
                "capability": action.capability,
                "requested": action.requested,
                "parameters": dict(action.parameters),
            }

        evidence = EvidenceRecord(
            record_id=record_id,
            input_digest=input_digest,
            prediction={
                "value": prediction.value,
                "uncertainty": prediction.uncertainty,
                "model_id": prediction.model_id,
            },
            verification=dict(verification),
            capability=capability.name if capability else None,
            action=action_dict,
            metadata=noted,
        )

        if adversarial is not None:
            evidence_metadata = dict(evidence.metadata)
            evidence_metadata["adversarial"] = adversarial

            evidence = EvidenceRecord(
                record_id=evidence.record_id,
                input_digest=evidence.input_digest,
                prediction=evidence.prediction,
                verification=evidence.verification,
                capability=evidence.capability,
                action=evidence.action,
                decision=evidence.decision,
                reasons=evidence.reasons,
                metadata=evidence_metadata,
                timestamp=evidence.timestamp,
            )

        custody = {"capability_source": "caller"}
        if self.capability_registry is not None:
            name = capability.name if capability is not None else (action.capability if action is not None else None)
            current = self.capability_registry.get(name) if name else None
            custody = {"capability_source": "registry",
                       "caller_capability_differs_from_registry": capability != current}
            capability = current
            evidence = evidence.with_updates(capability=capability.name if capability else None)
        evidence = evidence.with_updates(metadata={**dict(evidence.metadata), **custody})

        decision = self.gate.evaluate(
            evidence,
            capability,
            runtime,
            policy=policy,
            registry=self.capability_registry,
        )

        evidence = EvidenceRecord(
            record_id=evidence.record_id,
            input_digest=evidence.input_digest,
            prediction=evidence.prediction,
            verification=evidence.verification,
            capability=evidence.capability,
            action=evidence.action,
            decision=decision.decision,
            reasons=decision.reasons,
            metadata=evidence.metadata,
            timestamp=evidence.timestamp,
        )

        execution_result = None

        if decision.decision == "ALLOW":
            if action is None:
                raise ValueError("ALLOW requires an action proposal")

            succeeded = _success_record(evidence, idempotency_key)
            if self.journal is not None:
                evidence, execution_result = self._run_journaled(evidence, idempotency_key)
                return WorkflowResult(observation=observation, prediction=prediction, verification=verification, evidence=evidence,
                                      decision=decision, execution_result=execution_result)
            if idempotency_key is not None:
                # RK-2: reserved before the effect. Raises ReservationRefused if the key exists in any state.
                # RK-3: the lease is the caller's to set; the token lets a late holder be recorded, not obeyed.
                holder_token = finished(self.reservations.reserve(idempotency_key, lease_s), "reserve", before_effect=True)
            # SV-FIX-001 F1 (docs/SV_FIX_001_PREREG.md; SV-ATTACK-001 Q1): execute exactly what the Gate decided
            # on, the frozen action in the decision record, never the caller's mutable object. A change the
            # caller makes after the decision cannot reach the executor, and the record holds what ran.
            decided = _thaw(evidence.action)
            decided_action = ActionProposal(decided["capability"], decided["requested"], decided["parameters"])
            try:
                execution_result = finished(self.executor.execute(decided_action), "execute")
            except BaseException as exc:  # NR-1: Ctrl-C in the executor is an effect that may have happened, so it is recorded too
                error = recordable_text(exc) or type(exc).__name__
                # RK-1 found FAILED recorded where the effect had happened. With a key the honest label is
                # UNKNOWN; the key is held until a person releases it. NR-2: and so it is for a promise, whose work may still come.
                known = idempotency_key is None and not isinstance(exc, UnfinishedWork)
                failed = _with_outcome(evidence, "FAILED" if known else "UNKNOWN", idempotency_key, execution_error=error)
                try:
                    if idempotency_key is not None:
                        self.reservations.unknown(idempotency_key, error, token=holder_token)
                except Exception:
                    pass  # the reservation stays IN_FLIGHT, then UNKNOWN when its lease ends: still refused
                finally:
                    self._record(failed)
                raise

            evidence = succeeded
            try:
                if idempotency_key is not None:
                    # before the record: a failed record write cannot free the key
                    finished(self.reservations.complete(idempotency_key, token=holder_token), "complete", stop=False)
            finally:  # NR-1: and a failed complete() cannot lose the record
                self._record(evidence)
        else:
            self._record(evidence)

        return WorkflowResult(
            observation=observation,
            prediction=prediction,
            verification=verification,
            evidence=evidence,
            decision=decision,
            execution_result=execution_result,
        )

    def _record(self, record: EvidenceRecord) -> None:
        """NR-2: when this returns, the record is written. A promise to write it is left alone: the record may still come, and is wanted."""
        finished(self.evidence_sink.record(record), "record", stop=False)

    # ---- X9: the execution journal ------------------------------------------------------------------------------------------

    def recover(self) -> list[EvidenceRecord]:
        """Call it when a process starts. Every attempt that the journal dispatched and the ledger does not hold gets its record, with
        status UNKNOWN: nobody saw the executor return. An attempt that a live run is working on is left to that run. Returns the
        records written. If something needs a person, everything else is recovered first and then JournalCorrupt says what."""
        if self.journal is None:
            raise ValueError("this workflow has no execution journal: nothing to recover from")
        refuse_async(self.evidence_sink, "record")
        written: list[EvidenceRecord] = []
        problems: list[str] = []
        notes = self.evidence_sink.journal_notes()
        recorded = {note.get("attempt_id") for note in notes}
        coordinator = self._coordinator(None, ())
        for intent in sorted({*self.journal.intents(), *(str(note.get("intent")) for note in notes)}):
            try:
                self._refuse_if_cut_back(intent, notes)
                coordinator.recover(intent, settle=lambda held: written.extend(self._settle(held, recorded=recorded)))
            except (TypeError, ValueError, SignatureUnavailable) as exc:  # one bad intent must not stop the others
                problems.append(f"{intent[:12]}: {recordable_text(exc)}")
        if problems:
            raise JournalCorrupt(f"{len(problems)} intent(s) need a person, the rest is recovered: {'; '.join(problems)}")
        return written

    def _coordinator(self, call: _Dispatch | None, reasons: tuple[str, ...]) -> ExecutionCoordinator:
        # The Gate has decided already, on exactly the command that is reserved.
        return ExecutionCoordinator(self.journal, decide=lambda command: ("ALLOW", list(reasons)), executor=call,
                                    verify=self.journal.verify or _no_receipt_verifier, actor="workflow")

    def _run_journaled(self, evidence: EvidenceRecord, key: str) -> tuple[EvidenceRecord, Any]:
        """(the record as written, what the executor returned), or the exception that a run without a journal would raise."""
        evidence = evidence.with_updates(metadata={**evidence.metadata, "idempotency_key": key})
        authorization = evidence.to_dict()
        try:
            intent, named = self.journal.intent_id(*JOURNAL_SCOPE, key), digest(authorization)
        except ValueError as exc:
            raise ValueError(f"the run cannot be journaled ({recordable_text(exc)}): refused before execution") from exc
        self._refuse_if_cut_back(intent, self.evidence_sink.journal_notes())
        call = _Dispatch(self.executor, _called_with(self.executor, self.journal))
        written: list[EvidenceRecord] = []
        state = self._coordinator(call, evidence.reasons).submit(
            *JOURNAL_SCOPE, key, authorization["action"], named, authorization=authorization,
            settle=lambda held: written.extend(self._settle(held, call, evidence)))
        if call.attempt is None:  # the key was used before, or another process is using it now
            raise _refusal(key, state)
        if call.error is not None:
            raise call.error
        return written[0], call.result

    def _refuse_if_cut_back(self, intent: str, notes: list[dict[str, Any]]) -> None:
        """X10: the ledger remembers the last journal event of every attempt it holds, or at least the attempt. If the journal no longer has
        it, it was cut back or replaced, and the intent would run again. The notes are read before the journal, which only grows."""
        remembered = {note.get("head") or note.get("attempt_id") for note in notes if note.get("intent") == intent}
        if remembered:
            for event in self.journal.events(intent):
                remembered -= {event["event_digest"], event["attempt_id"]}
        if remembered:
            raise JournalCorrupt(f"{intent[:12]}: the ledger names a journal event that is gone (cut back, replaced or deleted): "
                                 "refused before execution")

    def _settle(self, intent: str, call: _Dispatch | None = None, evidence: EvidenceRecord | None = None,
                recorded: Collection[str | None] = ()) -> list[EvidenceRecord]:
        """Give every dispatched attempt of this intent the ledger record it lacks. Only the holder of the intent's lease may call this:
        a recovery pass must never describe a run that is still working. `recorded` may be stale, so a miss is looked up again."""
        written = []

        def write(base: EvidenceRecord, status: str, note: dict[str, Any], **extra: Any) -> None:
            record = _with_outcome(base, status, None, execution_journal=note, **extra)
            if self.evidence_sink.has_record(record.record_id):  # another run took the id while this one had no record
                record = record.with_updates(record_id=f"{record.record_id}#{note['attempt_id']}")
            self._record(record)
            written.append(record)

        if call is not None and call.attempt is not None:  # this run's own attempt first, whatever state the journal is in
            failed = {} if call.error is None else {"execution_error": recordable_text(call.error) or type(call.error).__name__}
            write(evidence, "UNKNOWN" if failed else "SUCCEEDED", self._journal_note(intent, call.attempt), **failed)
        events = self.journal.events(intent)
        for event in events:
            attempt = event["attempt_id"]
            if event["to"] != DISPATCHED or attempt in recorded or (call is not None and attempt == call.attempt):
                continue
            recorded = {note.get("attempt_id") for note in self.evidence_sink.journal_notes()}  # fresh: the lease is held now
            if attempt in recorded:
                continue
            [stored] = [e["detail"].get("authorization") for e in events if e["to"] == AUTHORIZED and e["attempt_id"] == attempt]
            if stored is None:
                raise JournalCorrupt(f"attempt {attempt} was dispatched without a stored record: a person has to describe it")
            write(EvidenceRecord(**stored), "UNKNOWN", self._journal_note(intent, attempt), recovered_from_journal=True)
        return written

    def _journal_note(self, intent: str, attempt: str) -> dict[str, Any]:
        try:
            last = next(event for event in reversed(self.journal.events(intent)) if event["attempt_id"] == attempt)
        except (ValueError, OSError, StopIteration) as exc:  # the record matters more than its note; _settle() reads the journal again
            return {"intent": intent, "attempt_id": attempt, "state": None, "problem": recordable_text(exc)}
        return {"intent": intent, "attempt_id": attempt, "state": last["to"], "seq": last["seq"], "head": last["event_digest"]}
