#!/usr/bin/env python3
"""Plan and supervise bounded TRP experiments. Only start may contact OpenRouter."""
import argparse
import contextlib
import csv
from datetime import datetime, timezone
import fcntl
import hashlib
import http.client
import itertools
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time

from session_benches import BENCHES, ROOT

BASE = ROOT / "Artifacts/AgentSessions"
PRESET = "@preset/deepseek"
SYSTEM = """Ты оператор стенда TRP. Выбирай серии из available по заданию, учитывай все observations.
Верни один JSON без Markdown вида {"ids":[1,2],"note":"краткая причина выбора по-русски"}.
Только целые ID из available, без дублей, не более limit. Для завершения верни пустой ids и причину.
Измерения возвращает стенд. Не придумывай их, не присваивай PASS/FAIL и не меняй методику.
Не запрашивай инструменты, команды, файлы или выполнение кода."""
ANALYST = """Ты анализируешь измерения TRP. Ответь по-русски простым текстом.
Отделяй наблюдения от гипотез. Не выдумывай измерения, не запрашивай инструменты и не выполняй команды."""
BOUNDS = {"max_calls": 64, "max_runs": 512, "batch": 64, "max_tokens": 8192,
          "wall_seconds": 86400, "run_seconds": 7200, "repeats": 100}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(encode(obj) + "\n")
    tmp.replace(path)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(2**20):
            h.update(block)
    return h.hexdigest()


def fingerprint(plan):
    return hashlib.sha256(encode(plan).encode()).hexdigest()[:20]


def input_hashes(bench):
    return {k: {"file": str(p), "sha256": digest(p)} for k, p in bench.inputs().items()}


def build_plan(spec):
    analysis = spec.get("mode") == "analysis"
    limits = ("max_tokens", "wall_seconds") if analysis else BOUNDS
    fields = {"mode"} if analysis else {"bench", "grid", "stop_after_usd"}
    review = not analysis and "review" in spec
    if review:
        fields.add("review")
        check(isinstance(spec["review"], str) and 0 < len(spec["review"].strip()) <= 3000, "review")
    check(set(spec) == set(limits) | {"label", "prompt"} | fields, "fields")
    check(re.fullmatch("[A-Za-z][A-Za-z0-9_-]{2,79}", spec["label"]), "label")
    check(isinstance(spec["prompt"], str) and 0 < len(spec["prompt"].strip()) <= 5000, "prompt")
    for k in limits:
        check(type(spec[k]) is int and 1 <= spec[k] <= BOUNDS[k], k)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    common = {"spec": spec, "preset": PRESET, "revision": revision,
              "scripts": {p.name: digest(p) for p in (Path(__file__), Path(__file__).with_name("session_benches.py"))}}
    if analysis:
        return {**common, "cases": [], "system": ANALYST, "inputs": {}, "estimated_bytes": 2**20,
                "description": "Разовый разбор переданных данных. Один запрос, без запуска UE."}
    cost = spec["stop_after_usd"]
    check(type(cost) in (float, int) and 0 < cost <= 100, "stop_after_usd")
    bench = BENCHES[spec["bench"]]
    grid = spec["grid"]
    check(set(grid) == set(bench.axes), "axes")
    for key, options in bench.axes.items():
        values = grid[key]
        check(type(values) is list and values and len(set(values)) == len(values), key)
        check(all(any(type(x) is type(v) and x == v for v in options) for x in values), key)
    count = spec["repeats"] * math.prod(map(len, grid.values()))
    check(spec["max_runs"] <= count <= 512 and spec["max_runs"] <= spec["batch"] * (spec["max_calls"] - int(review)), "grid/budget")
    cases = []
    for params in itertools.product(*(grid[k] for k in bench.axes)):
        for repeat in range(1, spec["repeats"] + 1):
            cases.append({"id": len(cases) + 1, "params": dict(zip(bench.axes, params)), "repeat": repeat})
    if review:
        common["review_system"] = ANALYST
    return {**common, "cases": cases, "system": SYSTEM, "inputs": input_hashes(bench),
            "description": bench.description,
            "estimated_bytes": bench.bytes_per_run * spec["max_runs"]}


