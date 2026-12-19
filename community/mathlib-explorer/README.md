# Mathlib in AnTT: a searchable website

A static site for looking things up in the AnTT translation of Lean's Mathlib (`antt/mathlib`).
Search by Lean's name or by this library's. Each result shows the line to import it with, its
statement as the translation states it, and a link to the source line.

```sh
python3 community/mathlib-explorer/build.py --out site       # about 30 s, about 210 MB
python3 -m http.server -d site 8000                          # http://localhost:8000
```

`build.py` reads the library through `antt/mathlib/tools/find.py`, using the same tables that
tool prints from, so a lookup here agrees with `find.py NAME`. It runs no checker and needs only
Python 3.

| | |
|---|---|
| Names indexed | about 390,000 (Lean's names and this library's, including `std`) |
| With a statement | all but about 600: constructors, fields and primitives have none |
| Loaded by every visitor | `data/names.tsv`, 35 MB (about 6 MB gzipped, as GitHub Pages serves it) |
| Loaded on a click | one shard of statements, about 350 KB |

Search is by name only. Results come in this order: exact name, then the last part of a name,
then a prefix, then a match anywhere in it. Lean's `_private` helpers come last. To search by
statement, by operator or by instance, use `find.py -w` and `find.py -i`.

## Publishing

`.github/workflows/mathlib-explorer.yml` builds the site and checks it in a browser on every
change, and deploys it to GitHub Pages from `main`. Turn Pages on first: in the repository's
Settings, under Pages, set the source to GitHub Actions.

## What it does not say

A statement shown here is the text of the translation. It does not show that the translated
statement means what Lean's does; [`antt/mathlib/TRUST.md`](../../antt/mathlib/TRUST.md) lists the
known differences. The GRH translation is not included, because it is generated on your own
machine.
