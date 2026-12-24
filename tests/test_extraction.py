import json
import unittest
from unittest.mock import patch

import extraction
import replay
from sources import VERSIONS, load_inputs


class FollowUp(unittest.TestCase):
    def test_same_documents_new_question(self):
        inputs = load_inputs()
        prompts = list(extraction.prompts(inputs))
        self.assertEqual(len(prompts), 36)
        self.assertEqual(len({(a,v) for a,v,_ in prompts}), 36)
        for arm, version, message in prompts:
            self.assertIn(inputs[VERSIONS[version]][arm]["text"], message)
            self.assertIn(f"Python {version} ", message)
            self.assertNotIn("UNKNOWN", message)

    def test_offline_model_and_counts(self):
        with patch("socket.socket", side_effect=AssertionError("Offline only")):
            counts = extraction.score(extraction.DEFAULT)
            settings, _ = replay.read_outputs(replay.DEFAULT, load_inputs())
            for line in extraction.DEFAULT.read_text().splitlines():
                item = json.loads(line)
                self.assertTrue(all(item[k] == v for k, v in settings.items()))
            self.assertEqual(set(counts), {"archived", "later"})
            self.assertTrue(all(0 <= n <= len(VERSIONS) for n in counts.values()))