def prepare(spec):
    plan = build_plan(spec)
    BASE.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S-%fZ")
    directory = BASE / (stamp + "_" + spec["label"])
    directory.mkdir(mode=0o700)
    plan["session"] = directory.name
    save(directory / "plan.json", plan)
    save(directory / "status.json", {"state": "planned", "approval_id": fingerprint(plan)})
    return directory, plan


def key():
    value = os.environ.get("OPENROUTER_API_KEY")
    if not value:
        path = Path.home() / "Documents/openrouterapikey"
        check(path.is_file() and not path.is_symlink() and path.stat().st_uid == os.getuid()
              and not path.stat().st_mode & 0o077, "OPENROUTER_API_KEY or private ~/Documents/openrouterapikey required")
        value = path.read_text().strip()
    check(value.isascii() and value.isprintable() and not re.search(r"\s", value) and len(value) >= 10, "invalid key")
    return value


def ask(payload, token, seconds, *, response_limit=2**20):
    # No redirects or automatic retries. A lost response may already be billable.
    conn = http.client.HTTPSConnection("openrouter.ai", timeout=seconds)
    try:
        conn.request("POST", "/api/v1/chat/completions", body=encode(payload).encode(),
                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        response = conn.getresponse()
        check(response.status == 200, f"OpenRouter HTTP {response.status}")
        body = response.read(response_limit)
        check(response_limit is None or len(body) < response_limit, "response too large")
        return json.loads(body)
    finally:
        conn.close()


def selection(text, available, limit):
    check(isinstance(text, str), "missing decision")
    obj = json.loads(text)
    check(type(obj) is dict and set(obj) == {"ids", "note"}, "decision fields")
    ids = obj["ids"]
    check(type(ids) is list and len(ids) <= limit and all(type(i) is int and i in available for i in ids)
          and len(set(ids)) == len(ids), "invalid case IDs")
    check(isinstance(obj["note"], str) and len(obj["note"]) <= 1500, "note")
    return obj


class Stop(Exception):
    pass


def guard(directory, deadline):
    if (directory / "STOP").exists():
        raise Stop("operator")
    if time.monotonic() >= deadline:
        raise Stop("wall_seconds")


@contextlib.contextmanager
def slot(directory, deadline):
    with (BASE / "ue.lock").open("a") as lock:
        while True:
            guard(directory, deadline)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.25)
        yield


def trial(bench, case, folder, deadline, timeout):
    env = {k: os.environ[k] for k in ("HOME", "USER", "PATH", "LANG", "XDG_RUNTIME_DIR", "LD_LIBRARY_PATH")
           if k in os.environ}
    with (folder / "run.log").open("xb") as log:
        proc = bench.launch(folder, case["params"], env, log)
        try:
            end = time.monotonic() + timeout
            while proc.poll() is None:
                guard(folder.parent, deadline)
                if time.monotonic() >= end:
                    raise TimeoutError("run_seconds")
                time.sleep(0.25)
            check(proc.returncode == 0, f"exit {proc.returncode}")
        finally:
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
    metrics = bench.collect(folder, case["params"])
    check(metrics and all(type(v) in (int, float) and math.isfinite(v) for v in metrics.values()), "metrics")
    return metrics


