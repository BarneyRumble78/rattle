#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""bench: repeat the proof loop, summarize receipts, compare models, export error-to-fix traces.

    bench.py run all --model NAME --repeats 5 --out runs/NAME    # N independent runs of each task
    bench.py summarize runs/A runs/B                              # pass rates with intervals
    bench.py summarize runs/A runs/B --compare A B                # paired difference, bootstrap
    bench.py traces runs/* --out traces.jsonl                     # (refused file, kernel output, next file)
    bench.py commit                                               # seal digests of a task set, to publish

Everything is computed from receipts, so a summary can be recomputed by anyone who has them.
A receipt whose own digest does not match is left out and reported. `summarize` does not run the
kernel again: use `proofloop.py verify` for that.

Tasks marked `known_weak` are specification demonstrations and are left out of scores.

Private task sets: keep the tasks outside any public repository, set PROOFLOOP_TASKS to their
folder, and publish the output of `bench.py commit` BEFORE running any model. The digests bind
you to the tasks without revealing them.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import pathlib
import random
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import proofloop as pl  # noqa: E402


# --------------------------------------------------------------------------- run


def cmd_run(args) -> int:
    judge = pl.Judge(args.antt, args.antt_root)
    skill = ""
    if not args.no_skill:
        sp = pathlib.Path(args.skill) if args.skill else pl.REPO / "skills" / "antt" / "SKILL.md"
        if sp.is_file():
            skill = re.sub(r"\A---\n.*?\n---\n", "", sp.read_text(), flags=re.S)
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = pl.find_tasks(args.task)
    settings = {"model": args.model, "label": args.label, "endpoint": args.base_url, "temperature": args.temperature,
                "rounds": args.rounds, "repeats": args.repeats, "skill_sha256": pl.sha256_bytes(skill.encode()),
                "tasks": {t.name: t.check_seal()[1] for t in tasks}, "judge": judge.identity(),
                "started_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    (out / "settings.json").write_text(json.dumps(settings, indent=2) + "\n")
    for task in tasks:
        for rep in range(1, args.repeats + 1):
            if re.match(r"mock(=[^:]*)?:", args.model):
                model = pl.ScriptedModel(args.model)
            else:
                model = pl.ChatModel(args.model, args.base_url, args.api_key, args.temperature, args.model_timeout)
            print(f"{task.name}  run {rep}/{args.repeats}")
            receipt = pl.run_task(task, judge, model, args.rounds, args.check_timeout, skill)
            receipt["repeat"] = rep
            if args.label:
                # the label is what summaries group by; the model's own name is kept beside it
                receipt["model"]["served_as"] = receipt["model"]["model"]
                receipt["model"]["model"] = args.label
            receipt["skill_sha256"] = settings["skill_sha256"]
            receipt["receipt_sha256"] = pl.receipt_digest(receipt)
            (out / f"{task.name}.{rep:02d}.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    return 0


# --------------------------------------------------------------------------- reading receipts


def load(dirs: list[str]) -> tuple[list[dict], list[str]]:
    receipts, rejected = [], []
    for d in dirs:
        d = pathlib.Path(d)
        files = sorted(d.rglob("*.json")) if d.is_dir() else [d]
        for f in files:
            if f.name == "settings.json":
                continue
            try:
                r = json.loads(f.read_text())
            except (OSError, json.JSONDecodeError):
                rejected.append(f"{f}: not readable")
                continue
            if not isinstance(r, dict) or r.get("format") != pl.RECEIPT_FORMAT or "history" not in r:
                continue
            if pl.receipt_digest(r) != r.get("receipt_sha256"):
                rejected.append(f"{f}: its digest does not match (edited after it was written)")
                continue
            if r.get("kind") == "vacuity-attack":
                continue
            r["_file"] = str(f)
            receipts.append(r)
    return receipts, rejected


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def weak_tasks() -> set[str]:
    out = set()
    for p in pl.TASKS.glob("*/task.json"):
        try:
            meta = json.loads(p.read_text())
            if meta.get("known_weak"):
                out.add(meta["name"])
        except (OSError, json.JSONDecodeError):
            pass
    return out


def summarize(receipts: list[dict], weak: set[str]) -> dict:
    """model → task → list of (accepted, rounds_used)."""
    table: dict = {}
    for r in receipts:
        if r["task"] in weak:
            continue
        table.setdefault(r["model"]["model"], {}).setdefault(r["task"], []).append(
            (bool(r["accepted"]), r["rounds_used"], r["history"][0]["verdict"] == "accepted" if r["history"] else False))
    return table


