#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proofloop: a kernel-as-judge proof loop for local models, with sealed specs and receipts.

A task is a small AnTT project in which the statement to prove is SEALED: the model may write
exactly one file, src/Solution.antt, and the only judge is `antt check --no-cache` on a project
that the harness rebuilds from the sealed files before every check. The model's own opinion of
its proof counts for nothing.

    proofloop.py seal   TASK_DIR                  # write the hashes of the sealed files
    proofloop.py run    TASK_DIR --model NAME     # loop a model against the kernel
    proofloop.py verify RECEIPT.json              # recheck a receipt from scratch
    proofloop.py list                             # tasks and their seal state

Standard library only. The model is reached through an OpenAI-compatible chat endpoint, which
Ollama (http://localhost:11434/v1) and LM Studio (http://localhost:1234/v1) both serve.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
# (private, sealed task sets live outside the repository: point PROOFLOOP_TASKS at their folder)
TASKS = pathlib.Path(os.environ["PROOFLOOP_TASKS"]).resolve() if os.environ.get("PROOFLOOP_TASKS") else HERE / "tasks"
RECEIPT_FORMAT = 1

# What the model may write, and the sealed files every task must have.
SOLUTION = "src/Solution.antt"
REQUIRED_SEALED = ("src/Lib.antt", "src/Spec.antt", "src/Check.antt")
# Mounts every task gets. Paths are filled in from the AnTT folder in use.
MOUNTS = {"std": "lib", "native": "lib/native"}
MAX_SOLUTION_BYTES = 64 * 1024


class Refused(Exception):
    """The harness refuses to go on: a seal is broken or an input is malformed. Fails closed."""


# --------------------------------------------------------------------------- hashing


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def seal_digest(files: dict[str, str], config: dict) -> str:
    """One hash over the sealed files' hashes and the task's settings, in a fixed order."""
    canon = json.dumps({"files": dict(sorted(files.items())), "config": config},
                       sort_keys=True, separators=(",", ":"))
    return sha256_bytes(canon.encode())


# --------------------------------------------------------------------------- tasks


class Task:
    def __init__(self, directory: pathlib.Path):
        self.dir = directory.resolve()
        meta_path = self.dir / "task.json"
        if not meta_path.is_file():
            raise Refused(f"{self.dir}: no task.json")
        self.meta = json.loads(meta_path.read_text())
        self.name = self.meta["name"]
        if not re.fullmatch(r"[a-z][a-z0-9_]*", self.name):
            raise Refused(f"task name {self.name!r}: lowercase letters, digits and _ only")
        self.sealed_dir = self.dir / "sealed"

    # The settings that change what "accepted" means; they are part of the seal.
    def config(self) -> dict:
        return {
            "name": self.name,
            "native_extensions": sorted(self.meta.get("native_extensions", [])),
            "step_limit": self.meta.get("step_limit"),
        }

    def sealed_files(self) -> dict[str, pathlib.Path]:
        out = {}
        for p in sorted(self.sealed_dir.rglob("*")):
            if p.is_file():
                out[p.relative_to(self.sealed_dir).as_posix()] = p
        return out

    def current_hashes(self) -> dict[str, str]:
        return {rel: sha256_file(p) for rel, p in self.sealed_files().items()}

    def check_seal(self) -> tuple[dict[str, str], str]:
        """The sealed files' hashes and the seal digest; Refused if anything differs from task.json."""
        recorded = self.meta.get("seal")
        if not recorded:
            raise Refused(f"task {self.name}: not sealed. Run: proofloop.py seal {self.dir}")
        now = self.current_hashes()
        for need in REQUIRED_SEALED:
            if need not in now:
                raise Refused(f"task {self.name}: sealed/{need} is missing")
        if SOLUTION in now:
            raise Refused(f"task {self.name}: sealed/ must not contain {SOLUTION}")
        if now != recorded["files"]:
            changed = sorted(set(now) ^ set(recorded["files"])
                             | {k for k in now if recorded["files"].get(k) != now[k]})
            raise Refused(f"task {self.name}: SEAL BROKEN, sealed files differ from task.json: {changed}")
        digest = seal_digest(now, self.config())
        if digest != recorded["digest"]:
            raise Refused(f"task {self.name}: SEAL BROKEN, settings differ from those sealed")
        return now, digest

    def prompt(self) -> str:
        p = self.dir / "prompt.md"
        return p.read_text() if p.is_file() else ""


def cmd_seal(args) -> int:
    task = Task(pathlib.Path(args.task))
    files = task.current_hashes()
    for need in REQUIRED_SEALED:
        if need not in files:
            raise Refused(f"sealed/{need} is missing")
    task.meta["seal"] = {
        "files": files,
        "digest": seal_digest(files, task.config()),
        "sealed_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (task.dir / "task.json").write_text(json.dumps(task.meta, indent=2, ensure_ascii=False) + "\n")
    print(f"sealed {task.name}: {task.meta['seal']['digest']}")
    return 0


# --------------------------------------------------------------------------- the judge


class Judge:
    """Runs antt. Knows nothing about models."""

    def __init__(self, antt: str | None, antt_root: str | None):
        root = pathlib.Path(antt_root).resolve() if antt_root else REPO / "antt"
        exe = antt or os.environ.get("ANTT") or str(root / "target" / "release" / "antt")
        found = shutil.which(exe) if os.sep not in exe else exe
        if not found or not pathlib.Path(found).is_file():
            raise Refused(f"antt not found at {exe}. Build it (cd antt && cargo build --release -p antt) or pass --antt")
        self.exe = pathlib.Path(found).resolve()
        self.root = root
        if not (root / "lib").is_dir():
            raise Refused(f"{root}/lib not found: pass --antt-root, the AnTT folder whose lib/ the tasks mount")
        self.exe_sha256 = sha256_file(self.exe)

    def identity(self) -> dict:
        ident = {
            "antt_sha256": self.exe_sha256,
            "antt_path": str(self.exe),
            "platform": f"{platform.system()} {platform.machine()}",
        }
        try:
            v = subprocess.run([str(self.exe), "--version"], capture_output=True, text=True, timeout=30)
            ident["antt_version"] = (v.stdout or v.stderr).strip().splitlines()[0] if (v.stdout or v.stderr).strip() else ""
        except (OSError, subprocess.SubprocessError, IndexError):
            ident["antt_version"] = ""
        try:
            g = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"],
                               capture_output=True, text=True, timeout=30)
            ident["antt_source_commit"] = g.stdout.strip() if g.returncode == 0 else ""
            d = subprocess.run(["git", "-C", str(self.root), "status", "--porcelain", "--", "lib"],
                               capture_output=True, text=True, timeout=60)
            ident["antt_lib_dirty"] = bool(d.stdout.strip()) if d.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            ident["antt_source_commit"] = ""
        return ident

    def project_json(self, task: Task) -> str:
        cfg = task.config()
        proj = {"name": task.name,
                "mounts": {k: str(self.root / v) for k, v in MOUNTS.items()}}
        if cfg["native_extensions"]:
            proj["native-extensions"] = cfg["native_extensions"]
        # No "axioms" key, ever: a solution that declares an axiom is refused by antt.
        return json.dumps(proj, indent=2) + "\n"

    def check(self, task: Task, sealed: dict[str, str], solution: str, timeout: int) -> dict:
        """Rebuild the project from the sealed files plus `solution` in a fresh folder, check it with
        no cache, and verify afterwards that the sealed files in that folder are still as sealed."""
        work = pathlib.Path(tempfile.mkdtemp(prefix=f"proofloop-{task.name}-"))
        try:
            for rel, src in task.sealed_files().items():
                dst = work / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
            (work / "antt-project.json").write_text(self.project_json(task))
            sol = work / SOLUTION
            sol.parent.mkdir(parents=True, exist_ok=True)
            sol.write_text(solution)
            cmd = [str(self.exe), "check", "--no-cache"]
            if task.config()["step_limit"]:
                cmd += ["--step-limit", str(task.config()["step_limit"])]
            cmd.append("src")
            env = dict(os.environ)
            env.pop("ANTT_CACHE_DIR", None)
            env["NO_COLOR"] = "1"
            started = time.monotonic()
            try:
                run = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=timeout, env=env)
                status, out = run.returncode, (run.stdout + run.stderr)
            except subprocess.TimeoutExpired as e:
                status = 124
                out = ((e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""))
                out += f"\nproofloop: antt did not finish within {timeout} s"
            seconds = round(time.monotonic() - started, 3)
            # hashed after: the copies the kernel read are the sealed ones
            after = {rel: sha256_file(work / rel) for rel in sealed}
            if after != sealed:
                raise Refused(f"task {task.name}: sealed files changed during the check")
            out = out.replace(str(work) + os.sep, "").replace(str(work), ".")
            return {
                "exit_status": status,
                "accepted": status == 0,
                "verdict": {0: "accepted", 1: "refused", 2: "wrong-call", 3: "limit", 124: "timeout"}.get(status, "error"),
                "seconds": seconds,
                "output": out.strip(),
                "command": " ".join(["antt"] + cmd[1:]),
            }
        finally:
            shutil.rmtree(work, ignore_errors=True)


