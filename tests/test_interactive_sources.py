import json
import tempfile
import unittest
from pathlib import Path

from pydantic import SecretStr

from researchos.interactive import ProviderFailure, run_interactive, source_hosts


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.calls = []
        self.urls = []

    def send(self, host, path, key, body):
        self.calls.append(body)
        if path == "/search":
            return {"results": [{"url": u, "content": "sample"} for u in self.urls]}
        answer = {"sections": [{"heading": "A", "text": "B", "sources": [1]}]}
        payload = {"queries": ["asyncio"]} if len(self.calls) == 1 else answer
        msg = {"content": json.dumps(payload)}
        return {"choices": [{"finish_reason": "stop", "message": msg}]}

    def execute_query(self, query="根据Python官方文档比较 gather 和 TaskGroup"):
        key = SecretStr("fixture")
        return run_interactive(self.root, query, 32, key, key, send=self.send)

    def test_official_sources_only(self):
        good = "https://docs.python.org/3/library/asyncio-task.html"
        self.urls = [
            "https://docs.python.org.other.com/",
            "https://other.com@docs.python.org/",
            "http://docs.python.org/",
            good,
        ]
        result = self.execute_query()
        self.assertEqual(self.calls[1]["include_domains"], ["docs.python.org"])
        folder = self.root / result["run_id"]
        refs = json.loads((folder / "interactive.json").read_bytes())["refs"]
        self.assertEqual([ref[1] for ref in refs], [good])
        self.assertNotIn("other.com", str(self.calls[-1]))

    def test_unmet_constraint_blocks_synthesis(self):
        self.urls = ["https://other.org", "https://[broken"]
        with self.assertRaises(ProviderFailure):
            self.execute_query("site:docs.example.org sample")
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(list(self.root.rglob("report.md")))
        trace = next(self.root.rglob("trace.jsonl")).read_text()
        self.assertIn("sources.unsatisfied", trace)

    def test_explicit_and_unrestricted(self):
        self.assertEqual(source_hosts("只看site:A.org site:a.org"), ("a.org",))
        self.assertEqual(source_hosts("Python official docs"), ("docs.python.org",))
        self.urls = ["https://other.org/"]
        self.execute_query("Compare gather and TaskGroup")
        self.assertNotIn("include_domains", self.calls[1])

    def test_ambiguous_or_invalid_host_stops_before_model(self):
        for query in ("根据官方文档介绍 Redis", "site:*.org", "site:a.com/path"):
            with self.assertRaises(ProviderFailure):
                self.execute_query(query)
        self.assertEqual(self.calls, [])
