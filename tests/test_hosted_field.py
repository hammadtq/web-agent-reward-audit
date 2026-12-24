from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import cli_field as field
import cli_pairs as cli
import hosted
import replay
import sources


class ClaudeTest(unittest.TestCase):
    def test_no_network_and_fixed_results(self):
        with patch("subprocess.run", side_effect=AssertionError("offline")):
            inputs = sources.load_inputs()
            path = replay.DEFAULT.with_name("claude.jsonl")
            config, outputs = replay.read_outputs(path, inputs)
            self.assertEqual(config["model"], hosted.MODEL)
            self.assertIsNone(config["ollama"])
            self.assertEqual(len(outputs),54)
            records = list(replay.cases(inputs,sources.labels(),outputs))
            for arm, correct, known, unknown in (("none",0,12,18),("archived",6,18,12),("later",15,6,0)):
                group=[r for r in records if r["arm"]==arm]
                self.assertEqual([sum(r[k] for r in group) for k in ("exact","as_of","abstain","follows_packet")],
                                 [correct,known,unknown,18])
            self.assertAlmostEqual(sum(r["estimated_usd"] for r in field.rows(path)),0.225524)

    def test_changed_model_and_tool_use_fail(self):
        reply=dict(is_error=False,subtype="success",num_turns=1,modelUsage={"other":{}},
                   usage={},result="UNKNOWN",total_cost_usd=0)
        with self.assertRaises(ValueError):
            hosted.check_response(reply,hosted.MODEL)
        reply["modelUsage"]={hosted.MODEL:{}}
        self.assertEqual(hosted.check_response(reply,hosted.MODEL)["output"],"UNKNOWN")
        reply["usage"]={"server_tool_use":{"web_search_requests":1}}
        with self.assertRaises(ValueError):
            hosted.check_response(reply,hosted.MODEL)

    def test_budget_and_no_tools(self):
        args=hosted.command(hosted.MODEL)
        self.assertEqual(args[args.index("--tools")+1],"")
        self.assertEqual(args[args.index("--max-budget-usd")+1],"0.03")
        self.assertIn("--no-session-persistence",args)
        self.assertIn("--strict-mcp-config",args)

    def test_resume_checks_prompts(self):
        with tempfile.TemporaryDirectory() as folder, patch("subprocess.check_output",return_value="fake"), patch("hosted.one") as call:
            out=Path(folder)/"run.jsonl"
            out.write_text('{"output":"UNKNOWN","version":"wrong"}\n')
            with self.assertRaises(ValueError):
                hosted.record(out,resume=True)
            call.assert_not_called()


class FieldTest(unittest.TestCase):
    def setUp(self):
        self.meta=field.rows(field.RECEIPTS)
        self.answers=field.rows(field.OUTPUTS)

    def test_coverage_and_cost(self):
        self.assertEqual(cli.summary(self.meta),
                         dict(cases=12,pairs=11,timestamp_checks=0,cost_micros=92000,unknown_charges=0))
        self.assertTrue(all(r["search"]["saved_at"] is None and r["archived"]["saved_at"] is None
                            for r in self.meta))
        self.assertFalse(self.meta[-1]["matched"])

    def test_frozen_report(self):
        with patch("subprocess.run",side_effect=AssertionError("offline")):
            result=field.score(self.meta,self.answers)
        self.assertEqual(result["complete_races"],5)
        self.assertEqual(result["changed"],["5b1e0d41321e"])
        for key, correct, abstain, malformed in (("closed",1,8,1),("archived",2,7,2),("live",2,5,3)):
            self.assertEqual(result[key],dict(correct=correct,unknown=abstain,malformed=malformed,both_correct=0))
        self.assertAlmostEqual(result["estimated_usd"],0.211148)

    def test_malformed_sets(self):
        for rows in (self.answers[:-1],self.answers+self.answers[:1],
                     [dict(self.answers[0],model="mismatch")]+self.answers[1:]):
            with self.assertRaises(ValueError):
                field.score(self.meta,rows)
        with self.assertRaises(ValueError):
            field.score(self.meta[::-1],self.answers)

    def test_no_private_page_text(self):
        for item in self.meta:
            for mode in cli.MODES:
                self.assertFalse({"snippet","text","content","request_id","results"} & item[mode].keys())
        self.assertTrue(all(row["output"] in ("called","not_called","unknown","malformed") for row in self.answers))

    def test_invalid_receipt_pair(self):
        first = self.meta[0]
        for invalid in (dict(first, live=dict(first["live"], url="https://wrong.example/")),
                        dict(first, live=dict(first["live"], status="missing")),
                        dict(first, archived=dict(first["archived"], body_sha256=None))):
            with self.assertRaises(ValueError):
                field.score([invalid, *self.meta[1:]], self.answers)

    def test_reject_wrong_echo(self):
        with tempfile.TemporaryDirectory() as folder:
            case=cli.load_cases(cli.CASES)[0]
            envelope=dict(ok=True,command="search",result={"as_of":"2026-11-05T19:30:00Z"})
            (Path(folder)/(case["id"]+"-search.json")).write_text(json.dumps(envelope))
            with self.assertRaises(ValueError):
                cli.request(Path(folder),case,"search")

    def test_missing_private_receipt_cannot_trigger_a_paid_call(self):
        with tempfile.TemporaryDirectory() as folder, patch("subprocess.run") as cmd:
            with self.assertRaises(FileNotFoundError):
                cli.request(Path(folder),cli.load_cases(cli.CASES)[0],"search")
            cmd.assert_not_called()
