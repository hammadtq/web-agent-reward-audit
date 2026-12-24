"""Offline label and constant-baseline checks for the election extension."""
from collections import defaultdict
from unittest import TestCase

from jevlin_collect import load_cases, cutoff
from midterms_eval import CASES, rows


class Pairs(TestCase):
    def test_call_times_and_constant_prediction(self):
        questions = load_cases(CASES / "midterms.jsonl")
        answers = rows(CASES / "midterms-answers.jsonl")
        key = {a["id"]: a for a in answers}
        self.assertEqual((len(questions), len(answers), len(key)), (12, 12, 12))
        pairs = defaultdict(list)
        for item in questions:
            a = key[item["id"]]
            expected = "called" if cutoff(a["ap_call_time"]) <= cutoff(item["cutoff"]) else "not_called"
            self.assertEqual(a["answer"], expected)
            self.assertIn(item["cutoff"], item["question"])
            self.assertNotIn(a["ap_call_time"], item["question"])
            pairs[a["race_id"]].append((item["query"], expected))
        self.assertEqual(len(pairs), 6)
        for pair in pairs.values():
            self.assertEqual(len(pair), 2)
            self.assertEqual(pair[0][0], pair[1][0])
            self.assertEqual({x[1] for x in pair}, {"called", "not_called"})
        hits = sum(a["answer"] == "not_called" for a in answers)
        both = sum(all(label == "not_called" for _, label in p) for p in pairs.values())
        self.assertEqual((hits, both), (6, 0))
