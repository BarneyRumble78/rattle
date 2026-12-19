// SPDX-License-Identifier: Apache-2.0
// The grammar is upstream's (antt/editors/antt.tmLanguage.json, generated from AnTT's word lists):
// copy it in at packaging time rather than keep a second copy in the tree.
"use strict";
const fs = require("fs");
const path = require("path");

const from = path.resolve(__dirname, "../../../../antt/editors/antt.tmLanguage.json");
const to = path.resolve(__dirname, "../syntaxes/antt.tmLanguage.json");
fs.mkdirSync(path.dirname(to), { recursive: true });
fs.copyFileSync(from, to);
console.log(`grammar: ${path.relative(process.cwd(), from)} -> ${path.relative(process.cwd(), to)}`);
