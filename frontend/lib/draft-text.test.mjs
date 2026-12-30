import assert from "node:assert/strict";
import test from "node:test";
import { criteriaNotCounted, draftText } from "./draft-text.ts";
import { messages } from "./messages.ts";

const facts = { gene: "ASXL1", coding_change: "c.1210C>T", protein_change: "p.Arg404Ter", copies: 1, effect: "stop_gained", frequency: 0.0000261,
  clinvar: { class: "Pathogenic", review_status: "practice guideline" }, origin: "DE_NOVO_CANDIDATE", parents_confirmed: true, scores: { SpliceAI: 0.02 },
  diseases: [{ name: "Bohring-Opitz syndrome", class: "Definitive" }], findings: { disease: "Bohring-Opitz syndrome", fits: ["Seizure"], total: 4 },
  criteria: [{ criterion: "PVS1", strength: "VERY_STRONG" }], class: "LIKELY_PATHOGENIC" };

for (const language of ["en", "ar"]) test(`every fact becomes a sentence (${language})`, () => {
  const text = draftText(facts, key => messages[language][key], x => x, x => x);
  for (const part of ["ASXL1 c.1210C>T (p.Arg404Ter)", "2.6e-5", "Pathogenic", "SpliceAI 0.02", "Bohring-Opitz syndrome", "PVS1 (VERY_STRONG)", "LIKELY_PATHOGENIC"]) assert.ok(text.includes(part), part);
  assert.doesNotMatch(text, /[{}]|undefined|null/);
});

test("what is not known is not written", () => {
  assert.equal(draftText({ gene: "G", coding_change: "c.1A>C" }, key => messages.en[key], x => x, x => x), "The variant G c.1A>C was found.");
  assert.match(draftText({ gene: "G", population_status: "NOT_FOUND" }, key => messages.en[key], x => x, x => x), /not listed in gnomAD/);
  const en = facts => draftText(facts, key => messages.en[key], x => x, x => x);
  assert.match(en({ gene: "G", population_status: "SOURCE_QC_FAILED" }), /warns/);
  assert.match(en({ gene: "G", population_status: "NOT_COVERED" }), /did not read/);
  assert.match(en({ gene: "G", copies: null, unclear: true }), /not clear/);
  assert.match(en({ gene: "G", frequency: 0.01, frequency_of_all: true }), /frequency in gnomAD is 0.01/);
});

test("criteria in the printed text that do not count are named", () => {
  assert.deepEqual(criteriaNotCounted("ACMG/AMP criteria: PM2 (Supporting), PM6 (Supporting), PS2 (Moderate). PM6 again.", ["PM2", "PS2"]), ["PM6"]);
  assert.deepEqual(criteriaNotCounted("No codes here", []), []);
});
