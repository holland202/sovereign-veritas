"""EO-3 A2 (docs/EO3_PREREG.md, Amendment A2, registered before this file existed).

Deletes one check at a time from the unchanged model in test_eo3.py and runs every case under every deletion.
Matrix: python3 tests/test_eo3_a2.py      Tests: python3 -m unittest discover -s tests -p test_eo3_a2.py -v
"""
import contextlib
import io
import sys
import types
import unittest
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
SRC = (HERE / "test_eo3.py").read_text(encoding="utf-8")
START, END = ("closed", 0), ("open", 1)

VARIANTS = {
    "12a": lambda e: (replace(e, writer="B"),),
    "12b": lambda e: (replace(e, token="gb"),),
    "13": lambda e: (replace(e, operation="close"),),
    "14a": lambda e: (replace(e, before="open"),),
    "14b": lambda e: (replace(e, prior=1),),
    "15a": lambda e: (replace(e, after="closed"),),
    "15b": lambda e: (replace(e, resulting=2),),
    "16": lambda e: (replace(e, sequence=2),),
    "17": lambda e: (e, e),
}
EXPECTED = {**{str(c): "pass" for c in range(1, 12)}, **{v: "UNKNOWN" for v in VARIANTS}, "valid-A": "A", "valid-B": "B"}

# name: (old, new, {case: value registered for this deletion})
SUBS = {
    "S1 grant mapping": ('if (GRANTS.get(event.token) == (event.writer, "V1", "open", start[1])\n            and event.target',
                         'if (event.target', {"12a": "B", "12b": "A"}),
    "S2 target": ('and event.target == "V1" and event.operation', 'and event.operation', {"10": "expected-UNKNOWN"}),
    "S3 operation": (' and event.operation == "open"\n', '\n', {"13": "A"}),
    "S4 before/prior": ('            and start == (event.before, event.prior) == ("closed", 0)\n', '', {"14a": "A", "14b": "A"}),
    "S5 after/resulting": ('            and end == (event.after, event.resulting) == ("open", start[1] + 1)\n', '',
                           {"15a": "A", "15b": "A"}),
    "S6 sequence": ('\n            and event.sequence == 1):', '):', {"16": "A"}),
    "S7 event count": ('if len(events) != 1:', 'if not events:', {"17": "A"}),
    "S8 resource grant mapping": ('if (GRANTS.get(token) != (caller, target, op, expected)\n                or token',
                                  'if (token', {"6": "status"}),
    "S9 resource stale version": (' or expected != s.version):', '):', {"3": "status", "4": "status"}),
    "S10 resource constant-A": ('event = Event(token, caller,', 'event = Event(token, "A",', {"2": "snapshot-0", "4": "snapshot-0"}),
    "S11 resource spent grant": ('or token in s.spent or expected', 'or expected', {}),
}
# Observed in the first run and not registered: Q4 is REFUTED. SUBS keeps the registered values unchanged.
UNREGISTERED = {"S10 resource constant-A": {"valid-B": "UNKNOWN"}}
COMMENT_ONLY = ("# start/end are observed", "# start and end are observed")
RAISES = ('if len(events) != 1:', 'if events[99] != 1:')


def load(old=None, new=None):
    """The model with one exact edit. Anything but one match is an error, not a detection."""
    if old is not None and SRC.count(old) != 1:
        raise AssertionError(f"edit matches {SRC.count(old)} times: {old!r}")
    module = types.ModuleType("eo3_model")
    sys.modules["eo3_model"] = module  # dataclasses look their module up
    exec(compile(SRC if old is None else SRC.replace(old, new), "eo3_model", "exec"), module.__dict__)
    return module


def value(fn):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return fn()
    except Exception as exc:  # noqa: BLE001  recorded as an error, never as a detection
        return f"ERROR {type(exc).__name__}"


def event_of(m, caller, token):
    resource = m.Resource()
    if resource.apply(caller, token) != "ack":
        raise RuntimeError("fixture did not commit")
    return resource.current.events[0]


def run_all(m):
    out = {str(c): value(lambda c=c: m.history(c)[0]) for c in range(1, 12)}
    for name, change in VARIANTS.items():
        out[name] = value(lambda change=change: m.attribute(START, END, change(event_of(m, "A", "ga"))))
    out["valid-A"] = value(lambda: m.attribute(START, END, (event_of(m, "A", "ga"),)))
    out["valid-B"] = value(lambda: m.attribute(START, END, (event_of(m, "B", "gb"),)))
    return out


def differences(m):
    got = run_all(m)
    if set(got) != set(EXPECTED):
        raise AssertionError("missing cases")
    return {c: v for c, v in got.items() if v != EXPECTED[c]}


class EO3A2(unittest.TestCase):
    def test_q1_unmodified(self):
        self.assertEqual(run_all(load()), EXPECTED)

    def test_recorded_outcome_every_substitution(self):
        """Q2 and Q3 as registered; Q4 refuted by exactly the one recorded extra failure."""
        for name, (old, new, registered) in SUBS.items():
            with self.subTest(substitution=name):
                self.assertEqual(differences(load(old, new)), {**registered, **UNREGISTERED.get(name, {})})

    def test_instrument_comment_edit_detects_nothing(self):
        self.assertEqual(differences(load(*COMMENT_ONLY)), {})

    def test_instrument_exception_is_error_not_detection(self):
        diff = differences(load(*RAISES))
        self.assertTrue(diff)
        self.assertEqual({v for c, v in diff.items() if c in VARIANTS}, {"ERROR IndexError"})


def main():
    print("unmodified", run_all(load()))
    detected = matched = recorded = 0
    for name, (old, new, registered) in SUBS.items():
        diff = differences(load(old, new))
        error = any(v.startswith("ERROR") for v in diff.values())
        detected += bool(diff) and not error
        matched += diff == registered
        recorded += diff == {**registered, **UNREGISTERED.get(name, {})}
        print(f"{'ERROR' if error else 'DETECTED' if diff else 'SURVIVED':9}{name:28}{diff}"
              f"{'' if diff == registered else '   REGISTERED ' + str(registered)}")
    print("comment-only edit", differences(load(*COMMENT_ONLY)))
    print("raising edit     ", differences(load(*RAISES)))
    print(f"detected {detected} of {len(SUBS)}; {matched} of {len(SUBS)} rows exactly as registered")
    print(f"Q4 {'HELD' if matched == len(SUBS) else 'REFUTED'}; recorded outcome reproduced in {recorded} of {len(SUBS)} rows")
    return 0 if recorded == len(SUBS) and run_all(load()) == EXPECTED else 1


if __name__ == "__main__":
    sys.exit(main())
