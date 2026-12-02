"""Run reproducible Spartacus comparisons on the supplied visible task streams."""
import argparse
from collections import deque
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter, sleep, time_ns
from unittest.mock import patch

from spartacus import Harness, config, provider
from minhash import Index, signature
from content import ContentCache

DATASETS = ("configs", "tickets", "hosts", "bugs", "revisions", "docs", "logs", "citations")
MODEL = "gemini-3.5-flash-lite"
PROMPT = "Read INSTRUCTIONS.md and task.json. Complete the task and write answer.json."


class PilotPacer:
    """Leave room below the project's 15 RPM and 250,000 TPM limits."""

    def __init__(self, complete, max_requests):
        self.max_requests = max_requests
        self.retries = 0
        self.complete = complete
        self.recent = deque()
        self.next_request = 0.0
        self.last_input = 0
        self.wait_seconds = 0.0
        self.requests = 0

    def __call__(self, model, system, messages, tools=None):
        characters = len(system) + sum(len(str(message)) for message in messages)
        characters += len(str(tools))
        estimated_input = max(characters // 3, self.last_input)

        for attempt in range(3):
            if self.requests >= self.max_requests:
                raise RuntimeError("Request budget reached during task.")
            now = self.wait_for_slot(estimated_input)
            self.requests += 1
            if attempt:
                self.retries += 1
            try:
                reply = self.complete(model, system, messages, tools)
            except RuntimeError as error:
                self.recent.append((now, estimated_input))
                if not str(error).startswith("HTTP 503 ") or attempt == 2:
                    raise
                delay = (15, 30)[attempt]
                print(f"Gemini 503: retrying this model turn in at least {delay}s.", flush=True)
                self.next_request = perf_counter() + delay
                continue
            self.last_input = reply["usage"]["input"]
            self.recent.append((now, self.last_input or estimated_input))
            return reply

    def wait_for_slot(self, estimated_input):
        while True:
            now = perf_counter()
            while self.recent and now - self.recent[0][0] >= 60:
                self.recent.popleft()
            wait_until = self.next_request
            recent_input = sum(tokens for _, tokens in self.recent)
            if self.recent and recent_input + estimated_input > 200_000:
                wait_until = max(wait_until, self.recent[0][0] + 60)
            if wait_until <= now:
                break
            delay = wait_until - now
            print(f"Quota pacing: waiting {delay:.1f}s", flush=True)
            sleep(delay)
            self.wait_seconds += perf_counter() - now

        self.next_request = now + 8
        return now


class SmokePolicy:
    """Read staged inputs and allow the task's required answer write."""

    def check(self, call):
        if call["name"] in {"read_file", "grep", "list_files"}:
            return None
        if call["name"] == "write_file" and call["args"].get("path") in {
            "answer.json", "./answer.json"
        }:
            return None
        return "The smoke test allows reading task inputs and writing answer.json."


def normalized(value):
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def text_of(record):
    return " ".join(record.get(key, "") for key in ("subject", "title", "body", "raw"))


def identity(record):
    if "scenario" in record:
        return tuple(normalized(record[k]) for k in ("scenario", "kind", "target"))
    if "citation" in record:
        return json.dumps(record["citation"], sort_keys=True)
    # Conservative first policy: preserve the exact narrative and structured fields.
    fields = ("product", "error_code", "platform", "title", "subject", "body",
              "exception", "version", "top_frame", "stacktrace")
    return tuple(record.get(k) for k in fields)


def history_answer(dataset, record):
    if dataset == "tickets":
        return {"resolution_id": record["resolution_id"]}
    if dataset == "bugs":
        return {k: record[k] for k in ("component", "root_cause")}
    if dataset == "docs":
        return {"category": record["category"], "duplicate_of": record["hid"]}
    if dataset == "citations":
        return record["verdict"]
    return record["answer"]


class TaskCache:
    def __init__(self, dataset, env):
        self.index = Index()
        self.records = {}
        for line in (env / "history.jsonl").read_text(encoding="utf8").splitlines():
            record = json.loads(line)
            self.add(record["hid"], record, history_answer(dataset, record))

    def add(self, key, record, answer):
        self.records[key] = (identity(record), answer)
        self.index.add(key, signature(text_of(record)))

    def lookup(self, record, threshold):
        eligible = []
        for score, key in self.index.matches(signature(text_of(record)), threshold):
            ident, answer = self.records[key]
            if ident == identity(record):
                eligible.append((answer, key, score))
        if eligible and all(x[0] == eligible[0][0] for x in eligible):
            return eligible[0]
        return None


def stage(env, record, work):
    for p in env.iterdir():
        if p.is_file():
            shutil.copy2(p, work / p.name)
    if "scenario" in record:
        folder = next(p for p in (env / "scenarios").iterdir()
                      if normalized(p.name) == normalized(record["scenario"]))
        shutil.copytree(folder, work, dirs_exist_ok=True)
    (work / "task.json").write_text(json.dumps(record), encoding="utf8")


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf8")
    tmp.replace(path)


def audit_history(root, output, threshold):
    """Test history-only reuse offline. Verify every accepted answer independently."""
    output.mkdir(parents=True, exist_ok=True)
    for name in DATASETS:
        env = root / name / "env"
        cache = TaskCache(name, env)
        checked = []
        total = 0
        with tempfile.TemporaryDirectory() as directory:
            answer_path = Path(directory) / "answer.json"
            for path in sorted((env / "incoming").glob("*.json")):
                total += 1
                record = json.loads(path.read_text(encoding="utf8"))
                hit = cache.lookup(record, threshold)
                if hit:
                    answer, key, score = hit
                    save(answer_path, answer)
                    result = subprocess.run([sys.executable, str(root/name/"verify.py"), "--tid",
                                             record["tid"], "--answer", str(answer_path)],
                                            capture_output=True, text=True)
                    checked.append(dict(tid=record["tid"], source=key, similarity=score,
                                        verified_pass=result.returncode == 0))
        save(output / (name + ".json"), dict(total=total, threshold=threshold, hits=checked))
        print(f"{name}: {len(checked)} hits, {sum(x['verified_pass'] for x in checked)} passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=("baseline", "task", "content", "both", "all", "history"), required=True)
    parser.add_argument("--per-dataset", type=int, default=2)
    parser.add_argument("--max-requests", type=int, default=180)
    parser.add_argument("--minutes", type=float, default=90)
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args()
    if args.per_dataset < 1 or args.max_requests < 1 or args.minutes <= 0 or not 0 <= args.threshold <= 1:
        parser.error("Invalid budget, task count or threshold")
    config.load()
    pacer = PilotPacer(provider.complete, args.max_requests)
    start = perf_counter()
    root = args.repo.resolve() / "assignment2" / "datasets"
    if args.mode == "history":
        audit_history(root, args.out / "history", args.threshold)
        return
    streams = {}
    caches = {}
    for name in DATASETS:
        env = root / name / "env"
        rows = [json.loads(p.read_text(encoding="utf8")) for p in (env / "incoming").glob("*.json")]
        if not rows:
            parser.error(f"No incoming tasks in {env}")
        streams[name] = sorted(rows, key=lambda r: (r["seq"], r["tid"]))[:args.per_dataset]

    # Disable provider-internal retries so one counted call means at most one HTTP attempt.
    def post_once(url, body, headers):
        return provider._request(url, headers, json.dumps(body).encode(), 1)

    modes = ("baseline", "task", "content", "both") if args.mode == "all" else (args.mode,)
    for i in range(max(map(len, streams.values()))):
        for mode in modes:
            for name, rows in streams.items():
                if i >= len(rows):
                    continue
                row = rows[i]
                env = root / name / "env"
                output = args.out / mode / name
                output.mkdir(parents=True, exist_ok=True)
                path = output / (row["tid"] + ".json")
                init_seconds = 0.0
                if mode in ("both", "task") and (mode, name) not in caches:
                    before = perf_counter()
                    caches[mode, name] = TaskCache(name, env)
                    init_seconds = perf_counter() - before
                    print(f"{name} history index: {init_seconds:.3f}s", flush=True)
                cache = caches.get((mode, name))
                if path.exists():
                    old = json.loads(path.read_text(encoding="utf8"))
                    if old["threshold"] != args.threshold:
                        parser.error("Use a separate output folder for a different threshold")
                    if cache and old["verified_pass"]:
                        cache.add(row["tid"], row, old["answer"])
                    continue
                if perf_counter()-start >= args.minutes*60 or pacer.requests + 17 > args.max_requests:
                    print("Budget stop between tasks. Completed rows are saved.", flush=True)
                    return
                with tempfile.TemporaryDirectory() as temp:
                    work = Path(temp)
                    began = perf_counter()
                    stage(env, row, work)
                    before = perf_counter()
                    hit = cache.lookup(row, args.threshold) if cache else None
                    lookup = perf_counter()-before if cache else 0
                    content = ContentCache()
                    metrics = dict(dataset=name, tid=row["tid"], mode=mode, model=MODEL,
                                   threshold=args.threshold, tool_requests=0, input_tokens=0,
                                   model_responses=0, history_index_seconds=init_seconds,
                                   lookup_seconds=lookup)
                    def event(kind, data):
                        if kind == "tool_start":
                            metrics["tool_requests"] += 1
                        elif kind == "assistant":
                            metrics["model_responses"] += 1
                            metrics["input_tokens"] += data["usage"]["input"]

                    old_count, old_wait = pacer.requests, pacer.wait_seconds
                    old_retries = pacer.retries
                    print(f"{mode} {name} {row['tid']}", flush=True)
                    try:
                        if hit:
                            answer, key, score = hit
                            save(work / "answer.json", answer)
                            metrics.update(reused_from=key, similarity=score)
                        else:
                            agent = Harness(workdir=temp, model=MODEL, policy=SmokePolicy(),
                                            on_event=event, max_turns=16, enable_subagents=False,
                                            persist=False)
                            if mode in ("content", "both"):
                                reader = agent.tools["read_file"]
                                original = reader.run
                                reader.run = lambda path: content.render(path, original(path), agent.messages)
                            with patch.object(provider, "complete", pacer), patch.object(provider, "_post", post_once):
                                agent.run(PROMPT)
                    except (RuntimeError, ValueError) as exc:
                        metrics.update(error=str(exc), model_requests=pacer.requests-old_count,
                                       retry_requests=pacer.retries-old_retries, quota_wait_seconds=pacer.wait_seconds-old_wait,
                                       seconds=perf_counter()-began+init_seconds)
                        save(output / (row["tid"] + f".{time_ns()}.error.json"), metrics)
                        print(f"Stopped. {exc}", flush=True)
                        return
                    answer_path = work / "answer.json"
                    verdict = subprocess.run([sys.executable, str(root/name/"verify.py"), "--tid",
                                              row["tid"], "--answer", str(answer_path)],
                                             capture_output=True, text=True)
                    passed = verdict.returncode == 0
                    answer = json.loads(answer_path.read_text(encoding="utf8")) if passed else None
                    if passed and cache:
                        cache.add(row["tid"], row, answer)
                    metrics.update(verified_pass=passed, answer=answer, verifier=verdict.stdout,
                                   model_requests=pacer.requests-old_count,
                                   retry_requests=pacer.retries-old_retries, quota_wait_seconds=pacer.wait_seconds-old_wait,
                                   content_hits=content.hits, content_seconds=content.seconds,
                                   content_example=content.example,
                                   seconds=perf_counter()-began+init_seconds)
                    save(path, metrics)
                    print(f"pass={passed}, requests={metrics['model_requests']}, tokens={metrics['input_tokens']}", flush=True)


if __name__ == "__main__":
    main()
