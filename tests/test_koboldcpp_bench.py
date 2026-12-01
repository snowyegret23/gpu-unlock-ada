"""Exercise the KoboldCpp benchmark CLI against a local API fixture."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "diagnostics" / "bench" / "koboldcpp_bench.py"


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        state = self.server.state
        routes = {
            "/api/extra/version": {"version": "test-1"},
            "/api/v1/model": {"result": "fixture-model"},
            "/api/extra/true_max_context_length": {"value": 131072},
            "/api/extra/perf": state,
        }
        self.respond(routes.get(self.path, {"error": "unknown"}), 200 if self.path in routes else 404)

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        count = len(payload["prompt"].split())
        if self.path == "/api/extra/tokencount":
            self.respond({"value": count})
            return
        if self.path != "/api/v1/generate":
            self.respond({"error": "unknown"}, 404)
            return
        self.server.prompts.append(payload)
        generated = payload["max_length"] - int(self.server.failure == "short")
        self.server.state.update({
            "total_gens": self.server.state["total_gens"] + (2 if self.server.failure == "race" else 1),
            "last_seed": payload["sampler_seed"],
            "last_input_count": count - (64 if self.server.failure == "truncated" else 0),
            "last_token_count": generated,
            "last_process_time": 0.125,
            "last_eval_time": 0.25,
        })
        self.respond({"results": [{"text": "test output", "completion_tokens": generated}]})

    def log_message(self, *_):
        pass


class KoboldCppBenchmarkTest(unittest.TestCase):
    def setUp(self):
        self.api = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.api.failure = None
        self.api.state = {"total_gens": 0, "queue": 0, "idle": 1}
        self.api.prompts = []
        thread = threading.Thread(target=self.api.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.api.server_close)
        self.addCleanup(self.api.shutdown)
        self.url = f"http://127.0.0.1:{self.api.server_port}"
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def invoke(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8", timeout=15,
                              env={**os.environ, "PYTHONIOENCODING": "utf-8"})

    def record(self, label, *args):
        return self.invoke("run", "--url", self.url, "--context", "131072", "--prompt-tokens", "125000",
                           "--generate", "32", "--repeat", "2", "--label", label,
                           "--settings-id", "same_settings", "--output", self.root / f"{label}.json", *args)

    def test_end_to_end_long_context_and_comparison(self):
        a, b = self.root / "baseline.json", self.root / "candidate.json"
        for label in ("baseline", "candidate"):
            result = self.record(label)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        measured = json.loads(a.read_text(encoding="utf-8"))
        self.assertEqual([125000, 125000], [row["server_prompt_tokens"] for row in measured["samples"]])
        self.assertEqual(128.0, measured["summary"]["generation_tps"]["median"])
        self.assertEqual(self.api.prompts[:3], self.api.prompts[3:])
        self.assertEqual(3, len({row["prompt"] for row in self.api.prompts}))
        self.assertNotIn("test output", a.read_text(encoding="utf-8"))
        result = self.invoke("compare", a, b)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("generation_tps: 128.000 -> 128.000 (+0.00%)", result.stdout)
        changed = json.loads(b.read_text(encoding="utf-8"))
        changed["config"]["settings_id"] = "different"
        b.write_text(json.dumps(changed), encoding="utf-8")
        self.assertIn("Workloads do not match: settings_id", self.invoke("compare", a, b).stderr)

    def test_does_not_overwrite(self):
        original = self.root / "existing.json"
        original.write_text("keep", encoding="utf-8")
        result = self.record("existing")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(original.read_text(encoding="utf-8"), "keep")
        self.assertEqual(self.api.prompts, [])

    def test_rejects_invalid_measurements(self):
        for failure, message in (("race", "Another request"), ("short", "decode tokens"),
                                 ("truncated", "Prompt token mismatch")):
            with self.subTest(failure=failure):
                self.api.failure = failure
                result = self.record(failure, "--prompt-tokens", "128")
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)
                self.assertFalse((self.root / f"{failure}.json").exists())

    def test_public_url_rejected(self):
        result = self.record("remote", "--url", "https://example.com:443")
        self.assertEqual(result.returncode, 1)
        self.assertIn("loopback", result.stderr)
        self.assertEqual(self.api.prompts, [])


if __name__ == "__main__":
    unittest.main()
