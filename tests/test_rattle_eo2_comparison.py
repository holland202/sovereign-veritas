"""EO-2 side of docs/RATTLE_EO2_COMPARISON.md. No Rattle toolchain required."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sovereign_veritas import effect_observation as eo


class CommandAndEffect(unittest.TestCase):
    def history(self, writes, *, initial="closed", observation_id="request-A"):
        # Independent fixtures reuse an ID to hold the request constant.
        action = {"capability": "valve", "requested": "open_valve",
                  "parameters": {"target": "V1"}}
        record = {"record_id": "request-A", "action": action, "decision": "ALLOW",
                  "metadata": {"execution_status": "SUCCEEDED"}}
        state = {"V1": initial, "V2": "closed"}
        before = state.copy()
        with TemporaryDirectory() as folder:
            command = Path(folder) / "command"
            payload = b"A open V1\n"
            self.assertEqual(command.write_bytes(payload), len(payload))
            self.assertEqual(command.read_bytes(), payload)

        # The test knows the writer. EO-2 gets only the two state snapshots.
        events = []
        for actor, target in writes:
            events.append((actor, target, state[target], "open"))
            state[target] = "open"
        observation = eo.make_observation(observation_id, action, before, state)
        return events, (record, observation, {"V1": "open"})

    def test_same_observation_different_writers(self):
        events_a, inputs_a = self.history([("A", "V1")])
        events_b, inputs_b = self.history([("B", "V1")])
        self.assertEqual(events_a, [("A", "V1", "closed", "open")])
        self.assertEqual(events_b, [("B", "V1", "closed", "open")])
        self.assertEqual(inputs_a, inputs_b)
        self.assertEqual(eo.check_observed_effect(*inputs_a), "OK")
        self.assertEqual(eo.check_observed_effect(*inputs_b), "OK")

    def test_no_movement(self):
        _, inputs = self.history([])
        self.assertEqual(eo.check_observed_effect(*inputs), "NO_EFFECT")

    def test_already_open(self):
        _, inputs = self.history([], initial="open")
        self.assertEqual(eo.check_observed_effect(*inputs), "UNOBSERVABLE")

    def test_other_change(self):
        _, inputs = self.history([("A", "V1"), ("B", "V2")])
        self.assertEqual(eo.check_observed_effect(*inputs), "WRONG_EFFECT")

    def test_mismatched_observation(self):
        _, inputs = self.history([("A", "V1")], observation_id="request-B")
        self.assertEqual(eo.check_observed_effect(*inputs), "BINDING_MISMATCH")
