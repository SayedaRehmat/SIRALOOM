// The English and the Arabic text of a key must not be exchanged: seen on 23 December 2026 on three pages.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("English texts hold no Arabic and every key has both languages", () => {
  const seen = new Map();
  for (const line of readFileSync(new URL("./messages.ts", import.meta.url), "utf8").split("\n")) {
    const entry = /^ {4}"([^"]+)": (.*)$/.exec(line);
    if (entry) seen.set(entry[1], [...(seen.get(entry[1]) ?? []), entry[2]]);
  }
  assert.ok(seen.size > 1500);
  const arabic = /[\u0600-\u06ff]/;
  assert.deepEqual([...seen].filter(([, texts]) => arabic.test(texts[0])).map(([key]) => key), []);
  assert.deepEqual([...seen].filter(([, texts]) => texts.length !== 2).map(([key]) => key), []);
});
