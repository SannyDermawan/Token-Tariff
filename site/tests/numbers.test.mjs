// The page must show exactly what results/summary.json and verify.json say, and nothing when they are empty.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const read = (f) => (fs.existsSync(new URL(f, import.meta.url)) ? JSON.parse(fs.readFileSync(new URL(f, import.meta.url), "utf8")) : null);
const summary = read("../../results/summary.json"), verify = read("../../results/verify.json");
const vite = await createServer({ root: new URL("..", import.meta.url).pathname, server: { middlewareMode: true }, appType: "custom", logLevel: "error" });
const { After } = await vite.ssrLoadModule("/src/After.tsx");
const html = renderToStaticMarkup(createElement(After));
const part = (id) => html.split(`id="${id}"`)[1].split("<section")[0].replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
const n0 = (x) => Math.round(x).toLocaleString("en-US");
const pct = (x) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(Math.abs(x) >= 10 ? 0 : 1)}%`;
test.after(() => vite.close());

test("results section matches summary.json", () => {
  const text = part("results"), v1 = summary.versions.v1;
  if (!v1) {
    assert.match(text, /No bill yet/);
    assert.doesNotMatch(text, /%|×/);
    return;
  }
  assert.ok(text.includes(pct(v1.overall.tariff.tokens_pct)));
  for (const c of [v1.overall, ...Object.values(v1.by_model).filter(Boolean)]) for (const l of ["en", "id"]) {
    assert.ok(text.includes(n0(c[l].tokens_per_run)), `tokens per run ${l}`);
    assert.ok(text.includes(`${c[l].tool_failures} / ${c[l].tool_calls}`), `tool failures ${l}`);
    assert.ok(text.includes(`$${c[l].est_cost_usd_per_1000_runs.toFixed(2)}`), `cost ${l}`);
  }
  for (const l of ["en", "id"]) assert.ok(text.includes(`${v1.overall[l].silent_wrong} of ${v1.overall[l].wrong}`), `silent ${l}`);
  assert.equal(text.includes("Preliminary"), v1.overall.pairs < summary.tasks * summary.plan.models.length * summary.plan.repeats);
});

test("verification section matches verify.json", () => {
  const text = part("verify");
  if (!verify?.calls) return assert.match(text, /after the first real calls/);
  assert.ok(text.includes(`${n0(verify.exact)} of ${n0(verify.calls)} match`));
  for (const g of Object.values(verify.groups)) assert.ok(text.includes(`${g.exact} / ${g.calls}`));
  const lost = verify.differences.find((d) => d.field === "gen_ai.usage.total_tokens" && d.sentry === null);
  assert.equal(text.includes("blind spot"), !!lost);
  if (lost) assert.ok(text.includes(lost.mode) && text.includes(n0(lost.raw)));
});

test("the slip check section matches check.json", () => {
  const c = read("../../results/check/check.json"), text = part("check");
  assert.ok(text.includes(`${c.fresh.silent_caught} of ${c.fresh.silent_wrong} caught`));
  assert.ok(text.includes(`${c.fresh.false_alarms} false alarms in ${c.fresh.right}`));
  if (!c.waiting) for (const s of Object.values(c.recorded)) assert.ok(text.includes(`${s.silent_caught} of ${s.silent_wrong} caught, ${s.false_alarms} false alarms in ${s.right} right`));
  else assert.doesNotMatch(text, /Replayed over/); // never show a half-finished count
});

test("before and after shows what each run says, and a question mark until it ran", () => {
  const text = part("fix"), { v1, v2 } = summary.versions;
  assert.equal(text.includes("The second run is next"), !v2);
  if (!v1) return;
  for (const l of ["en", "id"]) assert.match(text, new RegExp(`Before\\s+${v1.overall[l].wrong}\\s+After\\s+${v2 ? v2.overall[l].wrong : "\\?"}`));
  if (v2) for (const v of [v1, v2]) for (const l of ["en", "id"]) assert.ok(text.includes(n0(v.overall[l].tokens_per_run)));
});

test("the page has no Indonesian text outside the screenshots", () => {
  const text = html.replace(/<[^>]+>/g, " ");
  assert.doesNotMatch(text, /\b(saya|berapa|tidak|dengan|untuk|yang|salah|benar|gosok|struk)\b/i);
});

test("the fix section also shows what got worse: the language of the replies and the tokens", () => {
  const text = part("fix"), m = summary.matched;
  if (!m) return assert.doesNotMatch(text, /answered in Indonesian/);
  const { runs, slips: [a, b] } = m.en;
  assert.ok(text.includes(`${a} of ${runs}`) && text.includes(`${b} of ${runs}`));
  const [ta, tb] = m.all.tokens_per_run;
  assert.ok(text.includes(n0(ta)) && text.includes(n0(tb)));
  assert.equal(/got\s+worse/.test(text), b > a || tb > ta);
});
