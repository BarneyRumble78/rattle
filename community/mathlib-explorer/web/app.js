// SPDX-License-Identifier: Apache-2.0
// Client-side search over data/names.tsv; statements are fetched from data/s/NNN.json on demand.
"use strict";

const MAX_RESULTS = 200;
const state = { rows: [], modules: [], meta: null, shards: new Map() };
const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  }
  for (const k of kids) if (k != null) e.append(k);
  return e;
}

// A declaration's statement is in shard (id modulo the shard count), as build.py writes it.
async function statementOf(id) {
  if (id === "") return null;
  const i = Number(id) % state.meta.shards;
  if (!state.shards.has(i)) {
    state.shards.set(i, fetch(`data/s/${String(i).padStart(3, "0")}.json`).then((r) => r.json()));
  }
  return (await state.shards.get(i))[id] || null;
}

function highlight(text, needle) {
  if (!needle) return document.createTextNode(text);
  const at = text.toLowerCase().indexOf(needle);
  if (at < 0) return document.createTextNode(text);
  const span = document.createElement("span");
  span.append(text.slice(0, at), el("mark", {}, text.slice(at, at + needle.length)), text.slice(at + needle.length));
  return span;
}

function score(row, q) {
  // lower is better: exact, last part exact, prefix of the last part, prefix, contains
  // A match on Lean's name ranks just above the same kind of match on this library's name only, so
  // Mathlib's add_comm comes before std's.
  const names = [[row.lean.toLowerCase(), 0], [row.here.toLowerCase(), 0.5]];
  let best = 99;
  for (const [n, after] of names) {
    if (!n) continue;
    const last = n.slice(Math.max(n.lastIndexOf("."), n.lastIndexOf("-")) + 1);
    if (n === q) best = Math.min(best, 0 + after);
    else if (last === q) best = Math.min(best, 1 + after);
    else if (last.startsWith(q)) best = Math.min(best, 2 + after);
    else if (n.startsWith(q)) best = Math.min(best, 3 + after);
    else if (n.includes(q)) best = Math.min(best, 4 + after);
  }
  // Lean's private helpers last
  return best < 99 && row.lean.startsWith("_private.") ? best + 10 : best;
}

function search() {
  const q = $("q").value.trim().toLowerCase();
  const m = $("m").value.trim().toLowerCase();
  const hash = new URLSearchParams();
  if (q) hash.set("q", $("q").value.trim());
  if (m) hash.set("m", $("m").value.trim());
  history.replaceState(null, "", hash.toString() ? "#" + hash.toString() : location.pathname);
  const list = $("results");
  list.replaceChildren();
  if (!q && !m) { $("status").textContent = `${state.rows.length.toLocaleString()} names indexed. Type to search.`; return; }
  const hits = [];
  for (const row of state.rows) {
    if (m && !state.modules[row.mod].toLowerCase().startsWith(m)) continue;
    const s = q ? score(row, q) : 5;
    if (s < 99) hits.push([s, row]);
  }
  hits.sort((a, b) => a[0] - b[0] || (a[1].lean || a[1].here).length - (b[1].lean || b[1].here).length);
  const shown = hits.slice(0, MAX_RESULTS);
  $("status").textContent = hits.length
    ? `${hits.length.toLocaleString()} match${hits.length === 1 ? "" : "es"}${hits.length > MAX_RESULTS ? `, the first ${MAX_RESULTS} shown` : ""}.`
    : "No match. Try the last part of the name alone, or Lean's spelling.";
  for (const [, row] of shown) list.append(item(row, q));
  if (shown.length === 1) list.querySelector(".row").click();
}

function item(row, q) {
  const detail = el("div", { class: "detail", hidden: "" });
  const title = row.lean || row.here;
  const button = el("button", { class: "row", "aria-expanded": "false", type: "button" },
    el("div", { class: "name" }, highlight(title, q)),
    row.lean && row.lean !== row.here ? el("div", { class: "alias" }, "here: ", highlight(row.here, q)) : null,
    el("div", { class: "mod" }, state.modules[row.mod]));
  button.addEventListener("click", async () => {
    const open = button.getAttribute("aria-expanded") === "true";
    button.setAttribute("aria-expanded", String(!open));
    detail.hidden = open;
    if (!open && !detail.dataset.loaded) {
      detail.dataset.loaded = "1";
      const use = `from ${state.modules[row.mod]} use ${row.imp || row.here}`;
      detail.append(el("div", { class: "label" }, "Import"),
        el("pre", {}, use),
        el("div", { class: "actions" }, el("button", { class: "copy", type: "button",
          onclick: (e) => { navigator.clipboard.writeText(use); e.target.textContent = "copied"; } }, "copy import")));
      const st = await statementOf(row.key);
      if (st) {
        const [file, line, text] = st;
        const link = state.meta.source_url ? el("a", { href: `${state.meta.source_url}/${file}#L${line}`, rel: "noopener" }, `${file}:${line}`) : document.createTextNode(`${file}:${line}`);
        detail.append(el("div", { class: "label" }, "Statement"), el("pre", {}, text), el("div", { class: "actions" }, link));
      } else {
        detail.append(el("p", { class: "mod" }, "No statement found: a constructor, a field, one of AnTT's primitives, or a name the finder cannot place."));
      }
    }
  });
  return el("li", {}, button, detail);
}

async function load() {
  const [meta, modules, names] = await Promise.all([
    fetch("data/meta.json").then((r) => r.json()),
    fetch("data/modules.json").then((r) => r.json()),
    fetch("data/names.tsv").then((r) => r.text()),
  ]);
  state.meta = meta; state.modules = modules;
  for (const line of names.split("\n")) {
    if (!line) continue;
    const [lean, here, mod, imp, decl] = line.split("\t");
    state.rows.push({ lean, here, mod: Number(mod), imp, key: decl ?? "" });
  }
  $("built").textContent = `Built ${meta.built_at} from commit ${meta.commit.slice(0, 12)}: ${meta.rows.toLocaleString()} names in ${meta.modules.toLocaleString()} modules, ${meta.with_statement.toLocaleString()} with a statement.`;
  const params = new URLSearchParams(location.hash.slice(1));
  if (params.get("q")) $("q").value = params.get("q");
  if (params.get("m")) $("m").value = params.get("m");
  let timer;
  const later = () => { clearTimeout(timer); timer = setTimeout(search, 120); };
  $("q").addEventListener("input", later);
  $("m").addEventListener("input", later);
  $("form").addEventListener("submit", (e) => { e.preventDefault(); search(); });
  search();
}

load().catch((e) => { $("status").textContent = "Could not load the index: " + e.message; });
