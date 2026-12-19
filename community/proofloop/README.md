# proofloop: the kernel is the judge

A proof loop for **local models**, with sealed specifications and receipts. A model writes a
proof; AnTT's kernel accepts or refuses it; the model sees the kernel's exact words and tries
again. Nothing the model says about its own work counts.

It needs the `antt` binary, Python 3 (standard library only), and a local model behind an
OpenAI-compatible endpoint: Ollama or LM Studio. No paid API is used or needed.

```sh
# 0. build the checker once (see ../mac/QUICKSTART.md)
(cd antt && cargo build --release -p antt)

# 1. the harness tests itself: no model needed
python3 community/proofloop/selftest.py

# 2. run a local model on every task
ollama serve &                                   # or start LM Studio's server
python3 community/proofloop/proofloop.py run all --model qwen2.5-coder:32b
python3 community/proofloop/proofloop.py run all --model gemma3:27b \
    --base-url http://localhost:1234/v1          # LM Studio

# 3. anyone can recheck a receipt from scratch
python3 community/proofloop/proofloop.py verify community/proofloop/receipts/*.json

# 4. attack the specifications instead of the proofs
python3 community/proofloop/vacuity.py scan
python3 community/proofloop/vacuity.py attack clamp_weak --model qwen2.5-coder:32b
```

The model names above are examples; use whatever your server lists.

## How a task is sealed

```
tasks/NAME/
  task.json              name, settings, and the SHA-256 of every sealed file
  prompt.md              the task in words
  sealed/src/Spec.antt   the definitions and the statement:  abbrev pub Statement : Type 0
  sealed/src/Check.antt  check : Statement ; check = solution
  sealed/src/Lib.antt    the module list
  reference/             one accepted solution, used only by the self-test
  adversaries/           useless implementations, for vacuity.py
```

The model may write exactly one file, `src/Solution.antt`. Before **every** check the harness

1. recomputes the hashes of the sealed files and stops if any differs from `task.json`;
2. builds a fresh project in a temporary folder from the sealed files, the solution, and a
   project file that it writes itself and that never lists an axiom;
3. runs `antt check --no-cache src`, so nothing is taken on trust from a cache;
4. hashes the sealed files in that folder again after the check.

`Check.antt` pins the solution to the sealed `Statement`, so proving some easier statement of the
solution's own is refused. A hole is refused because the check runs without `--allow-holes`.
An axiom is refused because the project file names none.

## Receipts

Each run writes a JSON receipt: the seal digest, the hash of the `antt` binary and the source
commit, the model and endpoint, every round's verdict and kernel output, the final solution and
its hash, and a digest of the receipt itself. `proofloop.py verify` rebuilds the project and
rechecks the solution on your machine; a receipt edited to claim success fails, with or without
a recomputed digest. A receipt rechecked by a *different* `antt` build is worth more than one
rechecked by the same build, and `verify` tells you which you did.

## What an accepted receipt says, and what it does not

It says: this build of AnTT, with no cache and no axioms, accepted this file as a proof of the
sealed statement.

It does not say:

- that the statement means what its author intended. `rle_weak` and `clamp_weak` are here to
  make the point: the kernel accepts an encoder that compresses nothing and a "clamp" that
  returns 0, because their statements never ruled those out. `vacuity.py` exists to look for
  this, and finding nothing proves nothing;
- that AnTT is sound. Its kernel and elaborator are new; see
  [the threat model](../../rattle/docs/THREAT_MODEL.md) and
  [what "accepted" says](../../antt/docs/what-accepted-says.md);
- that the model had not seen the answer. The reference solutions are in this repository, and
  the easy tasks are textbook lemmas. Treat pass rates on these tasks as a smoke test of your
  setup, not as a benchmark. A benchmark needs tasks written after the model's training cutoff
  and kept out of public repositories until they are retired;
- anything about a platform upstream does not vouch for. Upstream tested AnTT on x86-64 Linux.

## The tasks

