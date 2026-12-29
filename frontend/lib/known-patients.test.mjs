import assert from "node:assert/strict";
import test from "node:test";
import { confidence, readKnown } from "./known-patients.ts";

test("known answers: titles are skipped, a protein change with a comma-free line is kept, wrong lines are named", () => {
  assert.deepEqual(readKnown("Case;Variant;Expected class\nA-1;ASXL1 c.1210C>T;P\r\n\nA-2;;NEGATIVE"), { rows: [
    { case: "A-1", variant: "ASXL1 c.1210C>T", expected: "P" }, { case: "A-2", variant: "", expected: "NEGATIVE" }], wrong: [] });
  assert.deepEqual(readKnown("A-1,20-1-C-T,LP\nA-2;P").wrong, [2]);
});

test("a perfect small series still has a wide interval", () => {
  const [low, high] = confidence(20, 20);
  assert.ok(low > 83 && low < 84.5 && high > 99.99);
});
