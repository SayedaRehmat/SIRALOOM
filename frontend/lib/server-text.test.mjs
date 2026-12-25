import assert from "node:assert/strict";
import test from "node:test";
import { SERVER_TEXT_RULES, translateWith } from "./server-text-rules.mjs";

const ar = (text) => translateWith(SERVER_TEXT_RULES, text, (code) => (code === "Moderate" ? "متوسط" : code));

test("translates an automatic reason and keeps its numbers and names", () => {
  assert.equal(ar("BP4_Moderate: calibrated predictor REVEL score 0.013 lies in the configured interval."),
    "BP4 (متوسط): درجة المتنبئ المعاير REVEL هي 0.013 وتقع ضمن المجال المحدد.");
  assert.match(ar("PVS1 not met: missense_variant is not a predicted null variant (nonsense), so the ClinGen SVI PVS1 decision tree does not apply."), /missense_variant/);
});

test("translates a reason inside a reason", () => {
  assert.doesNotMatch(ar("Required criterion configuration is unavailable: BS1 requires minimum_allele_frequency and positive minimum_allele_number"), /requires/);
});

test("keeps a sentence without a rule as it is", () => {
  assert.equal(ar("A reviewer wrote this."), "A reviewer wrote this.");
});

test("every rule uses only parts its pattern has", () => {
  for (const [pattern, arabic] of SERVER_TEXT_RULES) {
    const groups = new RegExp(`${pattern.source}|`).exec("").length - 1;
    for (const [, a, b] of arabic.matchAll(/\$(\d)|\{(\d)\}/g)) assert.ok(Number(a ?? b) <= groups, `${pattern}`);
  }
});

test("the printed report uses these same sentences and words", async () => {
  const { spawnSync } = await import("node:child_process");
  const script = new URL("./export-server-text.mjs", import.meta.url).pathname;
  const run = spawnSync(process.execPath, ["--experimental-strip-types", script, "--check"]);
  assert.equal(run.status, 0, "run: node --experimental-strip-types lib/export-server-text.mjs");
});

test("texts stored in the old spelling are shown like the new ones", async () => {
  const { oneSpelling } = await import("./server-text-rules.mjs");
  assert.equal(oneSpelling("Cancelled: 3 analyses analysed; licences, prioritisation, CANCELLED"), "Canceled: 3 analyses analyzed; licenses, prioritization, CANCELLED");
});
