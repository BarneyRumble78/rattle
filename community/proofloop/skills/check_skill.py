#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Have the kernel check every ```antt block of a skill file, so that the examples a model copies
are ones AnTT accepts.

    python3 community/proofloop/skills/check_skill.py [SKILL.md ...] [--antt PATH]
"""

import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("skills", nargs="*", default=[str(p) for p in sorted(HERE.glob("*.md"))])
    ap.add_argument("--antt", default=str(REPO / "antt" / "target" / "release" / "antt"))
    args = ap.parse_args()
    args.antt = str(pathlib.Path(args.antt).resolve())  # (it runs from a temporary folder)
    lib = REPO / "antt" / "lib"
    bad = 0
    for skill in args.skills:
        text = pathlib.Path(skill).read_text()
        blocks = re.findall(r"```antt\n(.*?)```", text, flags=re.S)
        if not blocks:
            print(f"FAIL {skill}: no ```antt block")
            bad += 1
            continue
        for i, block in enumerate(blocks, 1):
            with tempfile.TemporaryDirectory() as tmp:
                root = pathlib.Path(tmp)
                (root / "src").mkdir()
                (root / "antt-project.json").write_text(json.dumps(
                    {"name": "skill", "mounts": {"std": str(lib), "native": str(lib / "native")},
                     "native-extensions": ["nat"]}))
                (root / "src" / "Lib.antt").write_text("pub mod Block\n")
                (root / "src" / "Block.antt").write_text(block)
                run = subprocess.run([args.antt, "check", "--no-cache", "src"], cwd=root,
                                     capture_output=True, text=True, timeout=600)
                if run.returncode != 0:
                    bad += 1
                    print(f"FAIL {skill} block {i}: antt exited {run.returncode}")
                    print("  " + "\n  ".join((run.stdout + run.stderr).strip().splitlines()[:8]))
                else:
                    print(f"ok   {skill} block {i}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