# --------------------------------------------------------------------------- models


SYSTEM = """You write proofs in AnTT, a proof checker with Agda-like syntax. AnTT is not Lean and not Agda.
You will be given a sealed specification and must write ONE file, src/Solution.antt, that defines
`pub solution` with the type the task asks for. A kernel checks your file; nothing else counts.

Rules:
- Reply with the complete contents of src/Solution.antt in one fenced code block, and nothing after it.
- No holes (`?name`), no `axiom`. They are refused.
- You cannot change the specification. Import what you need from it.
- When the kernel refuses your file you will be shown its exact output. Read the first sentence of
  each refusal: it mostly says what to write.
"""


def extract_solution(reply: str) -> str:
    """The last fenced block of a reply, or the whole reply if it has none."""
    blocks = re.findall(r"```[^\n`]*\n(.*?)```", reply, flags=re.S)
    text = blocks[-1] if blocks else reply
    # models that think aloud
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    return text.strip("\n") + "\n"


class ChatModel:
    def __init__(self, name: str, base_url: str, api_key: str, temperature: float, timeout: int):
        self.name, self.base_url, self.api_key = name, base_url.rstrip("/"), api_key
        self.temperature, self.timeout = temperature, timeout

    def describe(self) -> dict:
        return {"model": self.name, "endpoint": self.base_url, "temperature": self.temperature}

    def reply(self, messages: list[dict]) -> str:
        body = json.dumps({"model": self.name, "messages": messages,
                           "temperature": self.temperature, "stream": False}).encode()
        req = urllib.request.Request(self.base_url + "/chat/completions", data=body,
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {self.api_key}"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read())
        except urllib.error.URLError as e:
            raise Refused(f"cannot reach the model at {self.base_url}: {e}. Is Ollama or LM Studio running?")
        return data["choices"][0]["message"]["content"] or ""


class ScriptedModel:
    """Replies from files, in order: for tests and for replaying a transcript.
    `mock:a.antt,b.antt`, or `mock=LABEL:a.antt,b.antt`."""

    def __init__(self, spec: str):
        self.name = spec
        head, files = spec.split(":", 1)
        # `mock=LABEL:…` gives the scripted model a name of its own in receipts
        self.label = head.split("=", 1)[1] if "=" in head else "mock"
        self.files = [pathlib.Path(p) for p in files.split(",") if p]
        self.at = 0

    def describe(self) -> dict:
        return {"model": self.label, "endpoint": "", "temperature": 0,
                "files": [p.name for p in self.files]}

    def reply(self, messages: list[dict]) -> str:
        if self.at >= len(self.files):
            return "```antt\n-- (the scripted model has no more replies)\n```"
        text = self.files[self.at].read_text()
        self.at += 1
        return f"```antt\n{text}\n```"


# --------------------------------------------------------------------------- the loop


def task_message(task: Task, skill: str) -> str:
    parts = []
    if skill:
        parts.append("# AnTT reference\n\n" + skill)
    parts.append(f"# Task: {task.name}\n\n" + task.prompt().strip())
    for rel, path in task.sealed_files().items():
        if rel.endswith(".antt"):
            parts.append(f"## Sealed file `{rel}` (you cannot change it)\n\n```antt\n{path.read_text().rstrip()}\n```")
    parts.append("Write the complete `src/Solution.antt`.")
    return "\n\n".join(parts)


def run_task(task: Task, judge: Judge, model, rounds: int, check_timeout: int, skill: str,
             log=print, system: str = SYSTEM) -> dict:
    sealed, digest = task.check_seal()
    started = datetime.datetime.now(datetime.timezone.utc)
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": task_message(task, skill)}]
    history, final_solution, accepted = [], "", False
    for n in range(1, rounds + 1):
        t0 = time.monotonic()
        reply = model.reply(messages)
        model_seconds = round(time.monotonic() - t0, 3)
        solution = extract_solution(reply)
        if len(solution.encode()) > MAX_SOLUTION_BYTES:
            result = {"exit_status": 2, "accepted": False, "verdict": "too-large", "seconds": 0,
                      "output": f"proofloop: the solution is over {MAX_SOLUTION_BYTES} bytes", "command": ""}
        else:
            # the seal is checked again before every check: the task folder may have been edited meanwhile
            sealed_now, digest_now = task.check_seal()
            if digest_now != digest:
                raise Refused(f"task {task.name}: the seal changed during the run")
            result = judge.check(task, sealed_now, solution, check_timeout)
        history.append({
            "round": n,
            "solution": solution,
            "solution_sha256": sha256_bytes(solution.encode()),
            "verdict": result["verdict"],
            "exit_status": result["exit_status"],
            "model_seconds": model_seconds,
            "check_seconds": result["seconds"],
            "kernel_output": result["output"][-8000:],
        })
        final_solution = solution
        log(f"  round {n}: {result['verdict']} (model {model_seconds}s, check {result['seconds']}s)")
        if result["accepted"]:
            accepted = True
            break
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content":
                         "The kernel refused that file. Its output:\n\n```\n" + result["output"][-6000:] +
                         "\n```\n\nReply with the complete corrected `src/Solution.antt`."})
    receipt = {
        "format": RECEIPT_FORMAT,
        "task": task.name,
        "seal": {"digest": digest, "files": sealed, "config": task.config()},
        "model": model.describe(),
        "judge": judge.identity(),
        "max_rounds": rounds,
        "rounds_used": len(history),
        "accepted": accepted,
        "final_solution": final_solution,
        "final_solution_sha256": sha256_bytes(final_solution.encode()),
        "history": history,
        "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "claim": ("antt check --no-cache accepted src/ of a project built from the sealed files and this "
                  "solution, on the judge named here. It says nothing about whether the sealed statement "
                  "means what its author intended.") if accepted else "not accepted",
    }
    receipt["receipt_sha256"] = receipt_digest(receipt)
    return receipt


