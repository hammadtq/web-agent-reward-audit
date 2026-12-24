import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import local_model
import pilot
import replay
import sources


class ReleaseAudit(unittest.TestCase):
    def setUp(self):
        self.inputs = sources.load_inputs()
        self.labels = sources.labels()
        self.messages = list(pilot.tasks(self.inputs))

    def test_arms(self):
        self.assertEqual(Counter(a for a, *_ in self.messages),
                         {"none": 18, "archived": 18, "later": 18})
        for arm, v, m in self.messages:
            self.assertIn(f"Python {v}?", m)
            for hidden in ("2026-04-06T", "https://", "python.org", "sha256"):
                self.assertNotIn(hidden, m)
            if arm == "none":
                self.assertNotRegex(m, r"\d{4}-\d\d-\d\d")
            else:
                self.assertIn(self.inputs[sources.VERSIONS[v]][arm]["text"], m)

    def test_headings_and_prereleases(self):
        before = sources.rows(self.inputs["0745"]["archived"]["text"])
        after = sources.rows(self.inputs["0745"]["later"]["text"])
        self.assertEqual(before["3.14.4"], ("Expected", "2026-04-07"))
        self.assertEqual(after["3.14.4"], ("Actual", "2026-04-07"))
        self.assertEqual(after["3.14.5"], ("Actual", "2026-05-10"))
        with self.assertRaises(ValueError):
            sources.rows("- 3.14.5: Sunday, 2026-05-10")
        with self.assertRaises(ValueError):
            sources.rows("Actual:\n- 3.14.5: Sunday, 2026-05-10\n" * 2)
        with self.assertRaises(ValueError):
            sources.section(".. release schedule: bugfix\nActual:")

    def test_independent_labels(self):
        self.assertEqual(sources.release_date("<strong>Release date:</strong> Sept. 30, 2026"),
                         "2026-09-30")
        with self.assertRaises(ValueError):
            sources.release_date("Last updated Sept. 30, 2026")
        outputs = {(arm, v): "UNKNOWN" for arm, v, _ in self.messages}
        data = [x for x in replay.cases(self.inputs, self.labels, outputs)
                if x["arm"] == "archived"]
        self.assertEqual(sum(x["newly_confirmed"] for x in data), 12)
        self.assertEqual(sum(x["later_pep"] != x["scheduled"] for x in data), 10)
        self.assertEqual(sum(x["as_of"] for x in data), 12)
        self.assertEqual(sum(x["exact"] for x in data), 0)
        self.assertEqual({x["version"] for x in data if x["later_pep"] != x["python_org"]},
                         {"3.13.16", "3.14.8", "3.14.10"})

    def test_mismatch_really_changes_credit(self):
        outputs = {(arm, v): "2026-10-01" for arm, v, _ in self.messages}
        data = list(replay.cases(self.inputs, self.labels, outputs))
        sample = next(x for x in data if x["arm"] == "later" and x["version"] == "3.14.8")
        self.assertTrue(sample["pep_match"] and sample["follows_packet"])
        self.assertFalse(sample["exact"] or sample["as_of"])

    def test_corrupt_input(self):
        self.inputs["0745"]["archived"]["text"] += "\nUnexpected"
        with patch.object(Path, "read_text", return_value=json.dumps(self.inputs)):
            with self.assertRaises(ValueError):
                sources.load_inputs()

    def test_output_validation(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "generations.jsonl"
            with patch("pilot.identify", return_value=dict(model="mock", digest="mock",
                                                          options={}, ollama="mock")), \
                    patch("pilot.chat", return_value="UNKNOWN"), \
                    patch("sys.stdout"):
                pilot.run(path, "mock", 11434)
            _, out = replay.read_outputs(path, self.inputs)
            self.assertEqual(len(out), 54)
            lines = path.read_text().splitlines()
            for changed in (lines[:-1], lines + lines[:1],
                            [lines[0].replace('"mock"', '"other"')] + lines[1:],
                            [lines[0].replace('"prompt_sha256": "', '"prompt_sha256": "x')] + lines[1:]):
                path.write_text("\n".join(changed))
                with self.assertRaises(ValueError):
                    replay.read_outputs(path, self.inputs)

    def test_local_transport(self):
        with self.assertRaises(ValueError):
            local_model.chat("hi", "some-model:cloud", 11434)
        with patch("local_model.request", return_value={"done": True, "message": {"content": " UNKNOWN "}}) as req:
            self.assertEqual(local_model.chat("What?", "local", 11434), "UNKNOWN")
            self.assertEqual(req.call_args.args[-1]["messages"], [{"role": "user", "content": "What?"}])

    def test_frozen_outputs(self):
        with patch("socket.socket", side_effect=AssertionError("No network in replay")):
            _, out = replay.read_outputs(replay.DEFAULT, self.inputs)
            self.assertEqual(len(list(replay.cases(self.inputs, self.labels, out))), 54)


if __name__ == "__main__":
    unittest.main()
