import assert from "node:assert/strict";
import { gzipSync } from "node:zlib";
import test from "node:test";
import { vcfSampleNames } from "./vcf-header.mjs";

const vcf = "##fileformat=VCFv4.2\n##x=" + "y".repeat(5000) + "\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tP-1\tmother\nchr1\t1\n";
function bgzfBlock(text) {
  const gz = gzipSync(Buffer.from(text));
  const body = gz.subarray(10);
  const size = body.length + 18;
  return Buffer.concat([Buffer.from([31, 139, 8, 4, 0, 0, 0, 0, 0, 255, 6, 0, 66, 67, 2, 0, (size - 1) & 255, (size - 1) >> 8]), body]);
}

test("sample names are read from plain, gzip and block-gzip files", async () => {
  assert.deepEqual(await vcfSampleNames(new Blob([vcf])), ["P-1", "mother"]);
  assert.deepEqual(await vcfSampleNames(new Blob([gzipSync(vcf)])), ["P-1", "mother"]);
  assert.deepEqual(await vcfSampleNames(new Blob([bgzfBlock(vcf.slice(0, 3000)), bgzfBlock(vcf.slice(3000))])), ["P-1", "mother"]);
});

test("a file without a header gives no names", async () => {
  assert.deepEqual(await vcfSampleNames(new Blob(["hello"])), []);
});