def receipt_digest(receipt: dict) -> str:
    body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    return sha256_bytes(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())


def find_tasks(selector: str) -> list[Task]:
    if selector == "all":
        return [Task(p.parent) for p in sorted(TASKS.glob("*/task.json"))]
    p = pathlib.Path(selector)
    if not p.is_dir():
        p = TASKS / selector
    return [Task(p)]


def cmd_run(args) -> int:
    judge = Judge(args.antt, args.antt_root)
    skill = ""
    if not args.no_skill:
        sp = pathlib.Path(args.skill) if args.skill else REPO / "skills" / "antt" / "SKILL.md"
        if sp.is_file():
            skill = re.sub(r"\A---\n.*?\n---\n", "", sp.read_text(), flags=re.S)
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    passed = total = 0
    for task in find_tasks(args.task):
        if re.match(r"mock(=[^:]*)?:", args.model):
            model = ScriptedModel(args.model)
        else:
            model = ChatModel(args.model, args.base_url, args.api_key, args.temperature, args.model_timeout)
        print(f"{task.name}  [{model.describe()['model']}]")
        receipt = run_task(task, judge, model, args.rounds, args.check_timeout, skill)
        safe_model = re.sub(r"[^A-Za-z0-9._-]+", "-", receipt["model"]["model"])
        path = out_dir / f"{task.name}.{safe_model}.{stamp}.json"
        path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
        total += 1
        passed += receipt["accepted"]
        print(f"  => {'ACCEPTED' if receipt['accepted'] else 'not accepted'} "
              f"in {receipt['rounds_used']} round(s); receipt {path}")
    print(f"{passed}/{total} accepted")
    return 0 if passed == total else 1


