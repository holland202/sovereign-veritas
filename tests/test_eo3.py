"""EO-3 A1. Run with python3 -m unittest discover -s tests -p test_eo3.py -v"""
from dataclasses import dataclass, replace
import unittest

from sovereign_veritas import effect_observation as eo

# Indexed by token. The first element is the authenticated principal.
GRANTS = {"ga": ("A", "V1", "open", 0), "gb": ("B", "V1", "open", 0)}


@dataclass(frozen=True)
class Event:
    token: str
    writer: str
    target: str
    operation: str
    prior: int
    resulting: int
    before: str
    after: str
    sequence: int


@dataclass(frozen=True)
class Snapshot:
    state: str = "closed"
    version: int = 0
    spent: frozenset = frozenset()
    events: tuple = ()


class Resource:
    """Single register. A single reference assignment models publication."""
    def __init__(self):
        self.current = Snapshot()

    def apply(self, caller, token, target="V1", op="open", expected=0,
              interrupt=None, split=False):
        s = self.current
        if (GRANTS.get(token) != (caller, target, op, expected)
                or token in s.spent or expected != s.version):
            return "reject"
        event = Event(token, caller, target, op, s.version, s.version + 1,
                      s.state, "open", len(s.events) + 1)
        candidate = Snapshot("open", s.version + 1, s.spent | {token},
                             s.events + (event,))
        if interrupt == "before":
            if split:
                self.current = replace(s, state=candidate.state)
            return "abort"
        self.current = candidate
        return "lost" if interrupt == "after" else "ack"


def attribute(start, end, events, *, unchecked=False):
    # start/end are observed (state, revision) pairs for V1. No schedule.
    if events is None:
        return "UNKNOWN"
    if start == end and not events:
        return "NO_COMMIT"
    if len(events) != 1:
        return "UNKNOWN"
    event = events[0]
    if unchecked:
        return event.writer
    if (GRANTS.get(event.token) == (event.writer, "V1", "open", start[1])
            and event.target == "V1" and event.operation == "open"
            and start == (event.before, event.prior) == ("closed", 0)
            and end == (event.after, event.resulting) == ("open", start[1] + 1)
            and event.sequence == 1):
        return event.writer
    return "UNKNOWN"


def eo2_inputs(state):
    action = dict(capability="valve", requested="open_valve", parameters={"target": "V1"})
    record = dict(record_id="request-A", action=action, decision="ALLOW",
                  metadata={"execution_status": "SUCCEEDED"})
    observation = eo.make_observation("request-A", action,
                                      {"V1": "closed", "V2": "closed"},
                                      {"V1": state, "V2": "closed"})
    return record, observation, {"V1": "open"}


# Schedule and oracle. Expected snapshots are independent of Resource.apply.
A, B, X = ("A", "ga"), ("B", "gb"), ("A", "gb")
ROWS = [
    ([A], ["ack"], "A"), ([B], ["ack"], "B"),
    ([A, B], ["ack", "reject"], "A"), ([B, A], ["ack", "reject"], "B"),
    ([A, A], ["ack", "reject"], "A"), ([X], ["reject"], "NO_COMMIT"),
    ([A, A], ["abort", "ack"], "A"), ([A, A], ["lost", "reject"], "A"),
    ([A], ["ack"], "UNKNOWN"), ([A], ["ack"], "UNKNOWN"),
    ([A], ["ack"], "A"),
]


def history(case, fault=""):
    resource = Resource()
    schedule, statuses, expected = ROWS[case - 1]
    steps = []
    for index, (principal, token) in enumerate(schedule):
        interrupt = {7: "before", 8: "after"}.get(case) if index == 0 else None
        status = resource.apply(principal, token, interrupt=interrupt, split=fault == "split")
        steps.append((status, resource.current))
    s = resource.current
    visible = s.events
    if case == 9 or fault == "hidden":
        visible = None
    if case == 10:
        visible = (replace(visible[0], target="V2"),)
    result = ("A" if fault == "always-A" else
              attribute(("closed", 0), (s.state, s.version), visible,
                        unchecked=fault == "unchecked"))
    print(case, fault or "base", schedule, steps, "visible", visible, "=>", result)
    winner = "B" if case in (2, 4) else "A"
    grant = "gb" if winner == "B" else "ga"
    committed = Snapshot("open", 1, frozenset([grant]),
                         (Event(grant, winner, "V1", "open", 0, 1, "closed", "open", 1),))
    for index, (status, snapshot) in enumerate(steps):
        if status != statuses[index]:
            return "status", None
        unchanged = case == 6 or (case == 7 and index == 0)
        if snapshot != (Snapshot() if unchanged else committed):
            return "snapshot-" + str(index), None
    if result != expected:
        return "expected-" + expected, None
    if case == 11:
        sensor = eo2_inputs("closed")
        reading = eo.check_observed_effect(*sensor)
        print("sensor", sensor[1], reading)
        if reading != "NO_EFFECT":
            return "movement", None
    return "pass", eo2_inputs(s.state)


class EO3(unittest.TestCase):
    def test_baseline(self):
        for case in range(1, 12):
            with self.subTest(case=case):
                self.assertEqual(history(case)[0], "pass")

    def test_pair(self):
        a, b = (history(case)[1] for case in (1, 2))
        self.assertEqual(a, b)
        results = [eo.check_observed_effect(*item) for item in (a, b)]
        print("paired", a, b, results)
        self.assertEqual(results, ["OK", "OK"])

    def test_controls(self):
        for case, fault, required in [(2, "always-A", "expected-B"),
                                      (1, "hidden", "expected-A"),
                                      (7, "split", "snapshot-0"),
                                      (10, "unchecked", "expected-UNKNOWN")]:
            with self.subTest(fault=fault):
                failure, _ = history(case, fault)
                print(fault, "failed check", failure)
                self.assertEqual(failure, required)
