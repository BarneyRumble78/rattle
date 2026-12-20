#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Talk to `antt lsp --stdio` as an editor does, and check that it answers: initialize, open a file
with one good and one bad declaration, and wait for diagnostics that name the bad one only.

    python3 community/editors/lsp_smoke.py [--antt PATH]
"""

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import time

REPO = pathlib.Path(__file__).resolve().parent.parent.parent


def send(proc, msg):
    body = json.dumps(msg).encode()
    proc.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    proc.stdin.flush()


def reader(proc, inbox):
    while True:
        headers = {}
        while True:
            line = proc.stdout.readline()
            if not line:
                return
            line = line.decode().strip()
            if not line:
                break
            k, _, v = line.partition(":")
            headers[k.lower()] = v.strip()
        n = int(headers.get("content-length", 0))
        inbox.append(json.loads(proc.stdout.read(n)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--antt", default=str(REPO / "antt" / "target" / "release" / "antt"))
    ap.add_argument("--timeout", type=float, default=120)
    args = ap.parse_args()
    args.antt = str(pathlib.Path(args.antt).resolve())  # (it runs from a temporary folder)

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        (root / "src").mkdir()
        lib = REPO / "antt" / "lib"
        (root / "antt-project.json").write_text(json.dumps({"name": "smoke", "mounts": {"std": str(lib)}}))
        source = ("from std.Path use refl, ◌≡◌\n\n"
                  "good : (A : Type 0) (a : A) → a ≡ a\n"
                  "good A a = refl\n\n"
                  "bad : (A : Type 0) (a : A) → a ≡ a\n"
                  "bad A a = nothing_by_this_name\n")
        doc = root / "src" / "Lib.antt"
        doc.write_text(source)
        uri = doc.as_uri()

        proc = subprocess.Popen([args.antt, "lsp", "--stdio"], cwd=root, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        inbox = []
        threading.Thread(target=reader, args=(proc, inbox), daemon=True).start()
        send(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"processId": None, "rootUri": root.as_uri(), "capabilities": {}}})
        deadline = time.time() + args.timeout
        while time.time() < deadline and not any(m.get("id") == 1 for m in inbox):
            time.sleep(0.05)
        init = next((m for m in inbox if m.get("id") == 1), None)
        if not init or "result" not in init:
            print(f"FAIL: no answer to initialize: {init}")
            proc.kill()
            return 1
        caps = sorted(init["result"].get("capabilities", {}))
        print("ok   initialize; capabilities: " + ", ".join(caps))
        send(proc, {"jsonrpc": "2.0", "method": "initialized", "params": {}})
        send(proc, {"jsonrpc": "2.0", "method": "textDocument/didOpen",
                    "params": {"textDocument": {"uri": uri, "languageId": "antt", "version": 1, "text": source}}})
        diags = None
        while time.time() < deadline:
            for m in inbox:
                if m.get("method") == "textDocument/publishDiagnostics" and m["params"]["uri"] == uri:
                    diags = m["params"]["diagnostics"]
            if diags is not None and any(d.get("severity") == 1 for d in diags):
                break
            time.sleep(0.1)
        bad = 0
        errors = [d for d in (diags or []) if d.get("severity") == 1]
        if not errors:
            print(f"FAIL: no error diagnostic for the bad declaration; got {diags}")
            bad += 1
        else:
            lines = sorted({d["range"]["start"]["line"] for d in errors})
            print(f"ok   {len(errors)} error diagnostic(s) on line(s) {[l + 1 for l in lines]}: "
                  + errors[0]["message"].splitlines()[0][:100])
            if any(l < 5 for l in lines):
                print("FAIL: an error was reported on the good declaration")
                bad += 1
        send(proc, {"jsonrpc": "2.0", "id": 2, "method": "textDocument/hover",
                    "params": {"textDocument": {"uri": uri}, "position": {"line": 3, "character": 11}}})
        while time.time() < deadline and not any(m.get("id") == 2 for m in inbox):
            time.sleep(0.05)
        hover = next((m for m in inbox if m.get("id") == 2), {}).get("result")
        if hover:
            print("ok   hover on `refl`: " + json.dumps(hover.get("contents"))[:100])
        else:
            print("FAIL: no hover on `refl`")
            bad += 1
        send(proc, {"jsonrpc": "2.0", "id": 3, "method": "shutdown"})
        send(proc, {"jsonrpc": "2.0", "method": "exit"})
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
