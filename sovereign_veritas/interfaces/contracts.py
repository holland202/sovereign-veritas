from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Prediction:
    value: Any
    uncertainty: Any | None = None
    model_id: str | None = None


@dataclass(frozen=True)
class ActionProposal:
    capability: str
    requested: str
    parameters: dict[str, Any]


class Sensor(Protocol):
    def observe(self) -> Any:
        ...


class Predictor(Protocol):
    def predict(self, observation: Any) -> Prediction:
        ...


class Adversary(Protocol):
    def attack(self, observation: Any, prediction: Prediction) -> dict[str, Any]:
        ...


class ActionExecutor(Protocol):
    def execute(self, action: ActionProposal) -> Any:
        ...


class AttemptExecutor(Protocol):
    """Optional, and used only with an execution journal (X9): the executor is told which attempt it serves (record_id, attempt_id,
    command_digest, authorization_digest) and may return a signed receipt that binds them (sovereign_veritas/receipts.py)."""

    def execute_attempt(self, action: ActionProposal, context: dict[str, str]) -> tuple[Any, dict[str, Any] | None]:
        ...


class Verifier(Protocol):
    def verify(self, observation: Any, prediction: Prediction) -> dict[str, Any]:
        ...


class AdversarialVerifier(Protocol):
    def verify_with_adversarial(
        self,
        observation: Any,
        prediction: Prediction,
        adversarial: dict[str, Any],
    ) -> dict[str, Any]:
        ...


class EvidenceSink(Protocol):
    def record(self, record: Any) -> Any:
        ...