def paired_bootstrap(a: dict, b: dict, draws: int, seed: int) -> dict:
    """Difference in mean per-task pass rate (A minus B) over the tasks both ran, resampling tasks."""
    tasks = sorted(set(a) & set(b))
    if not tasks:
        return {"tasks": 0}
    rate = lambda runs: sum(x[0] for x in runs) / len(runs)
    diffs = [rate(a[t]) - rate(b[t]) for t in tasks]
    observed = sum(diffs) / len(diffs)
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        sample = [diffs[rng.randrange(len(diffs))] for _ in diffs]
        means.append(sum(sample) / len(sample))
    means.sort()
    lo, hi = means[int(0.025 * draws)], means[min(draws - 1, int(0.975 * draws))]
    return {"tasks": len(tasks), "difference": observed, "low": lo, "high": hi,
            "excludes_zero": lo > 0 or hi < 0, "a_wins": sum(d > 0 for d in diffs),
            "b_wins": sum(d < 0 for d in diffs), "ties": sum(d == 0 for d in diffs)}


def cmd_summarize(args) -> int:
    receipts, rejected = load(args.dirs)
    weak = weak_tasks()
    table = summarize(receipts, weak)
    if not table:
        print("no receipts found")
        return 1
    seals = {}
    for r in receipts:
        seals.setdefault(r["task"], set()).add(r["seal"]["digest"])
    mixed = sorted(t for t, s in seals.items() if len(s) > 1)
    judges = {r["judge"]["antt_sha256"] for r in receipts}
    settings = {}
    for r in receipts:
        settings.setdefault(r["model"]["model"], set()).add(
            (r["max_rounds"], r["model"].get("temperature"), r.get("skill_sha256", "")))

    tasks = sorted({t for per in table.values() for t in per})
    out = {"models": {}, "tasks": tasks, "warnings": []}
    print(f"{len(receipts)} receipt(s), {len(table)} model(s), {len(tasks)} scored task(s)"
          + (f"; left out as known weak: {', '.join(sorted(weak))}" if weak else ""))
    print()
    print(f"{'model':28s} {'solved':>8s} {'runs':>10s} {'pass rate':>10s} {'95% interval':>15s} {'first try':>10s} {'rounds':>7s}")
    for model in sorted(table):
        per = table[model]
        runs = [x for t in per for x in per[t]]
        k, n = sum(x[0] for x in runs), len(runs)
        lo, hi = wilson(k, n)
        solved = sum(any(x[0] for x in per[t]) for t in per)
        first = sum(x[2] for x in runs)
        won = [x[1] for x in runs if x[0]]
        mean_rounds = sum(won) / len(won) if won else float("nan")
        print(f"{model[:28]:28s} {solved:>3d}/{len(per):<4d} {k:>4d}/{n:<5d} {k / n:>9.0%} "
              f"{lo:>6.0%} – {hi:<6.0%} {first / n:>9.0%} {mean_rounds:>7.2f}")
        out["models"][model] = {"tasks_solved": solved, "tasks_run": len(per), "runs_accepted": k, "runs": n,
                                "pass_rate": k / n, "wilson95": [lo, hi], "first_try_rate": first / n,
                                "mean_rounds_when_accepted": None if not won else mean_rounds,
                                "per_task": {t: {"accepted": sum(x[0] for x in per[t]), "runs": len(per[t])} for t in per}}
    print()
    print("per task (accepted/runs)")
    models = sorted(table)
    print(f"{'task':20s} " + " ".join(f"{m[:14]:>14s}" for m in models))
    for t in tasks:
        cells = []
        for m in models:
            runs = table[m].get(t)
            cells.append(f"{sum(x[0] for x in runs)}/{len(runs)}" if runs else "-")
        print(f"{t:20s} " + " ".join(f"{c:>14s}" for c in cells))

    if args.compare:
        a, b = args.compare
        if a not in table or b not in table:
            print(f"\n--compare: no receipts for {a if a not in table else b}; models here: {', '.join(models)}")
            return 2
        cmp = paired_bootstrap(table[a], table[b], args.draws, args.seed)
        out["comparison"] = {"a": a, "b": b, **cmp}
        print(f"\n{a} minus {b}, mean per-task pass rate over the {cmp['tasks']} task(s) both ran:")
        if cmp["tasks"]:
            print(f"  difference {cmp['difference']:+.1%}, 95% bootstrap interval {cmp['low']:+.1%} to {cmp['high']:+.1%} "
                  f"({args.draws} resamples of tasks, seed {args.seed})")
            print(f"  tasks where {a} did better: {cmp['a_wins']}; worse: {cmp['b_wins']}; equal: {cmp['ties']}")
            print("  the interval excludes zero" if cmp["excludes_zero"] else
                  "  the interval includes zero: these receipts do not separate the two models")
            if cmp["tasks"] < 20:
                print(f"  with only {cmp['tasks']} tasks this interval is rough; treat it as a hint")

    warn = out["warnings"]
    for line in rejected:
        warn.append("left out: " + line)
    if mixed:
        warn.append("tasks run under more than one seal (not the same task): " + ", ".join(mixed))
    if len(judges) > 1:
        warn.append(f"{len(judges)} different antt binaries judged these receipts")
    for m, ss in settings.items():
        if len(ss) > 1:
            warn.append(f"{m}: runs differ in rounds, temperature or reference text; its numbers mix settings")
    all_settings = {s for ss in settings.values() for s in ss}
    if len(table) > 1 and len(all_settings) > 1:
        warn.append("the models were not run under the same rounds, temperature and reference text")
    counts = {m: {len(v) for v in table[m].values()} for m in table}
    for m, c in counts.items():
        if len(c) > 1:
            warn.append(f"{m}: tasks have different numbers of runs")
    if warn:
        print("\nwarnings")
        for w in warn:
            print("  - " + w)
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    return 0


