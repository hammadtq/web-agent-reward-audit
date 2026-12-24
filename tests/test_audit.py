import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import audit
import replay


class RewardAudit(unittest.TestCase):
    def setUp(self):
        self.row = dict(id="ticket", earlier="open", later="closed",
                        cutoff_label="open", eventual_label="closed")

    def test_frozen_rows_without_network(self):
        with patch("socket.socket", side_effect=AssertionError("offline only")):
            report = audit.compare(audit.release_pairs())
        self.assertEqual(report["questions"], 18)
        self.assertEqual(len(report["changed"]), 12)
        self.assertEqual(len(report["opposite"]), 9)
        self.assertEqual(set(report["changed"]) - set(report["opposite"]),
                         {"3.13.16", "3.14.8", "3.14.10"})
        self.assertEqual(report["scores"]["cutoff"], {"earlier": 18, "later": 6, "delta": -12})
        self.assertEqual(report["scores"]["eventual"], {"earlier": 6, "later": 15, "delta": 9})

    def test_constant_reader(self):
        report = audit.compare(audit.release_pairs(replay.DEFAULT))
        self.assertEqual(report["scores"]["cutoff"]["earlier"], 12)
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["opposite"], [])

    def test_reversal_in_each_direction(self):
        reverse = dict(self.row, id="reverse", earlier="closed", later="open")
        report = audit.compare([self.row, reverse])
        self.assertEqual(report["scores"]["eventual"]["delta"], 0)
        self.assertEqual(report["opposite"], ["ticket", "reverse"])

    def test_exact_match_and_whitespace(self):
        report = audit.compare([dict(self.row, earlier=" open  ", later="CLOSED")])
        self.assertEqual(report["scores"]["cutoff"]["earlier"], 1)
        self.assertEqual(report["scores"]["eventual"]["later"], 0)
        self.assertEqual(report["opposite"], [])

    def test_invalid_rows(self):
        for bad in ([], [self.row, dict(self.row, id=" ticket ")], [None], [{}],
                    [dict(self.row, earlier=0)], [dict(self.row, cutoff_label=" ")]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                audit.compare(bad)

    def test_read_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "pairs.jsonl"
            file.write_text(json.dumps(self.row) + "\n")
            self.assertEqual(list(audit.read_pairs(file)), [self.row])
            file.write_text(json.dumps(self.row) + "\nnot json\n")
            with self.assertRaisesRegex(ValueError, "line 2"):
                audit.compare(audit.read_pairs(file))
