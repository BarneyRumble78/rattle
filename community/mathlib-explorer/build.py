#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build a static, searchable website of the AnTT translation of Mathlib.

    python3 community/mathlib-explorer/build.py --out site
    python3 -m http.server -d site 8000        # then open http://localhost:8000

Search by Lean's name (Finset.card_union_le) or this library's (Finset.card_union_le-…), by part of
either, or restrict to a module prefix. Each result shows the line to import it with, its statement
as the translation states it, and a link to the line in the source.

It reads the library through antt/mathlib/tools/find.py, the same tables that tool prints from, and
runs no checker: a statement shown here is the TEXT of the translation. Whether it means what Lean's
does is a separate question (antt/mathlib/TRUST.md).

Output: index.html, app.js, style.css, data/meta.json, data/modules.json, data/names.tsv and
data/s/NNN.json (statements, in shards loaded on demand). About 100 MB in all; the names index,
which every visitor loads, is the largest single file.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import pathlib
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # (no __pycache__ beside find.py, in upstream's folder)
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
MATHLIB = REPO / "antt" / "mathlib"
SHARDS = 512
MAX_LINES = 16
MAX_CHARS = 1400

sys.path.insert(0, str(MATHLIB / "tools"))
import find as F  # noqa: E402


def key_of(module: str, there: str) -> str:
    return f"{module}\t{there}"


def resolve(row):
    """(import module, import name, declaring module, declared name) of a row, or None."""
    try:
        module, there = F.item(row)
        dmod, dthere = F.origin(*(row[2:] if "." not in row[3] else F.item(row)))
        return module, there, dmod, dthere
    except Exception:  # noqa: BLE001  (a row the finder itself can't place: shown without a statement)
        return None


def statement(dmod: str, dthere: str):
    """(file relative to the repository, line, text) of a declaration, or None."""
    try:
        d = F.declaration(dmod, dthere)
        if not d:
            return None
        file = F.place(dmod)[0]
    except Exception:  # noqa: BLE001
        return None
    lines = [line for block in d[4] for line in block] + d[5]
    more = len(lines) - MAX_LINES
    text = "\n".join(lines[:MAX_LINES])
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + " …"
    if more > 0:
        text += f"\n-- and {more} more lines"
    return str(pathlib.Path(file).resolve().relative_to(REPO)), d[3], text


def work(rows):
    out = []
    for row in rows:
        r = resolve(row)
        if r is None:
            out.append((row, None, None))
            continue
        module, there, dmod, dthere = r
        out.append((row, (module, there, dmod, dthere), statement(dmod, dthere)))
    return out


def git(*args) -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                              timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="the folder to write the site into (emptied first)")
    ap.add_argument("--source-url", help="where links to source lines point, e.g. "
                    "https://github.com/OWNER/rattle/blob/COMMIT (default: this checkout's origin and commit)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--limit", type=int, help="only the first N rows, for a quick test")
    args = ap.parse_args(argv)

    started = time.time()
    found, _, _ = F.table()
    rows = sorted({r for r in found if r[1]}, key=lambda r: (r[0] or r[1]).lower())
    if args.limit:
        rows = rows[: args.limit]
    print(f"{len(rows)} rows from the finder's tables", flush=True)

    # group rows by module so that a worker reads each file once
    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(r[2], []).append(r)
    batches, batch = [], []
    for g in groups.values():
        batch += g
        if len(batch) >= 400:
            batches.append(batch)
            batch = []
    if batch:
        batches.append(batch)

    results = []
    with multiprocessing.get_context("fork").Pool(args.jobs) as pool:
        for i, part in enumerate(pool.imap_unordered(work, batches, chunksize=1)):
            results += part
            if i % 100 == 0:
                print(f"  {len(results)}/{len(rows)} rows read", flush=True)

    out = pathlib.Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    (out / "data" / "s").mkdir(parents=True)

    modules: dict[str, int] = {}
    decl_ids: dict[str, int] = {}
    shards: list[dict] = [{} for _ in range(SHARDS)]
    names = []
    placed = missing = 0
    for row, r, st in sorted(results, key=lambda x: ((x[0][0] or x[0][1]).lower(), x[0][1])):
        lean, here = row[0], row[1]
        decl = ""
        if r is None:
            module, there = row[2], row[3]
            missing += 1
        else:
            module, there, dmod, dthere = r
            if st:
                key = key_of(dmod, dthere)
                if key not in decl_ids:
                    decl_ids[key] = len(decl_ids)
                    shards[decl_ids[key] % SHARDS][str(decl_ids[key])] = list(st)
                decl = str(decl_ids[key])
                placed += 1
            else:
                missing += 1
        mi = modules.setdefault(module, len(modules))
        # lean name, name here, module index, name to import (empty if the same as here), declaration id
        imp = "" if there == here else there
        names.append("\t".join((lean, here, str(mi), imp, decl)))

    (out / "data" / "names.tsv").write_text("\n".join(names) + "\n", encoding="utf-8")
    (out / "data" / "modules.json").write_text(json.dumps(list(modules), ensure_ascii=False), encoding="utf-8")
    for i, s in enumerate(shards):
        (out / "data" / "s" / f"{i:03d}.json").write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")),
                                                          encoding="utf-8")

    commit = git("rev-parse", "HEAD")
    source = args.source_url
    if not source:
        remote = git("config", "--get", "remote.origin.url").removesuffix(".git")
        if remote.startswith("git@github.com:"):
            remote = "https://github.com/" + remote.split(":", 1)[1]
        if "github.com" in remote and commit:
            source = f"{remote.split('github.com', 1)[0]}github.com{remote.split('github.com', 1)[1]}/blob/{commit}"
    meta = {"rows": len(names), "with_statement": placed, "without_statement": missing,
            "declarations": len(decl_ids),
            "modules": len(modules), "shards": SHARDS, "commit": commit, "source_url": source or "",
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (out / "data" / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    for f in ("index.html", "app.js", "style.css"):
        shutil.copyfile(HERE / "web" / f, out / f)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"wrote {out}: {len(names)} names, {placed} with a statement, {missing} without, "
          f"{len(modules)} modules, {size / 1e6:.0f} MB, in {time.time() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