| Task | Level | Statement |
|---|---|---|
| `add_comm` | 1 | native addition commutes |
| `min_lower` | 1 | a minimum by a Boolean test is at most both arguments |
| `len_append` | 2 | the length of an append is the sum of the lengths |
| `map_len` | 2 | `map` keeps the length |
| `sum_double` | 2 | summing doubled elements doubles the sum |
| `clamp_exact` | 2 | give a function bounded by 10 that fixes inputs up to 10, with both proofs |
| `rev_rev` | 3 | reversing twice is the identity (needs a lemma) |
| `clamp_weak` | 2 | **deliberately weak**: bounded by 10, nothing else |
| `rle_weak` | 3 | **deliberately weak**: an encoder whose output decodes back, with no clause about size |

## Adding a task

Copy a task folder, edit `sealed/src/Spec.antt` and `prompt.md`, write a `reference/Solution.antt`
that the kernel accepts, then `proofloop.py seal tasks/NAME`. Do not name a task after a function
its solutions are likely to define: the task's name is the library's name, and a declaration of
the same name clashes with it. Commit `task.json` *before* you run any model on the task: the
commit is your preregistration, and the seal digest in every later receipt points back to it.

## Repeated runs, comparisons and traces: `bench.py`

```sh
# five independent runs of every task, per model; every receipt is kept
python3 community/proofloop/bench.py run all --model qwen2.5-coder:32b --repeats 5 --out runs/qwen
python3 community/proofloop/bench.py run all --model gemma3:27b        --repeats 5 --out runs/gemma

# pass rates with intervals, a per-task table, and a paired comparison
python3 community/proofloop/bench.py summarize runs/qwen runs/gemma --compare qwen2.5-coder:32b gemma3:27b

# (refused file, kernel output, next file) as JSON lines, for studying or fine-tuning repairs
python3 community/proofloop/bench.py traces runs/qwen runs/gemma --out traces.jsonl
```

`summarize` reads receipts only. It leaves out any receipt whose digest does not match, leaves
the deliberately weak tasks out of scores, and warns when the models were not run under the same
rounds, temperature and reference text, when a task appears under two seals, or when different
`antt` binaries judged. How to read its numbers:

- The 95% interval on a pass rate is a Wilson interval over runs. Runs of one task are not
  independent of each other, so it is narrower than the truth.
- `--compare A B` resamples **tasks**, not runs, and reports the difference in mean per-task
  pass rate with a bootstrap interval. With fewer than about 20 tasks it is a hint, and the tool
  says so.
- In `traces`, only the lines with `"fixed": true` show a repair that the kernel accepted. The
  rest show a next attempt that was refused too.

### Private task sets (the start of a benchmark)

The tasks in this repository are public, so a model may have seen them. For numbers that mean
something, write new tasks, keep them out of every public repository, and bind yourself to them
before any run:

```sh
export PROOFLOOP_TASKS=/path/to/private/tasks
python3 community/proofloop/bench.py commit > commitment.json    # publish this first
python3 community/proofloop/bench.py run all --model … --out runs/…
```

`commitment.json` holds only seal digests. Every receipt carries the digest of the task it was
run on, so when the tasks are retired and published, anyone can check that they are the ones
committed to and recheck every receipt with `proofloop.py verify`.

## A short skill for small models

`skills/antt-short.md` is a quarter the length of upstream's skill (about 700 words against
2,900), for models with little room for context. It has one worked file, ten rules, and a table
from each refusal the kernel gives to what to write. The table was built from refusals actually
seen while writing these tasks. `skills/check_skill.py` has the kernel check its code, and CI
runs it.

Whether it helps is an open question, and `bench.py` can answer it on your machine:

```sh
python3 community/proofloop/bench.py run all --model qwen2.5-coder:7b --repeats 5 \
    --label qwen7b-full --out runs/full
python3 community/proofloop/bench.py run all --model qwen2.5-coder:7b --repeats 5 \
    --label qwen7b-short --skill community/proofloop/skills/antt-short.md --out runs/short
python3 community/proofloop/bench.py summarize runs/full runs/short --compare qwen7b-short qwen7b-full
```

`--label` is the name that summaries group by; each receipt keeps the model's own name beside it
as `served_as`. The summary warns that the two labels ran under different reference texts. Here
that is the point of the comparison.

## Comparing models honestly

- Fix the rounds, temperature and reference text before the run, and report all of them.
- Report every task, including the ones nobody solved.
- Run each model several times; one pass at temperature above zero is an anecdote.
- Publish the receipts, not a table.
