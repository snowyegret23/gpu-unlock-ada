"""Measure local KoboldCpp inference; compare matching runs without changing GPU state."""
import argparse
import ipaddress
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = 1
METRICS = ("prompt_tps", "generation_tps", "wall_seconds")


class BenchError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def local_url(value):
    try:
        parts = urllib.parse.urlsplit(value)
        host = parts.hostname
        port = parts.port
        loopback = host is not None and ipaddress.ip_address(host).is_loopback
    except ValueError:
        # Disallow DNS resolution even for localhost.
        loopback = False
    if (not loopback or parts.scheme not in {"http", "https"} or not port
            or parts.username is not None or parts.password is not None
            or parts.path not in {"", "/"} or parts.query or parts.fragment):
        raise BenchError("Use an explicit loopback address and port, e.g. http://127.0.0.1:5001.")
    return value.rstrip("/")


class Api:
    def __init__(self, base, timeout):
        self.base = local_url(base)
        self.timeout = timeout
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        self.headers = {"Content-Type": "application/json"}
        if key := os.environ.get("KOBOLDCPP_API_KEY"):
            self.headers["Authorization"] = "Bearer " + key

    def request(self, path, payload=None):
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=body, headers=self.headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                obj = json.load(response)
        except urllib.error.HTTPError as error:
            raise BenchError(f"{path}: HTTP {error.code}.") from None
        except (OSError, ValueError) as error:
            raise BenchError(f"{path}: could not read a valid JSON response ({type(error).__name__}).") from None
        if not isinstance(obj, dict):
            raise BenchError(f"{path}: expected a JSON object.")
        return obj


def integer(obj, key, minimum=0):
    value = obj.get(key)
    if type(value) is not int or value < minimum:
        raise BenchError(f"Missing or invalid integer: {key}.")
    return value


def duration(obj, key):
    value = obj.get(key)
    if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
        raise BenchError(f"Missing, zero, or invalid measurement: {key}.")
    return value


def token_count(api, prompt):
    return integer(api.request("/api/extra/tokencount", {"prompt": prompt}), "value", 1)


def make_prompt(sample, units):
    # Vary the prefix to avoid a shared long cached prefix. Sample indices and
    # prompts are the same in both tested configurations.
    return f"{sample:06x} Benchmark sequence:" + " 1" * units + "\nContinue:"


def find_units(api, target):
    lo, hi = 0, target * 2
    if token_count(api, make_prompt(0, lo)) > target:
        raise BenchError("Prompt token target is too small for the benchmark prefix.")
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if token_count(api, make_prompt(0, mid)) <= target:
            lo = mid
        else:
            hi = mid - 1
    if target - token_count(api, make_prompt(0, lo)) > 8:
        raise BenchError("Could not construct a synthetic prompt close to the requested token count.")
    return lo


def trial(api, sample, units, config):
    prompt = make_prompt(sample, units)
    expected = token_count(api, prompt)
    # Tokenizer settings and prefixes can differ by a few tokens between trials.
    if (abs(expected - config["prompt_target"]) > 8
            or expected + config["generate"] > config["context"]):
        raise BenchError("Tokenized prompt differs from target or exceeds the request context.")
    before = api.request("/api/extra/perf")
    if integer(before, "queue") or before.get("idle", 1) == 0:
        raise BenchError("KoboldCpp is busy. Pause SillyTavern or other clients and retry.")
    seed = 314159 + sample
    start = time.perf_counter()
    result = api.request("/api/v1/generate", {
        "prompt": prompt, "max_context_length": config["context"],
        "max_length": config["generate"], "temperature": 0.1, "top_k": 1,
        "top_p": 1.0, "rep_pen": 1.0, "sampler_seed": seed,
        "use_default_badwordsids": True, "ban_eos_token": True,
        "stop_sequence": [],
    })
    wall = time.perf_counter() - start
    # KoboldCpp can send the HTTP body just before releasing its generation lock.
    for attempt in range(11):
        after = api.request("/api/extra/perf")
        if after.get("idle", 1) != 0 or attempt == 10:
            break
        time.sleep(0.05)
    if (integer(after, "total_gens") != integer(before, "total_gens") + 1
            or integer(after, "last_seed") != seed or integer(after, "queue")
            or after.get("idle", 1) == 0):
        raise BenchError("Another request or a server restart changed the timing record; retry on an idle server.")
    try:
        generated = result["results"][0]
    except (KeyError, IndexError, TypeError):
        raise BenchError("KoboldCpp did not return a generation result.") from None
    if not isinstance(generated, dict) or not isinstance(generated.get("text"), str):
        raise BenchError("KoboldCpp did not return generated text.")
    n_prompt = integer(after, "last_input_count", 1)
    n_gen = integer(after, "last_token_count", 1)
    if n_gen != config["generate"] or generated.get("completion_tokens", n_gen) != n_gen:
        raise BenchError(f"Expected {config['generate']} decode tokens, measured {n_gen}.")
    # The API count includes cached context tokens. It can help detect
    # truncation, but does not prove cache was disabled.
    if abs(expected - n_prompt) > 8:
        raise BenchError(f"Prompt token mismatch: {expected} tokenized, {n_prompt} reported by server.")
    process = duration(after, "last_process_time")
    decode = duration(after, "last_eval_time")
    return {
        "prompt_tokens": expected, "server_prompt_tokens": n_prompt,
        "generated_tokens": n_gen, "seed": seed, "prompt_seconds": process,
        "generation_seconds": decode, "wall_seconds": wall,
        "prompt_tps": n_prompt / process, "generation_tps": n_gen / decode,
    }