# --------------------------------------------------------------------------- traces


def cmd_traces(args) -> int:
    receipts, rejected = load(args.dirs)
    n = 0
    with open(args.out, "w", encoding="utf-8") as f:
        for r in receipts:
            hist = r["history"]
            if any("solution" not in h for h in hist):
                continue  # (written before rounds kept their text)
            for before, after in zip(hist, hist[1:]):
                if before["verdict"] == "accepted":
                    continue
                f.write(json.dumps({
                    "task": r["task"], "seal": r["seal"]["digest"], "model": r["model"]["model"],
                    "round": before["round"],
                    "refused_solution": before["solution"],
                    "kernel_output": before["kernel_output"],
                    "next_solution": after["solution"],
                    "next_verdict": after["verdict"],
                    "fixed": after["verdict"] == "accepted",
                    "run_accepted": bool(r["accepted"]),
                    "receipt_sha256": r["receipt_sha256"],
                }, ensure_ascii=False) + "\n")
                n += 1
    fixed = 0
    with open(args.out, encoding="utf-8") as f:
        for line in f:
            fixed += json.loads(line)["fixed"]
    print(f"{n} trace(s) from {len(receipts)} receipt(s) written to {args.out}; {fixed} end in an accepted file")
    for line in rejected:
        print("  left out: " + line)
    if n and not args.quiet:
        print("Only the traces with \"fixed\": true show a repair that the kernel accepted. The others show a\n"
              "model's next attempt, which was refused too: do not train on those as if they were fixes.")
    return 0


def cmd_commit(args) -> int:
    rows = []
    for task in pl.find_tasks("all"):
        _, digest = task.check_seal()
        rows.append({"task": task.name, "seal": digest})
    manifest = {"tasks": rows, "count": len(rows),
                "set_digest": pl.sha256_bytes(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode())}
    print(json.dumps(manifest, indent=2))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run each task several times and keep every receipt")
    r.add_argument("task")
    r.add_argument("--model", required=True)
    r.add_argument("--repeats", type=int, default=5)
    r.add_argument("--base-url", default=os.environ.get("PROOFLOOP_BASE_URL", "http://localhost:11434/v1"))
    r.add_argument("--api-key", default=os.environ.get("PROOFLOOP_API_KEY", "local"))
    r.add_argument("--temperature", type=float, default=0.2)
    r.add_argument("--rounds", type=int, default=12)
    r.add_argument("--model-timeout", type=int, default=900)
    r.add_argument("--skill")
    r.add_argument("--no-skill", action="store_true")
    r.add_argument("--out", required=True)
    r.add_argument("--label", help="the name summaries give these runs, to compare one model under two settings")
    r.add_argument("--antt")
    r.add_argument("--antt-root")
    r.add_argument("--check-timeout", type=int, default=600)
    r.set_defaults(fn=cmd_run)

    s = sub.add_parser("summarize", help="pass rates, intervals and a paired comparison, from receipts")
    s.add_argument("dirs", nargs="+")
    s.add_argument("--compare", nargs=2, metavar=("A", "B"))
    s.add_argument("--draws", type=int, default=10000)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--json")
    s.set_defaults(fn=cmd_summarize)

    t = sub.add_parser("traces", help="export (refused file, kernel output, next file) as JSON lines")
    t.add_argument("dirs", nargs="+")
    t.add_argument("--out", required=True)
    t.add_argument("--quiet", action="store_true")
    t.set_defaults(fn=cmd_traces)

    c = sub.add_parser("commit", help="print the seal digests of the task set, to publish before a run")
    c.set_defaults(fn=cmd_commit)

    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except pl.Refused as e:
        print(f"bench: refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
