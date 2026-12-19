# Every example program's claim

[`CLAIMS.md`](CLAIMS.md) puts the claim of each of upstream's 134 example and test programs on one
page. A program's claim is its `main`'s contract, together with the crate's marks such as
`#![total]` and `#![never_panics]`. Each entry has:

- what upstream's `tests/programs/README.md` says the program shows, and what must not prove;
- `main`'s signature and clauses, as written;
- the `specs.` names those clauses use, with a link to the crate's `specs/` folder, where the
  meaning is;
- any [contractlint](../contractlint/README.md) warning on those clauses (none at present).

```sh
python3 community/claims/build.py            # regenerate
python3 community/claims/build.py --check    # CI: fail if CLAIMS.md is out of date
```

Read a clause together with its specs. `ensures { specs.Exits result (specs.all_calls io.log) }`
says nothing on its own; `specs/` says what `Exits` asks.
