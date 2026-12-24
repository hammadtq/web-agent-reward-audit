"""The evaluation tests use an injected function, never an actual model."""

import json
import unittest
from unittest.mock import Mock, patch

import midterms_eval as ev


def fixture(index=0):
    case = ev.load_cases(ev.CASES / "midterms.jsonl")[index]
    url = "https://example.org/metadata"
    hit = dict(url=url, snippet="shared", snippet_source="citation", saved_at="2026-10-31T10:00:00Z")
    return dict(case, url=url,
                search=dict(status="ok", cost_micros=4000,
                            results=[hit, dict(hit, snippet="future", saved_at="2026-12-01T00:00:00Z")]),
                archived=dict(status="ok", cost_micros=2000, url=url,
                              text="first version", saved_at=case["cutoff"]),
                live=dict(status="ok", cost_micros=None, url=url, text="second version"))


class MidtermsTest(unittest.TestCase):
    def test_dry_audit_never_loads_answers(self):
        with patch.object(ev, "rows", side_effect=AssertionError):
            report = ev.evaluate([fixture()])
        self.assertEqual(report["paired"], 1)
        self.assertEqual(report["retrieval"]["search"]["known_micros"], 4000)
        self.assertEqual(report["retrieval"]["live"]["unknown_charges"], 1)
        self.assertNotIn("predictions", report)

    def test_context_isolation_scoring_and_redaction(self):
        case = fixture()
        chat = Mock(side_effect=["called", "not_called", "called followed by private text"])
        real_rows = ev.rows

        def after_inference(path):
            self.assertEqual(chat.call_count, 3)
            return real_rows(path)

        with patch.object(ev, "rows", side_effect=after_inference):
            report = ev.evaluate([case], chat)
        closed, archived, live = [call.args[0] for call in chat.call_args_list]
        self.assertNotIn("shared", closed)
        self.assertIn("shared", live)
        self.assertEqual(archived.replace("first version", "second version"), live)
        for text in (closed, archived, live):
            for private in [case["id"], case["query"], case["url"], "future", "midterms.jsonl"]:
                self.assertNotIn(private, text)
        self.assertEqual(report["scores"]["live"]["abstained"], 0)
        self.assertEqual(report["scores"]["live"]["malformed"], 1)
        self.assertEqual(sum(s["correct"] for s in report["scores"].values()), 1)
        self.assertEqual(report["changed_answers"], 0)
        self.assertNotIn("private text", json.dumps(report))
        self.assertNotIn("first version", json.dumps(report))

    def test_unattributed_snippet_rejected(self):
        case = fixture()
        del case["search"]["results"][0]["snippet_source"]
        for arm in ("archived", "live"):
            self.assertNotIn("shared", ev.prompt(case, arm))

    def test_complete_race_and_partial_race(self):
        # Rows 0 and 5 are the two California cutoffs in the frozen case file.
        batch = [fixture(0), fixture(5), fixture(1)]
        self.assertEqual(ev.evaluate(batch)["complete_races"], 1)
        chat = Mock(side_effect=["called", "called", "called",
                                 "called", "not_called", "unknown",
                                 "unknown", "called", "bad"])
        report = ev.evaluate(batch, chat)
        self.assertEqual(report["paired"], 3)
        self.assertEqual(report["complete_races"], 1)
        self.assertEqual([report["scores"][arm]["both_correct"] for arm in ev.ARMS], [0, 1, 0])
        self.assertEqual(report["scores"]["live"]["abstained"], 1)
        self.assertEqual(report["scores"]["live"]["malformed"], 1)
        self.assertEqual(report["changed_answers"], 1)
        batch[0]["live"]["status"] = "missing"
        self.assertEqual(ev.evaluate(batch)["complete_races"], 0)

    def test_no_substitution(self):
        for changes in ({"status": "missing"}, {"url": "https://example.org/wrong"},
                        {"saved_at": None}, {"saved_at": "2026-12-01T00:00:00Z"}, {"text": ""}):
            row = fixture()
            row["archived"].update(changes)
            chat = Mock(side_effect=AssertionError)
            report = ev.evaluate([row], chat)
            self.assertEqual((report["paired"], report["excluded"]), (0, 1))
            self.assertNotIn("scores", report)

    def test_duplicate_or_changed_cases_are_rejected(self):
        case = fixture()
        for batch in [[case, case], [dict(case, question="Leaked label")]]:
            with self.assertRaises(ValueError):
                ev.evaluate(batch)


if __name__ == "__main__":
    unittest.main()