def verify_receipt(receipt: dict, judge: Judge, check_timeout: int, task_dir: str | None = None) -> list[str]:
    """Problems found when rechecking a receipt from scratch; empty if it holds."""
    problems = []
    if receipt.get("format") != RECEIPT_FORMAT:
        return [f"unknown receipt format {receipt.get('format')!r}"]
    if receipt_digest(receipt) != receipt.get("receipt_sha256"):
        problems.append("the receipt was edited after it was written (receipt_sha256 does not match)")
    if sha256_bytes(receipt["final_solution"].encode()) != receipt["final_solution_sha256"]:
        problems.append("final_solution does not match final_solution_sha256")
    task = Task(pathlib.Path(task_dir) if task_dir else TASKS / receipt["task"])
    try:
        sealed, digest = task.check_seal()
    except Refused as e:
        return problems + [str(e)]
    if digest != receipt["seal"]["digest"] or sealed != receipt["seal"]["files"]:
        problems.append("the task here is not the one the receipt was sealed against (seal digest differs)")
        return problems
    result = judge.check(task, sealed, receipt["final_solution"], check_timeout)
    if result["accepted"] != receipt["accepted"]:
        problems.append(f"the receipt says accepted={receipt['accepted']} but this judge says {result['verdict']}:\n"
                        + result["output"][-2000:])
    if judge.exe_sha256 != receipt["judge"]["antt_sha256"]:
        # not a failure: an independent binary agreeing is worth more, but say so
        print("  note: rechecked with a different antt binary than the receipt's")
    return problems


