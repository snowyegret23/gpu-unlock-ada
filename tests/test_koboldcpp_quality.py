import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "diagnostics" / "bench"))
import koboldcpp_bench as bench
from koboldcpp_quality import Ledger


def tokens(text):
    return 1 + len(re.findall(r"[A-Za-z]+|[0-9]{1,3}|[^\w\s]", text))


def solve(prompt):
    ledger, question = prompt.split("\nEnd of records.\nQuestion: ")
    if "last check in" in question:
        courier = re.search(r"C[0-9]{6}", question)[0]
        return re.findall(rf"Courier {courier} checked in at station (T[0-9]+)\.", ledger)[-1]
    if "assigned to courier" in question:
        courier = re.search(r"C[0-9]{6}", question)[0]
        parcel = re.search(rf"Courier {courier} was assigned parcel (P[0-9]+)\.", ledger)[1]
    else:
        parcel = re.search(r"P[0-9]{6}", question)[0]
    seal = re.search(rf"Parcel {parcel} bears seal (S[0-9]+)\.", ledger)
    return seal[1] if seal else "UNKNOWN"


class Transport:
    def __init__(self):
        self.capacity = 262144
        self.model = "local-test-model"
        self.state = {"idle": 1, "queue": 0, "total_gens": 0}
        self.generations = []
        self.adjust = lambda index, params, result, perf: None

    def open(self, request, timeout):
        path = urlsplit(request.full_url).path
        if request.get_method() == "GET":
            data = {
                "/api/extra/true_max_context_length": {"value": self.capacity},
                "/api/extra/version": {"version": "fixture"},
                "/api/v1/model": {"result": self.model},
                "/api/extra/perf": self.state,
            }[path]
        else:
            params = json.loads(request.data)
            size = tokens(params["prompt"])
            if path == "/api/extra/tokencount":
                data = {"value": size}
            elif path == "/api/v1/generate":
                if params["ban_eos_token"]:
                    answer, length = "sequence", params["max_length"]
                else:
                    answer = " " + solve(params["prompt"]).lower() + "\n"
                    length = tokens(answer)
                self.state.update(total_gens=self.state["total_gens"] + 1, last_seed=params["sampler_seed"],
                                  last_input_count=size, last_token_count=length,
                                  last_process_time=1, last_eval_time=1)
                result = {"text": answer, "prompt_tokens": size, "completion_tokens": length}
                self.adjust(len(self.generations), params, result, self.state)
                self.generations.append((params["max_context_length"], params["ban_eos_token"]))
                data = {"results": [result]}
            else:
                raise AssertionError(path)
        return io.BytesIO(json.dumps(data).encode("utf-8"))