def write_report(directory, plan, status, records):
    analysis = plan["spec"].get("mode") == "analysis"
    params = () if analysis else plan["cases"][0]["params"]
    fields = ["id", "repeat", *params, "status", "seconds", "folder"]
    fields += sorted({k for r in records for k in r.get("metrics", {})})
    with (directory / "results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        for row in records:
            writer.writerow({**{k: row[k] for k in ("id", "repeat", "status", "seconds", "folder")},
                             **row["params"], **row.get("metrics", {})})
    summary = {"session": plan["session"], "plan_id": fingerprint(plan), "spec": plan["spec"],
               "revision": plan["revision"], "preset": plan["preset"], "status": status, "runs": records,
               "untried": [c["id"] for c in plan["cases"] if c["id"] not in {r["id"] for r in records}]}
    text = f"""# Передача результатов · {plan['session']}

Состояние {status['state']}. Причина завершения `{status['reason']}`.
Запросов {status['calls']}, учтено USD {status['cost_usd']:.6f}. Неизвестная стоимость запроса — {status['unpriced']}.

{plan['description']}
"""
    if analysis or "review" in plan["spec"]:
        summary["analysis"] = None
        text += "\n## Задание\n\n" + plan["spec"]["prompt"] + "\n"
        if not analysis:
            text += "\n" + plan["spec"]["review"] + "\n"
        if status.get("answer_saved"):
            summary["analysis"] = (directory / "answer.txt").read_text()
            title = "Ответ" if status["state"] == "finished" else "Непроверенный или неполный ответ"
            text += f"\n## {title} внешней сессии\n\n" + summary["analysis"] + "\n"
        else:
            text += "\nТекст ответа не получен. Проверьте status.json и events.jsonl.\n"
    if not analysis:
        text += f"""
Попыток {len(records)}, получено измерений {status['measured']}. Остальные комбинации перечислены в results.json.
Смотрите results.csv, results.json, plan.json, events.jsonl и каталоги отдельных запусков.
Статус measured означает, что данные прочитаны. Решение по гипотезе принимает основная сессия вместе с владельцем.
"""
    save(directory / "results.json", summary)
    (directory / "HANDOFF.md").write_text(text)


def run(directory, plan, token):
    spec = plan["spec"]
    analysis = spec.get("mode") == "analysis"
    bench = None if analysis else BENCHES[spec["bench"]]
    deadline = time.monotonic() + spec["wall_seconds"]
    remaining = {case["id"]: case for case in plan["cases"]}
    records, notes = [], []
    status = dict(state="running", pid=os.getpid(), started=now(), calls=0, cost_usd=0.0,
                  unpriced=False, tokens=0, measured=0, attempts=0, models=[], approval_id=fingerprint(plan))

    def emit(kind, **data):
        with (directory / "events.jsonl").open("a") as f:
            print(encode({"utc": now(), "event": kind, **data}), file=f)
        save(directory / "status.json", status)

    try:
        emit("start")
        agent_done = False
        while True:
            guard(directory, deadline)
            system = plan["system"]
            reviewing = False
            if analysis:
                content = spec["prompt"]
            else:
                exhausted = len(records) >= spec["max_runs"]
                reviewing = "review" in spec and (agent_done or exhausted or status["calls"] == spec["max_calls"]-1)
                if not reviewing and (agent_done or exhausted):
                    raise Stop("agent_done" if agent_done else "max_runs")
                if status["calls"] >= spec["max_calls"]:
                    raise Stop("max_calls")
                if status["cost_usd"] >= spec["stop_after_usd"]:
                    raise Stop("stop_after_usd")
                context = {"bench": plan["description"],
                           "observations": [{k: v for k, v in r.items() if k not in ("folder", "seconds")}
                                            for r in records]}
                if reviewing:
                    if not status["measured"]:
                        raise Stop("no_measurements")
                    system = plan["review_system"]
                    context.update(prompt=spec["review"], untried=list(remaining.values()))
                else:
                    limit = min(spec["batch"], spec["max_runs"] - len(records), len(remaining))
                    context.update(prompt=spec["prompt"], available=list(remaining.values()),
                                   limit=limit, last_notes=notes[-2:])
                content = encode(context)
            request = {"model": PRESET, "stream": False, "max_tokens": spec["max_tokens"],
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]}
            status["calls"] += 1
            status["unpriced"] = True
            emit("request", payload=request)
            seconds = min(120, deadline - time.monotonic())
            if seconds <= 0:
                raise Stop("wall_seconds")
            signal.setitimer(signal.ITIMER_REAL, seconds)
            try:
                response = ask(request, token, seconds)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            if (analysis or reviewing) and response.get("choices"):
                content = response["choices"][0].get("message", {}).get("content")
                if isinstance(content, str) and content.strip():
                    # Preserve even a truncated answer or a response missing billing data.
                    tmp = directory / ".answer.tmp"
                    tmp.write_text(content)
                    tmp.replace(directory / "answer.txt")
                    status["answer_saved"] = True
            usage = response.get("usage", {})
            cost = usage.get("cost")
            check(type(cost) in (int, float) and math.isfinite(cost) and cost >= 0, "missing cost")
            status["cost_usd"] += cost
            status["unpriced"] = False
            status["tokens"] += usage.get("total_tokens", 0)
            if response.get("model") and response["model"] not in status["models"]:
                status["models"].append(response["model"])
            emit("usage", model=response.get("model"), request_id=response.get("id"), usage=usage)
            answer = response["choices"][0]
            check(answer["finish_reason"] == "stop", "incomplete analysis" if analysis or reviewing else "incomplete decision")
            if analysis or reviewing:
                check(status.get("answer_saved"), "empty analysis")
                raise Stop("analysis_received")
            choice = selection(answer["message"]["content"], remaining, limit)
            emit("decision", **choice)
            notes.append(choice["note"])
            if not choice["ids"]:
                agent_done = True
                continue
            for i in choice["ids"]:
                with slot(directory, deadline):
                    check(shutil.disk_usage(directory).free > 2**30 + bench.bytes_per_run, "disk")
                    check(input_hashes(bench) == plan["inputs"], "bench inputs changed during session")
                    guard(directory, deadline)
                    case = remaining.pop(i)
                    folder = directory / f"case_{i:04}"
                    folder.mkdir()
                    started = time.monotonic()
                    row = {**case, "folder": folder.name, "status": "interrupted"}
                    records.append(row)
                    status.update(attempts=len(records), current=i)
                    emit("trial", case=case)
                    try:
                        row["metrics"] = trial(bench, case, folder, deadline, spec["run_seconds"])
                        row["status"] = "measured"
                        status["measured"] += 1
                    except (OSError, ValueError, KeyError, TypeError) as exc:
                        row["status"] = "timeout" if isinstance(exc, TimeoutError) else "error"
                        (folder / "error.txt").write_text(str(exc))
                    finally:
                        row["seconds"] = round(time.monotonic() - started, 3)
                        status.pop("current", None)
                        save(folder / "result.json", row)
                        emit("result", run=row)
    except Stop as exc:
        status.update(state="stopped" if str(exc) in ("operator", "wall_seconds", "signal") else "finished",
                      reason=str(exc))
    except Exception as exc:
        status.update(state="error", reason=type(exc).__name__)
        # Do not persist response bodies, credentials or tracebacks from the network client.
        if type(exc) is ValueError:
            status["detail"] = str(exc).replace(token, "[redacted]")[:160]
    finally:
        status["ended"] = now()
        emit("end", status=status)
        write_report(directory, plan, status, records)
        with (directory / ".checksums.tmp").open("x") as f:
            for p in sorted(directory.rglob("*")):
                if p.is_file() and p.name not in (".checksums.tmp", "STOP", "worker.log"):
                    print(digest(p), " ", p.relative_to(directory), sep="", file=f)
        (directory / ".checksums.tmp").rename(directory / "SHA256SUMS")
    return status


