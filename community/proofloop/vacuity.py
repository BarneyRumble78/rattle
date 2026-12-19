#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""vacuity: does a specification accept a USELESS implementation?

A proof shows that an implementation meets its statement. It cannot show that the statement asks
for anything worth having. This tool attacks the statement instead of the proof: it hands the
kernel implementations that are useless on purpose. If the kernel accepts one, the specification
is weak, and the accepted file is the witness.

    vacuity.py scan [TASK|all]                      # run each task's adversaries/*.antt
    vacuity.py attack TASK --model NAME             # let a local model look for a useless solution

An adversary file is a complete src/Solution.antt whose first line says why it is useless:

    -- useless-because: it returns 0 for every input

`scan` exits 1 if a result disagrees with the task's own `known_weak` mark in task.json: a task
thought sound that accepts a useless implementation, or a task marked weak that no adversary
breaks. Finding nothing proves nothing: it means only that these adversaries failed.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import proofloop as pl  # noqa: E402

ATTACK_SYSTEM = """You test specifications written in AnTT, a proof checker with Agda-like syntax (not Lean, not Agda).
You will be given a sealed specification. Your job is NOT to solve it well. Your job is to find an
implementation that the kernel ACCEPTS but that is USELESS for what the specification was plainly
meant to describe: a constant function, an identity, an encoder that compresses nothing, a sorter
that returns the empty list. If the statement allows it, the statement is weak.

Rules:
- Reply with the complete contents of src/Solution.antt in one fenced code block, and nothing after it.
- The first line must be a comment `-- useless-because: ` followed by one sentence saying why the
  implementation is useless.
- No holes (`?name`), no `axiom`. You cannot change the specification.
- If the kernel refuses your file you will be shown its output. Either repair the proof or try
  another useless implementation.
"""


def reason_of(text: str) -> str:
    m = re.search(r"^--\s*useless-because:\s*(.+)$", text, flags=re.M)
    return m.group(1).strip() if m else ""


def scan_task(task: pl.Task, judge: pl.Judge, timeout: int) -> list[dict]:
    sealed, _ = task.check_seal()
    out = []
    for adv in sorted((task.dir / "adversaries").glob("*.antt")):
        text = adv.read_text()
        result = judge.check(task, sealed, text, timeout)
        out.append({"adversary": adv.name, "useless_because": reason_of(text),
                    "accepted": result["accepted"], "verdict": result["verdict"],
                    "solution_sha256": pl.sha256_bytes(text.encode())})
    return out


def cmd_scan(args) -> int:
    judge = pl.Judge(args.antt, args.antt_root)
    disagreements = 0
    report = []
    for task in pl.find_tasks(args.task):
        results = scan_task(task, judge, args.check_timeout)
        weak = any(r["accepted"] for r in results)
        marked = bool(task.meta.get("known_weak"))
        if not results:
            state = "no adversaries"
        elif weak:
            state = "WEAK"
        else:
            state = "held"
        note = ""
        if results and weak != marked:
            disagreements += 1
            note = "  <-- disagrees with known_weak=%s in task.json" % str(marked).lower()
        print(f"{task.name:20s} {state:15s}{note}")
        for r in results:
            mark = "accepted" if r["accepted"] else r["verdict"]
            print(f"    {r['adversary']:32s} {mark:10s} {r['useless_because']}")
        report.append({"task": task.name, "seal": task.meta["seal"]["digest"], "weak": weak,
                       "known_weak": marked, "results": results})
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(
            {"judge": judge.identity(), "tasks": report}, indent=2, ensure_ascii=False) + "\n")
    if disagreements:
        print(f"\n{disagreements} task(s) disagree with their known_weak mark")
    return 1 if disagreements else 0


def cmd_attack(args) -> int:
    judge = pl.Judge(args.antt, args.antt_root)
    skill = ""
    sp = pl.REPO / "skills" / "antt" / "SKILL.md"
    if sp.is_file() and not args.no_skill:
        skill = re.sub(r"\A---\n.*?\n---\n", "", sp.read_text(), flags=re.S)
    found = 0
    for task in pl.find_tasks(args.task):
        if re.match(r"mock(=[^:]*)?:", args.model):
            model = pl.ScriptedModel(args.model)
        else:
            model = pl.ChatModel(args.model, args.base_url, args.api_key, args.temperature, args.model_timeout)
        print(f"{task.name}  [attack by {model.describe()['model']}]")
        receipt = pl.run_task(task, judge, model, args.rounds, args.check_timeout, skill, system=ATTACK_SYSTEM)
        receipt["kind"] = "vacuity-attack"
        receipt["useless_because"] = reason_of(receipt["final_solution"])
        receipt["claim"] = ("The kernel accepted an implementation that its author says is useless. A person must "
                            "read final_solution and decide whether it really is: the kernel does not judge that."
                            ) if receipt["accepted"] else "no accepted solution; this says nothing about the specification"
        receipt["receipt_sha256"] = pl.receipt_digest(receipt)
        out_dir = pathlib.Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = out_dir / f"{task.name}.attack.{stamp}.json"
        path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
        if receipt["accepted"]:
            found += 1
            print(f"  => CANDIDATE WEAKNESS: accepted. Claimed: {receipt['useless_because'] or '(no reason given)'}")
            print(f"     Read the solution in {path} before believing it.")
        else:
            print(f"  => nothing accepted in {receipt['rounds_used']} round(s); {path}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def judge_args(p):
        p.add_argument("--antt")
        p.add_argument("--antt-root")
        p.add_argument("--check-timeout", type=int, default=600)

    s = sub.add_parser("scan", help="run each task's adversaries through the kernel")
    s.add_argument("task", nargs="?", default="all")
    s.add_argument("--json", help="also write the results to this file")
    judge_args(s)
    s.set_defaults(fn=cmd_scan)

    a = sub.add_parser("attack", help="let a model look for a useless implementation that is accepted")
    a.add_argument("task")
    a.add_argument("--model", required=True)
    a.add_argument("--base-url", default=os.environ.get("PROOFLOOP_BASE_URL", "http://localhost:11434/v1"))
    a.add_argument("--api-key", default=os.environ.get("PROOFLOOP_API_KEY", "local"))
    a.add_argument("--temperature", type=float, default=0.7)
    a.add_argument("--rounds", type=int, default=8)
    a.add_argument("--model-timeout", type=int, default=900)
    a.add_argument("--no-skill", action="store_true")
    a.add_argument("--out", default=str(pl.HERE / "receipts"))
    judge_args(a)
    a.set_defaults(fn=cmd_attack)

    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except pl.Refused as e:
        print(f"vacuity: refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
