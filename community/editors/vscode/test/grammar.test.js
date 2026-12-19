// SPDX-License-Identifier: Apache-2.0
// Tokenizes a sample with upstream's grammar through VS Code's own engine (vscode-textmate and
// oniguruma), and checks the scopes that the extension relies on.
"use strict";
const fs = require("fs");
const path = require("path");
const vsctm = require("vscode-textmate");
const oniguruma = require("vscode-oniguruma");

const wasm = fs.readFileSync(require.resolve("vscode-oniguruma/release/onig.wasm")).buffer;
const onig = oniguruma.loadWASM(wasm).then(() => ({
  createOnigScanner: (patterns) => new oniguruma.OnigScanner(patterns),
  createOnigString: (s) => new oniguruma.OnigString(s),
}));

const registry = new vsctm.Registry({
  onigLib: onig,
  loadGrammar: async (scope) => {
    if (scope !== "source.antt") return null;
    const file = path.join(__dirname, "..", "syntaxes", "antt.tmLanguage.json");
    return vsctm.parseRawGrammar(fs.readFileSync(file, "utf8"), file);
  },
});

const SAMPLE = [
  "from std.Path use refl, ◌≡◌",
  "-- a comment",
  "{- a block {- nested -} comment -}",
  "total : sum (7 ∷ 8 ∷ 9 ∷ []) ≡ 24",
  "unfolding sum",
  "total = refl",
  "todo a b p = rw p ?rest",
];

// [line, text of the token, a scope that it must have]
const EXPECT = [
  [0, "from", "keyword"],
  [0, "use", "keyword"],
  [1, "-- a comment", "comment.line"],
  [2, "-}", "comment.block"],
  [3, "24", "constant.numeric"],
  [4, "unfolding", "keyword"],
  [6, "?rest", ""],
];

(async () => {
  const grammar = await registry.loadGrammar("source.antt");
  let state = vsctm.INITIAL;
  const tokens = [];
  SAMPLE.forEach((line, i) => {
    const r = grammar.tokenizeLine(line, state);
    for (const t of r.tokens) tokens.push({ line: i, text: line.slice(t.startIndex, t.endIndex), scopes: t.scopes });
    state = r.ruleStack;
  });
  let bad = 0;
  for (const [line, text, scope] of EXPECT) {
    const hit = tokens.find((t) => t.line === line && t.text.includes(text) && t.scopes.some((s) => s.startsWith(scope)));
    if (!hit) {
      bad++;
      const seen = tokens.filter((t) => t.line === line).map((t) => `${JSON.stringify(t.text)} ${t.scopes.slice(1).join(" ")}`);
      console.log(`FAIL line ${line}: ${JSON.stringify(text)} has no scope ${scope}\n  ${seen.join("\n  ")}`);
    } else {
      console.log(`ok   line ${line}: ${JSON.stringify(text)} ${hit.scopes.slice(1).join(" ")}`);
    }
  }
  process.exit(bad ? 1 : 0);
})();