def validate(directory, plan, approved):
    check(plan["session"] == directory.name and fingerprint(plan) == approved, "approval mismatch")
    check(not (directory / "claimed").exists() and not (directory / "STOP").exists(), "session already used or stopped")
    check(plan == {**build_plan(plan["spec"]), "session": directory.name}, "plan, inputs, code or HEAD changed")
    check(shutil.disk_usage(directory).free > 2**30 + plan["estimated_bytes"], "disk")


def interrupt(signum, frame):
    if signum == signal.SIGALRM:
        raise TimeoutError("API deadline")
    raise Stop("signal")


def start(directory, plan, approved, background):
    validate(directory, plan, approved)
    token = key()
    # Atomic one-use claim before the first network call, including for concurrent starts.
    claim = (directory / "claimed").open("x")
    fcntl.flock(claim, fcntl.LOCK_EX)
    if background:
        log = (directory / "worker.log").open("xb")
        pid = os.fork()
        if pid:
            claim.close()
            log.close()
            print(encode({"pid": pid, "session": str(directory)}))
            return 0
        os.setsid()
        with open(os.devnull, "rb") as empty:
            os.dup2(empty.fileno(), 0)
        for fd in (1, 2):
            os.dup2(log.fileno(), fd)
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGALRM):
        signal.signal(sig, interrupt)
    with claim:
        status = run(directory, plan, token)
        print(encode(status))
        return int(status["state"] == "error")