def cmd_verify(args) -> int:
    judge = Judge(args.antt, args.antt_root)
    bad = 0
    for path in args.receipt:
        receipt = json.loads(pathlib.Path(path).read_text())
        problems = verify_receipt(receipt, judge, args.check_timeout, args.task_dir)
        if problems:
            bad += 1
            print(f"FAIL {path}")
            for p in problems:
                print("  - " + p)
        else:
            print(f"ok   {path}: task {receipt['task']}, accepted={receipt['accepted']}, "
                  f"model {receipt['model']['model']}, rounds {receipt['rounds_used']}")
    return 1 if bad else 0


def cmd_list(args) -> int:
    for p in sorted(TASKS.glob("*/task.json")):
        task = Task(p.parent)
        try:
            _, digest = task.check_seal()
            state = "sealed " + digest[:12]
        except Refused as e:
            state = "NOT OK: " + str(e)
        print(f"{task.name:24s} {state:22s} {task.meta.get('title', '')}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def judge_args(p):
        p.add_argument("--antt", help="the antt executable (default: $ANTT, else antt/target/release/antt)")
        p.add_argument("--antt-root", help="the AnTT folder whose lib/ is mounted (default: this repository's antt/)")
        p.add_argument("--check-timeout", type=int, default=600, help="seconds allowed for one kernel check")

    s = sub.add_parser("seal", help="record the hashes of a task's sealed files in its task.json")
    s.add_argument("task")
    s.set_defaults(fn=cmd_seal)

    r = sub.add_parser("run", help="loop a model against the kernel on one task or on all")
    r.add_argument("task", help="a task name, a task folder, or 'all'")
    r.add_argument("--model", required=True, help="model name at the endpoint, or mock:FILE[,FILE...]")
    r.add_argument("--base-url", default=os.environ.get("PROOFLOOP_BASE_URL", "http://localhost:11434/v1"),
                   help="OpenAI-compatible endpoint (Ollama: :11434/v1, LM Studio: :1234/v1)")
    r.add_argument("--api-key", default=os.environ.get("PROOFLOOP_API_KEY", "local"))
    r.add_argument("--temperature", type=float, default=0.2)
    r.add_argument("--rounds", type=int, default=12)
    r.add_argument("--model-timeout", type=int, default=900)
    r.add_argument("--skill", help="reference text shown to the model (default: skills/antt/SKILL.md)")
    r.add_argument("--no-skill", action="store_true", help="show the model no reference text")
    r.add_argument("--out", default=str(HERE / "receipts"))
    judge_args(r)
    r.set_defaults(fn=cmd_run)

    v = sub.add_parser("verify", help="recheck receipts from scratch with this machine's antt")
    v.add_argument("receipt", nargs="+")
    v.add_argument("--task-dir", help="the task folder, if not community/proofloop/tasks/NAME")
    judge_args(v)
    v.set_defaults(fn=cmd_verify)

    l = sub.add_parser("list", help="tasks and their seal state")
    l.set_defaults(fn=cmd_list)

    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except Refused as e:
        print(f"proofloop: refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
