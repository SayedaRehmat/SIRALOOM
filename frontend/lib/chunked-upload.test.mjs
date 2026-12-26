import assert from "node:assert/strict";
import { test } from "node:test";
import { CHUNKED_UPLOAD_THRESHOLD, uploadCaseFile } from "./chunked-upload.ts";

test("a file too large for one request opens a session with a JSON request and is sent in pieces", async () => {
  const store = new Map();
  globalThis.window = { localStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) } };
  const size = CHUNKED_UPLOAD_THRESHOLD + 5;
  const file = { name: "genome.vcf.gz", size, lastModified: 1, slice: (from, to) => ({ length: to - from }) };
  const calls = [];
  let offset = 0;
  const apiFetch = async (path, init = {}) => {
    calls.push([init.method ?? "GET", path, new Headers(init.headers).get("content-type")]);
    if (path.endsWith("/upload-sessions")) return { session_id: "s", chunk_bytes: 32 * 1024 * 1024 };
    if (init.method === "PUT") return { offset: (offset += init.body.length) };
    return { ok: true };
  };
  assert.deepEqual(await uploadCaseFile(apiFetch, "c", file, { genome_build: "GRCh38" }), { ok: true });
  assert.deepEqual(calls[0], ["POST", "/cases/c/upload-sessions", "application/json"]);   // without it the server answered 422
  assert.equal(offset, size);
  assert.equal(calls.filter(([method]) => method === "PUT").length, 3);
  assert.equal(calls.at(-1)[1], "/upload-sessions/s/complete");
  assert.equal(store.size, 0);
});