class QualityTest(unittest.TestCase):
    def setUp(self):
        self.transport = Transport()
        self.enterContext(patch("urllib.request.build_opener", return_value=self.transport))
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.directory / "quality.json"

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = bench.main([str(arg) for arg in args])
        return code, out.getvalue() + err.getvalue()

    def quality(self, *args):
        return self.invoke("quality", "--output", self.output, *args)

    def report(self):
        return json.loads(self.output.read_text(encoding="utf-8"))

    def test_two_full_windows_and_exact_scoring(self):
        def wrong_answers(index, params, result, perf):
            if index == 7:
                result["text"] = "Maybe " + result["text"].strip() + " or S999999."
            if index == 10:
                courier = re.search(r"courier (C[0-9]+) last", params["prompt"])[1]
                result["text"] = re.search(rf"{courier} checked in at station (T[0-9]+)", params["prompt"])[1]
            if index == 11:
                result["text"] = "S999999"
            perf["last_token_count"] = result["completion_tokens"] = tokens(result["text"])

        self.transport.adjust = wrong_answers
        code, output = self.quality()
        self.assertEqual(code, 0, output)
        data = self.report()
        self.assertEqual(data["delta_256k_minus_128k_pp"], -50)
        self.assertEqual(data["config"]["model"], "local-test-model")
        left, right = data["contexts"]
        self.assertEqual([r["summary"]["correct"] for r in (left, right)], [6, 3])
        self.assertEqual(right["summary"]["by_task"]["recall_50"]["accuracy"], 0)
        for result, window in zip((left, right), (131072, 262144)):
            self.assertEqual(result["context"], window)
            self.assertEqual(result["status"], "complete")
            trial, = result["trials"]
            for depth, offset in trial["anchor_group_start_tokens"].items():
                self.assertAlmostEqual(offset / window, int(depth) / 100, delta=0.005)
            for case in trial["cases"]:
                self.assertTrue(window - 136 <= case["prompt_tokens"] <= window - 40)
                self.assertEqual(case["prompt_tokens"], case["server_prompt_tokens"])
                self.assertLess(case["generated_tokens"], 32)
                self.assertRegex(case["prompt_sha256"], r"^[a-f0-9]{64}$")
        pairs = zip(left["trials"][0]["cases"], right["trials"][0]["cases"])
        for a, b in pairs:
            self.assertEqual((a["task"], a["expected"], a["question"]), (b["task"], b["expected"], b["question"]))
            self.assertNotEqual(a["prompt_sha256"], b["prompt_sha256"])
        self.assertEqual(self.transport.generations, [(131072, False)] * 6 + [(262144, False)] * 6)

    def test_capacity_does_not_create_a_score(self):
        self.transport.capacity = 131072
        code, output = self.quality("--contexts", "256K", "131072")
        self.assertEqual(code, 1, output)
        unsupported, complete = self.report()["contexts"]
        self.assertEqual((unsupported["status"], unsupported["summary"], unsupported["trials"]), ("unsupported", None, []))
        self.assertEqual(complete["summary"]["correct"], 6)
        self.assertIsNone(self.report()["delta_256k_minus_128k_pp"])
        self.assertEqual(len(self.transport.generations), 6)
        original = self.output.read_bytes()
        self.assertIn("already exists", self.quality()[1])
        self.assertEqual(original, self.output.read_bytes())

    def test_incomplete_generation_is_never_graded(self):
        for field, value in [("last_input_count", 8192), ("last_seed", 0), ("stop_reason", -2),
                             ("last_token_count", 33)]:
            with self.subTest(field=field):
                self.output = self.directory / f"{field}.json"
                self.transport.state.pop("stop_reason", None)
                self.transport.generations.clear()

                def invalidate_second(index, params, result, perf):
                    if index == 1:
                        perf[field] = value

                self.transport.adjust = invalidate_second
                code, output = self.quality()
                self.assertEqual(code, 1, output)
                failed, pending = self.report()["contexts"]
                self.assertEqual((failed["status"], pending["status"]), ("error", "not_run"))
                self.assertEqual(len(failed["trials"][0]["cases"]), 1)
                self.assertIsNone(failed["summary"])
                self.assertIsNone(self.report()["delta_256k_minus_128k_pp"])

    def test_seed_and_growth_preserve_ledger_evidence(self):
        first, same, other = Ledger(9), Ledger(9), Ledger(10)
        original = first.document(1200)
        grown = first.document(2400)
        self.assertEqual(first.document(1200), original)
        self.assertEqual(same.document(2400), grown)
        self.assertNotEqual(other.document(2400), grown)
        for ledger in (original, grown):
            for question in first.questions:
                self.assertEqual(solve(ledger + question.suffix), question.answer)

    def test_repeated_run_recreates_each_prompt(self):
        args = ("--contexts", "128k", "--repeat", 2, "--seed", 42)
        self.assertEqual(self.quality(*args)[0], 0)
        trials = self.report()["contexts"][0]["trials"]
        self.assertEqual([t["seed"] for t in trials], [42, 43])
        self.assertNotEqual(trials[0]["cases"][0]["prompt_sha256"], trials[1]["cases"][0]["prompt_sha256"])
        self.output = self.directory / "rerun.json"
        self.assertEqual(self.quality(*args)[0], 0)
        self.assertEqual(trials, self.report()["contexts"][0]["trials"])

    def test_model_swap_invalidates_comparison(self):
        def switch_model(index, params, result, perf):
            if index == 6:
                self.transport.model = "different-model"

        self.transport.adjust = switch_model
        code, output = self.quality()
        self.assertEqual(code, 1, output)
        left, right = self.report()["contexts"]
        self.assertEqual((left["status"], right["status"]), ("complete", "error"))
        self.assertIsNone(right["summary"])
        self.assertIsNone(self.report()["delta_256k_minus_128k_pp"])

    def test_speed_entry_points_keep_their_workload(self):
        paths = [self.directory / "baseline.json", self.directory / "candidate.json"]
        for path in paths:
            code, output = self.invoke("run", "--context", 131072, "--prompt-tokens", 125000,
                                       "--generate", 32, "--repeat", 1, "--warmup", 0,
                                       "--settings-id", "same", "--label", path.stem, "--output", path)
            self.assertEqual(code, 0, output)
            sample, = json.loads(path.read_text(encoding="utf-8"))["samples"]
            self.assertEqual((sample["server_prompt_tokens"], sample["generated_tokens"]), (125000, 32))
        self.assertEqual(self.invoke("compare", *paths)[0], 0)
        self.assertEqual(self.transport.generations, [(131072, True)] * 2)


if __name__ == "__main__":
    unittest.main()