def session_path(path):
    directory = path.resolve(strict=True)
    check(directory.parent == BASE.resolve(), "not a session directory")
    return directory


def progress(directory):
    status = json.loads((directory / "status.json").read_text())
    if (directory / "claimed").exists():
        with (directory / "claimed").open() as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if not (directory / "SHA256SUMS").exists():
                    status["state"] = "interrupted"
            except BlockingIOError:
                status["worker_active"] = True
    if (directory / "STOP").exists():
        status["stop_requested"] = True
    return status


def verify(directory):
    check((directory / "SHA256SUMS").is_file() and not progress(directory).get("worker_active"), "no final manifest")
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], check=True, cwd=directory,
                   capture_output=True)


def collect(directories):
    check(len(set(directories)) == len(directories), "duplicate session")
    groups = []
    for directory in directories:
        verify(directory)
        plan = json.loads((directory / "plan.json").read_text())
        summary = json.loads((directory / "results.json").read_text())
        check(summary["plan_id"] == fingerprint(plan) and summary["session"] == directory.name, "plan mismatch")
        groups.append(summary)
    return groups


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List local sessions")
    commands.add_parser("collect", help="Verify and export separate JSON summaries").add_argument(
        "directories", type=Path, nargs="+")
    p = commands.add_parser("plan", help="Freeze local inputs and limits. No API or UE calls.")
    p.add_argument("spec", type=Path)
    p.add_argument("--prompt-file", type=Path)
    for action in ("start", "status", "stop", "verify"):
        p = commands.add_parser(action)
        p.add_argument("directory", type=Path)
        if action == "start":
            p.add_argument("--approved", required=True, help="Plan ID after explicit owner approval")
            p.add_argument("--background", action="store_true")
    args = parser.parse_args()
    if args.command == "list":
        for p in sorted(BASE.glob("*/status.json")):
            print(encode({"session": p.parent.name, **progress(p.parent)}))
        return 0
    if args.command == "collect":
        print(encode(collect([session_path(d) for d in args.directories])))
        return 0
    if args.command == "plan":
        spec = json.loads(args.spec.read_text())
        if args.prompt_file:
            spec["prompt"] = args.prompt_file.read_text()
        directory, plan = prepare(spec)
        print(directory)
        print(json.dumps({"approval_id": fingerprint(plan), "preset": PRESET, "spec": spec,
                          "candidate_count": len(plan["cases"]), "estimated_bytes": plan["estimated_bytes"]},
                         indent=2, ensure_ascii=False))
        return 0
    directory = session_path(args.directory)
    plan = json.loads((directory / "plan.json").read_text())
    if args.command == "start":
        return start(directory, plan, args.approved, args.background)
    if args.command == "verify":
        verify(directory)
        return 0
    if args.command == "stop":
        check(progress(directory)["state"] in ("planned", "running"), "already finished")
        (directory / "STOP").touch()
    print(json.dumps(progress(directory), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"TRP: {error}")
