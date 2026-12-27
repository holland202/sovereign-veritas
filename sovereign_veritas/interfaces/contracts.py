"""What the components of a workflow have to offer.

Every method is called synchronously. When it returns, its work is done; if it failed, it raises. An asynchronous component needs an adapter
that waits for it. One that only promises its work is refused (NR-2, docs/NR2_PREREG.md): a coroutine that nobody awaits used to be recorded as
SUCCEEDED."""
from __future__ import annotations

import concurrent.futures
import contextlib
import inspect
from dataclasses import dataclass
from typing import Any, Protocol


class UnfinishedWork(TypeError):
    """A component returned a promise (a coroutine, a generator, a future) instead of a result. Not a ValueError: in this package that means
    "refused before anything ran", and this can come after the effect."""


def refuse_async(component: Any, *methods: str) -> None:
    """Raise UnfinishedWork if one of these methods is declared `async` or with `yield`: calling it would only make a promise."""
    for name in methods:
        method = getattr(component, name, None)
        if inspect.iscoroutinefunction(method) or inspect.isgeneratorfunction(method) or inspect.isasyncgenfunction(method):
            raise UnfinishedWork(f"{name}() is declared `async` or with `yield`, and nothing here waits for it: refused before execution")


def finished(value: Any, method: str, *, before_effect: bool = False, stream: bool = False, stop: bool = True) -> Any:
    """What `method` returned, or UnfinishedWork if that is only a promise. A promise is kept from starting where that is still possible, except
    with stop=False: then the work may still be wanted. stream=True accepts a generator, which is an ordinary way to hand over many readings."""
    if stream and inspect.isgenerator(value):
        return value
    if not (inspect.isawaitable(value) or inspect.isgenerator(value) or inspect.isasyncgen(value) or isinstance(value, concurrent.futures.Future)):
        return value
    for end in ("cancel", "close") if stop else ():  # a future or a task; a coroutine or a generator
        with contextlib.suppress(Exception):
            getattr(value, end)()
    raise UnfinishedWork(f"{method}() returned a promise ({type(value).__name__}), not a result"
                         + (": refused before execution" if before_effect else ", so nobody knows how its work ended"))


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
