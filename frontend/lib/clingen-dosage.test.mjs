import assert from "node:assert/strict";
import test from "node:test";
import { clinGenLofGenes } from "./clingen-dosage.mjs";

const FILE = ["#ClinGen Gene Curation Results", "#24 Dec,2026", "#Gene Symbol\tGene ID\tHaploinsufficiency Score\tDate Last Evaluated",
  "CDH1\t999\t3\t2020-01-01", "PAH\t5053\t30\t2019-01-01", "TTT\t1\t0\t", "XXX\t2\tNot yet evaluated\t"].join("\n");

test("only genes with sufficient evidence, recessive ones when asked", () => {
  assert.deepEqual(clinGenLofGenes(FILE).map((g) => g.gene), ["CDH1"]);
  assert.deepEqual(clinGenLofGenes(FILE, { recessive: true }).map((g) => g.gene), ["CDH1", "PAH"]);
  const [cdh1] = clinGenLofGenes(FILE);
  assert.match(cdh1.basis, /score 3 .*2020-01-01, file of 24 Dec,2026/);
  assert.ok(cdh1.reference.startsWith("https://"));
});
test("another file is not taken for it", () => assert.equal(clinGenLofGenes('{"genes": []}'), null));
