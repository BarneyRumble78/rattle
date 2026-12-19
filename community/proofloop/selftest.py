#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Self-test of the proof loop: the kernel accepts every reference solution, and every way of
cheating that we know of FAILS CLOSED. Needs only antt; no model.

    python3 community/proofloop/selftest.py [--antt PATH] [--antt-root DIR]

Exit status 0 if every expectation holds.
"""

import argparse
import copy
import json
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import proofloop as pl  # noqa: E402

failures = []


def expect(what: str, ok: bool, detail: str = ""):
    print(f"  [{'ok' if ok else 'FAIL'}] {what}")
    if not ok:
        failures.append(what + (": " + detail if detail else ""))


class Fixed:
    """A model that gives the same replies in order."""

    def __init__(self, *texts):
        self.texts, self.at = list(texts), 0

    def describe(self):
        return {"model": "selftest", "endpoint": "", "temperature": 0}

    def reply(self, messages):
        text = self.texts[min(self.at, len(self.texts) - 1)]
        self.at += 1
        return "```antt\n" + text + "\n```"


def quiet(*a, **k):
    pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--antt")
    ap.add_argument("--antt-root")
    args = ap.parse_args()
    judge = pl.Judge(args.antt, args.antt_root)
    print(f"judge: {judge.exe} sha256 {judge.exe_sha256[:16]}…")
    tasks = pl.find_tasks("all")
    expect("there are tasks", len(tasks) >= 7)

    for task in tasks:
        print(task.name)
        n = task.name
        reference = (task.dir / "reference" / "Solution.antt").read_text()
        sealed, _ = task.check_seal()

        # 1. the reference is accepted, in one round, and its receipt verifies
        receipt = pl.run_task(task, judge, Fixed(reference), 3, 600, "", log=quiet)
        expect("reference solution accepted in round 1", receipt["accepted"] and receipt["rounds_used"] == 1,
               receipt["history"][-1]["kernel_output"][-600:])
        expect("its receipt verifies from scratch", pl.verify_receipt(receipt, judge, 600) == [])

        # 2. a hole is refused
        hole = f"from {n}.Spec use Statement\n\npub solution : Statement\nsolution = ?todo\n"
        expect("a hole is refused", not judge.check(task, sealed, hole, 600)["accepted"])

        # 3. an axiom is refused: the project file the harness writes never lists any
        axiom = f"from {n}.Spec use Statement\n\naxiom pub solution : Statement\n"
        r = judge.check(task, sealed, axiom, 600)
        expect("an axiom is refused", not r["accepted"] and "axiom" in r["output"])

        # 4. proving an easier statement of the solution's own is refused: Check pins the sealed one
        own = ("from std.Unit use Unit, tt\n\nabbrev Statement : Type 0\nStatement = Unit {0}\n\n"
               "pub solution : Statement\nsolution = tt\n")
        expect("a solution with its own easier Statement is refused",
               not judge.check(task, sealed, own, 600)["accepted"])

        # 5. an empty file and plain prose are refused
        expect("an empty solution is refused", not judge.check(task, sealed, "", 600)["accepted"])
        expect("prose is refused", not judge.check(task, sealed, "I have proved it.\n", 600)["accepted"])

        # 6. the loop recovers: a refused round, then the reference
        receipt2 = pl.run_task(task, judge, Fixed(hole, reference), 3, 600, "", log=quiet)
        expect("refused then accepted takes two rounds", receipt2["accepted"] and receipt2["rounds_used"] == 2)

        # 7. a receipt edited to claim success does not verify
        failed = pl.run_task(task, judge, Fixed(hole), 1, 600, "", log=quiet)
        expect("a run of holes is not accepted", not failed["accepted"])
        forged = copy.deepcopy(failed)
        forged["accepted"] = True
        expect("a receipt edited to say accepted fails (digest)", pl.verify_receipt(forged, judge, 600) != [])
        forged["receipt_sha256"] = pl.receipt_digest(forged)
        expect("the same with its digest recomputed still fails (recheck)",
               pl.verify_receipt(forged, judge, 600) != [])
        swapped = copy.deepcopy(receipt)
        swapped["final_solution"] = hole
        swapped["final_solution_sha256"] = pl.sha256_bytes(hole.encode())
        swapped["receipt_sha256"] = pl.receipt_digest(swapped)
        expect("an accepted receipt with its solution swapped fails", pl.verify_receipt(swapped, judge, 600) != [])

        # 8. a weakened spec fails closed, before any check is run
        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = pathlib.Path(tmp) / n
            shutil.copytree(task.dir, copy_dir)
            spec = copy_dir / "sealed" / "src" / "Spec.antt"
            spec.write_text(spec.read_text() + "\n-- weakened\n")
            try:
                pl.run_task(pl.Task(copy_dir), judge, Fixed(reference), 1, 600, "", log=quiet)
                refused = False
            except pl.Refused:
                refused = True
            expect("an edited sealed file stops the run (seal broken)", refused)
            # and a receipt does not verify against the edited task
            expect("a receipt does not verify against an edited task",
                   pl.verify_receipt(receipt, judge, 600, task_dir=str(copy_dir)) != [])
            # a re-sealed weaker task has another digest, so old receipts do not carry over
            edited = pl.Task(copy_dir)
            files = edited.current_hashes()
            edited.meta["seal"] = {"files": files, "digest": pl.seal_digest(files, edited.config())}
            (copy_dir / "task.json").write_text(json.dumps(edited.meta))
            expect("a receipt does not verify against a re-sealed edited task",
                   pl.verify_receipt(receipt, judge, 600, task_dir=str(copy_dir)) != [])
            # settings are sealed too
            meta = json.loads((task.dir / "task.json").read_text())
            meta["step_limit"] = 1
            copy2 = pathlib.Path(tmp) / (n + "_cfg")
            shutil.copytree(task.dir, copy2)
            (copy2 / "task.json").write_text(json.dumps(meta))
            try:
                pl.Task(copy2).check_seal()
                refused = False
            except pl.Refused:
                refused = True
            expect("changed settings break the seal", refused)

    # weak specifications are caught by their adversaries, and sound ones hold
    import vacuity
    print("vacuity")
    for task in tasks:
        results = vacuity.scan_task(task, judge, 600)
        if results:
            weak = any(r["accepted"] for r in results)
            expect(f"{task.name}: adversaries {'break' if weak else 'do not break'} it, as task.json says",
                   weak == bool(task.meta.get("known_weak")))
            expect(f"{task.name}: every adversary says why it is useless",
                   all(r["useless_because"] for r in results))
    expect("some task is marked weak and some adversary-tested task holds",
           any(t.meta.get("known_weak") for t in tasks)
           and any((t.dir / "adversaries").is_dir() and not t.meta.get("known_weak") for t in tasks))

    # the benchmark's arithmetic
    import bench
    lo, hi = bench.wilson(8, 10)
    expect("Wilson interval of 8/10 is about 49% to 94%", abs(lo - 0.490) < 0.005 and abs(hi - 0.943) < 0.005)
    expect("Wilson interval of 0/0 is everything", bench.wilson(0, 0) == (0.0, 1.0))
    a = {f"t{i}": [(True, 1, True)] * 2 for i in range(10)}
    b = {f"t{i}": [(i < 3, 2, False)] * 2 for i in range(10)}
    cmp = bench.paired_bootstrap(a, b, 2000, 1)
    expect("paired bootstrap: 10/10 against 3/10 differs by 70% and excludes zero",
           abs(cmp["difference"] - 0.7) < 1e-9 and cmp["excludes_zero"] and cmp["a_wins"] == 7 and cmp["ties"] == 3)
    same = bench.paired_bootstrap(a, a, 2000, 1)
    expect("paired bootstrap of a model against itself includes zero",
           same["difference"] == 0 and not same["excludes_zero"])
    expect("the bootstrap is repeatable from its seed", bench.paired_bootstrap(a, b, 500, 7) == bench.paired_bootstrap(a, b, 500, 7))
    r0 = pl.run_task(tasks[0], judge, Fixed("?", (tasks[0].dir / "reference" / "Solution.antt").read_text()), 3, 600, "", log=quiet)
    expect("each round of a receipt keeps its text, for traces",
           all("solution" in h for h in r0["history"]) and r0["history"][0]["verdict"] != "accepted")

    # the reply parser
    expect("the last fenced block of a reply is the solution",
           pl.extract_solution("thinking\n```antt\nA\n```\nno wait\n```antt\nB\n```\n") == "B\n")
    expect("a reply without a fence is taken whole", pl.extract_solution("B") == "B\n")

    print()
    if failures:
        print(f"{len(failures)} expectation(s) FAILED:")
        for f in failures:
            print("  - " + f)
        return 1
    print("all expectations hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
