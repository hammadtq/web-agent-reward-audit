"""No requests or real credentials, including when testing the installed SDK."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

import jevlin_collect as jc

CASE = dict(id="one", question="Had it happened?", query="public event",
            cutoff="2024-01-02T15:00:00Z")
DATE = jc.cutoff(CASE["cutoff"])
URL = "https://example.org/report"
SAVED = jc.cutoff("2024-01-01T15:00:00Z")


class GuardError(Exception):
    pass


def page(text="before", when=DATE, **changes):
    fields = dict(url=URL, status="ok", text=text, saved_at=SAVED if when else None,
                  saved_precision="second", saved_basis="capture", published=None,
                  attribution=None, next_offset=None, reason=None)
    fields.update(changes)
    return Obj(as_of=when, pages=[Obj(**fields)], usage=None)


class CollectorTest(unittest.TestCase):
    def setUp(self):
        self.trainer, self.worker = Mock(), Mock()
        self.trainer.run_keys.mint.return_value = Obj(secret="keep private", info=Obj(id="one"))
        self.sdk = Obj(Client=Mock(return_value=self.worker), RetryPolicy=Mock(),
                       SnapshotGuardError=GuardError, JevlinError=OSError)
        self.search = self.worker.search.return_value = Obj(
            as_of=DATE, filters_applied=Obj(source="key", cutoff=DATE),
            candidates=[Obj(status="ok", citations=[Obj(url=URL, saved_at=SAVED,
                published=None, snippet="verified excerpt", title="Source title")])],
            merged=[Obj(url=URL, title="Report", snippet="first", published=None),
                    Obj(url=URL + "/later", title="Next", snippet="second", published=None)],
            usage=Obj(cost_micros=0, cache_hit=True))
        self.worker.fetch.return_value = page()
        self.trainer.fetch.return_value = page("after", when=None)

    def test_uses_same_first_url_but_separate_keys(self):
        row = jc.collect(self.sdk, self.trainer, CASE, with_live=True)
        self.assertEqual([r["snippet"] for r in row["search"]["results"]], ["verified excerpt", ""])
        self.assertEqual(row["search"]["cost_micros"], 0)
        self.assertIsNone(row["live"]["cost_micros"])
        self.assertEqual((row["archived"]["text"], row["live"]["text"]), ("before", "after"))
        self.assertEqual(row["archived"]["saved_at"], "2024-01-01T15:00:00Z")
        self.assertEqual(self.sdk.Client.call_args.kwargs["pinned_as_of"], CASE["cutoff"])
        mint = self.trainer.run_keys.mint.call_args.kwargs
        self.assertEqual(mint["as_of"], CASE["cutoff"])
        self.assertEqual(mint["budget"], {"searches": 1, "reads": 1, "spend_micros": 25000})
        self.worker.search.assert_called_once_with(CASE["query"], view="merged",
                                                   max_results=6, use="evaluation")
        self.worker.fetch.assert_called_once_with([URL], max_chars=10000, use="evaluation")
        self.trainer.fetch.assert_called_once_with([URL], max_chars=10000)
        self.trainer.run_keys.revoke.assert_called_once_with("one")
        self.assertNotIn("keep private", json.dumps(row))

    def test_missing_archive_never_triggers_live_fallback(self):
        self.worker.fetch.return_value = page(status="failed", reason="not_saved_at_as_of")
        row = jc.collect(self.sdk, self.trainer, CASE)
        self.assertEqual(row["archived"]["status"], "missing")
        self.assertNotIn("text", row["archived"])
        self.assertEqual(row["live"]["status"], "skipped")
        self.trainer.fetch.assert_not_called()

    def test_optional_live_control_stays_separate_when_archive_missing(self):
        self.worker.fetch.return_value = page(status="failed", reason="blocked")
        row = jc.collect(self.sdk, self.trainer, CASE, with_live=True)
        self.assertEqual(row["archived"]["status"], "missing")
        self.assertEqual(row["live"]["text"], "after")

    def test_reject_bad_evidence(self):
        future = jc.cutoff("2024-01-02T15:00:01Z")
        for reply in (page(saved_at=None), page(saved_at=future), page(url=URL + "/new"),
                      page(published=future), page(when=future), page(when=None)):
            self.worker.fetch.return_value = reply
            result = jc.read(self.worker, URL, DATE)
            self.assertEqual(result["status"], "unverified")
            self.assertNotIn("text", result)
        self.assertEqual(jc.read(self.worker, URL, None)["status"], "ok")
        self.worker.fetch.return_value = page(when=DATE)
        self.assertEqual(jc.read(self.worker, URL, None)["status"], "unverified")

    def test_no_substitution_on_unverified_first_result(self):
        self.search.candidates[0].citations[0].url = URL + "/later"
        row = jc.collect(self.sdk, self.trainer, CASE, with_live=True)
        self.assertEqual(row["search"]["status"], "unverified")
        self.assertEqual(row["url"], URL)
        self.worker.fetch.assert_not_called()
        self.trainer.fetch.assert_not_called()

    def test_same_url_is_not_evidence_for_an_unrelated_excerpt(self):
        citation = self.search.candidates[0].citations[0]
        citation.snippet = ""
        self.search.merged[0].snippet = "post-cutoff answer"
        result = jc.search(self.worker, CASE)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["results"][0]["snippet"], "")
        self.assertIsNone(result["results"][0]["snippet_source"])
        self.assertNotIn("post-cutoff", json.dumps(result))
        citation.published = jc.cutoff("2024-01-02T15:00:01Z")
        self.assertEqual(jc.search(self.worker, CASE)["status"], "unverified")

    def test_empty_and_wrong_cutoff_searches(self):
        self.search.merged = []
        self.assertEqual(jc.search(self.worker, CASE)["status"], "missing")
        self.search.filters_applied.source = "request"
        self.assertEqual(jc.search(self.worker, CASE)["status"], "unverified")
        self.search.as_of = SAVED
        self.assertEqual(jc.search(self.worker, CASE)["results"], [])

    def test_error_does_not_expose_raw_exception(self):
        for exc, status in [(GuardError, "unverified"), (OSError, "error")]:
            self.worker.search.side_effect = exc("sensitive details")
            row = jc.collect(self.sdk, self.trainer, CASE, with_live=True)
            self.assertEqual(row["search"]["status"], status)
            self.assertNotIn("sensitive", json.dumps(row))
            self.trainer.fetch.assert_not_called()
        self.assertEqual(self.trainer.run_keys.revoke.call_count, 2)

    def test_interrupt_still_revokes(self):
        self.worker.search.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            jc.collect(self.sdk, self.trainer, CASE)
        self.trainer.run_keys.revoke.assert_called_once_with("one")

    def test_dry_run_no_requests_or_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cases.jsonl"
            path.write_text(json.dumps(dict(CASE, label="hidden")), encoding="utf-8")
            self.assertEqual(jc.load_cases(path), [CASE])
            with patch.object(jc, "collect") as fn, contextlib.redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(jc.main([str(path), "--with-live"]), 0)
                fn.assert_not_called()
                self.assertIn("Dry run", buf.getvalue())
            for records in [[CASE, CASE], [dict(CASE, cutoff="2024-01-01")], [{}]]:
                path.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    jc.load_cases(path)

    def test_real_sdk_with_fake_http(self):
        try:
            import jevlin
        except ImportError:
            self.skipTest("Optional contract check requires jevlin==0.3.0")
        calls = []

        def respond(method, url, *, body, headers, **_):
            data = json.loads(body) if body else {}
            path = url.split("/v1/")[-1]
            calls.append((method, path))
            code = 200
            if path == "run-keys":
                code = 201
                value = dict(data, id="run-id", active=True, key="sr-" + "x" * 32)
            elif path == "run-keys/run-id":
                value = {"id": "run-id", "revoked": True}
            elif path == "search":
                value = dict(as_of=CASE["cutoff"], use="evaluation",
                             filters_applied={"as_of": {"cutoff": CASE["cutoff"], "source": "key"}},
                             candidates=[{"provider": "archive", "status": "ok",
                                          "citations": [{"url": URL, "snippet": "from citation",
                                                         "saved_at": jc.utc(SAVED)}]}],
                             merged=[{"url": URL, "excerpts": ["before"]}])
            elif path == "fetch":
                value = {"pages": [{"status": "ok", "url": URL, "content": "live"}]}
                if data.get("use") == "evaluation":
                    value.update(as_of=CASE["cutoff"], use="evaluation")
                    value["pages"][0].update(content="old", saved_at=jc.utc(SAVED))
            else:
                self.fail("Unexpected request")
            return jevlin.HttpResponse(code, json.dumps(value).encode())

        with patch.object(jevlin.UrllibTransport, "request", side_effect=respond):
            trainer = jevlin.Client(key=jevlin.Secret("test-trainer"))
            row = jc.collect(jevlin, trainer, CASE, with_live=True)
        self.assertEqual(calls, [("POST", "run-keys"), ("POST", "search"), ("POST", "fetch"),
                                 ("DELETE", "run-keys/run-id"), ("POST", "fetch")])
        self.assertEqual(row["archived"]["text"], "old")
        self.assertEqual(row["live"]["text"], "live")
        first = row["search"]["results"][0]
        self.assertEqual((first["snippet"], first["snippet_source"]), ("from citation", "citation"))


if __name__ == "__main__":
    unittest.main()