def summarize(rows):
    if not isinstance(rows, list) or not rows:
        raise BenchError("A result must contain at least one measured sample.")
    return {
        key: {"median": statistics.median(values), "min": min(values), "max": max(values)}
        for key in METRICS
        for values in [[duration(row, key) for row in rows]]
    }


def metadata_text(obj, key):
    val = obj.get(key)
    if not isinstance(val, str) or not val.strip():
        raise BenchError(f"Missing or invalid API identity field: {key}.")
    return val


def run(args):
    if args.output.exists():
        raise BenchError(f"Output already exists: {args.output}.")
    if args.prompt_tokens + args.generate + 8 > args.context:
        raise BenchError("Leave at least 8 tokens beyond prompt + generation in --context.")
    api = Api(args.url, args.timeout)
    server_context = integer(api.request("/api/extra/true_max_context_length"), "value", 1)
    if args.context > server_context:
        raise BenchError(f"Server allocated {server_context} tokens, fewer than --context.")
    version = api.request("/api/extra/version")
    if version.get("parallelrequests", 1) > 1 or version.get("defaults_modified", False):
        raise BenchError("Use single-request mode and disable server-side generation defaults for this benchmark.")
    config = {
        "context": args.context, "allocated_context": server_context, "prompt_target": args.prompt_tokens,
        "generate": args.generate, "warmup": args.warmup, "repeat": args.repeat,
        "koboldcpp": metadata_text(version, "version"),
        "model": metadata_text(api.request("/api/v1/model"), "result"),
        "settings_id": args.settings_id,
    }
    units = find_units(api, args.prompt_tokens)
    config["synthetic_units"] = units
    rows = []
    for i in range(args.warmup + args.repeat):
        row = trial(api, i, units, config)
        if i >= args.warmup:
            rows.append(row)
        tag = "warm-up" if i < args.warmup else "sample"
        print(f"{tag} {i + 1}: {row['server_prompt_tokens']} server prompt tokens at "
              f"{row['prompt_tps']:.2f} tok/s; {row['generated_tokens']} decode tokens at "
              f"{row['generation_tps']:.2f} tok/s; {row['wall_seconds']:.3f}s wall", file=sys.stderr)
    summary = summarize(rows)
    report = {"schema": SCHEMA, "label": args.label, "utc": datetime.now(timezone.utc).isoformat(),
              "config": config, "samples": rows, "summary": summary}
    with args.output.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")
    for key, value in summary.items():
        print(f"{key}: {value['median']:.3f} (range {value['min']:.3f} to {value['max']:.3f})")


def read_report(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("schema") != SCHEMA
            or not isinstance(data.get("config"), dict) or not isinstance(data.get("samples"), list)
            or not data["samples"] or any(not isinstance(row, dict) for row in data["samples"])):
        raise BenchError(f"Invalid benchmark report: {path}.")
    if len(data["samples"]) != integer(data["config"], "repeat", 1):
        raise BenchError(f"Sample count differs from the report configuration: {path}.")
    return data


def compare(args):
    a, b = map(read_report, (args.baseline, args.candidate))
    keys = a["config"].keys() | b["config"].keys()
    unequal = sorted(k for k in keys if a["config"].get(k) != b["config"].get(k))
    if unequal:
        raise BenchError("Workloads do not match: " + ", ".join(unequal) + ".")
    for index, (left, right) in enumerate(zip(a["samples"], b["samples"]), 1):
        for key in ("seed", "prompt_tokens", "server_prompt_tokens", "generated_tokens"):
            if integer(left, key, 1) != integer(right, key, 1):
                raise BenchError(f"Workloads do not match: sample {index} {key}.")
    lhs, rhs = summarize(a["samples"]), summarize(b["samples"])
    print(f"{metadata_text(a, 'label')} -> {metadata_text(b, 'label')} (median; candidate vs baseline)")
    for key in METRICS:
        before, after = lhs[key]["median"], rhs[key]["median"]
        print(f"{key}: {before:.3f} -> {after:.3f} ({(after / before - 1) * 100:+.2f}%)")


def bounded(minimum, maximum):
    def parse(text):
        value = int(text)
        if not minimum <= value <= maximum:
            raise argparse.ArgumentTypeError(f"must be between {minimum} and {maximum}")
        return value
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    record = sub.add_parser("run", help="measure one already-configured local server")
    record.add_argument("--url", default="http://127.0.0.1:5001")
    record.add_argument("--context", type=bounded(32, 1048576), required=True)
    record.add_argument("--prompt-tokens", type=bounded(32, 1048576), required=True)
    record.add_argument("--generate", type=bounded(1, 8192), default=128)
    record.add_argument("--repeat", type=bounded(1, 100), default=5)
    record.add_argument("--warmup", type=bounded(0, 10), default=1)
    record.add_argument("--timeout", type=bounded(1, 86400), default=900,
                        help="per-request timeout in seconds")
    record.add_argument("--label", required=True)
    record.add_argument("--settings-id", required=True, help="same launch/model fingerprint for both runs")
    record.add_argument("--output", type=Path, required=True)
    record.set_defaults(handler=run)
    diff = sub.add_parser("compare", help="compare two matched JSON reports")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("candidate", type=Path)
    diff.set_defaults(handler=compare)
    args = parser.parse_args(argv)
    try:
        args.handler(args)
    except (BenchError, OSError, ValueError) as error:
        print(f"Benchmark failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
