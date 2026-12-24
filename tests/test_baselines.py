"""Check the two offline article examples against the saved cases."""
from unittest import TestCase

from baselines import clock_guess, election_results, reader_results


class Baselines(TestCase):
    def test_cutoff_is_inclusive_at_seven_utc(self):
        self.assertEqual(clock_guess("2026-11-04T06:59:59Z"), "not_called")
        self.assertEqual(clock_guess("2026-11-04T07:00:00Z"), "called")

    def test_full_and_matched_election_groups(self):
        results = {(subset, name): score for subset, name, score in election_results()}
        self.assertEqual(results, {
            ("all", "always not_called"): (6, 12, 0, 6),
            ("all", "clock only"): (10, 12, 4, 6),
            ("matched", "always not_called"): (6, 11, 0, 5),
            ("matched", "clock only"): (9, 11, 3, 5),
        })

    def test_reader_must_beat_both_constants(self):
        self.assertEqual(dict(reader_results()), {
            "Qwen": (0, 6, 12, 12, False),
            "Claude": (6, 6, 12, 12, True),
            "always UNKNOWN": (0, 6, 12, 12, False),
            "always 2026-02-03": (2, 6, 0, 12, False),
        })
