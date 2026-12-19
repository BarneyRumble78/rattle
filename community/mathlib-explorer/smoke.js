// SPDX-License-Identifier: Apache-2.0
// Loads a built explorer, searches known names and opens each: fails on a wrong answer or a page error.
//   node community/mathlib-explorer/smoke.js http://localhost:8766/
const { chromium } = require("playwright");

const CASES = [
  // query, a name that must be among the first results, the import line its detail must show
  ["Finset.card_union_le", "Finset.card_union_le", "from mathlib.Data.Finset.Card.Finset use card-union-le"],
  ["add_comm", "add_comm", "from mathlib.Algebra.Group.Semigroup use add_comm"],
];

(async () => {
  const url = process.argv[2] || "http://localhost:8766/";
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(url);
  await page.waitForFunction(() => document.getElementById("status").textContent.includes("indexed"), null, { timeout: 120000 });
  let bad = 0;
  for (const [q, name, use] of CASES) {
    await page.fill("#q", q);
    await page.waitForTimeout(500);
    const rows = await page.$$(".row");
    let found = null;
    for (const r of rows.slice(0, 5)) {
      if ((await r.$eval(".name", (e) => e.textContent)) === name) { found = r; break; }
    }
    if (!found) { console.log(`FAIL ${q}: ${name} not among the first results`); bad++; continue; }
    if ((await found.getAttribute("aria-expanded")) !== "true") await found.click();
    const li = await found.evaluateHandle((e) => e.parentElement);
    await page.waitForFunction((li) => li.querySelectorAll("pre").length >= 2, li, { timeout: 30000 });
    const text = await li.evaluate((e) => e.innerText);
    if (!text.includes(use)) { console.log(`FAIL ${q}: import line not shown:\n${text}`); bad++; continue; }
    console.log(`ok   ${q}`);
  }
  if (errors.length) { console.log("page errors: " + JSON.stringify(errors)); bad++; }
  await browser.close();
  process.exit(bad ? 1 : 0);
})();
