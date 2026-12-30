import assert from "node:assert/strict";
import test from "node:test";
import { watchSlowRequests } from "./slow-requests.ts";

test("a long reading is announced once and taken back; other requests are left alone", async () => {
  let answer; const told = [];
  globalThis.window = { fetch: () => new Promise(r => { answer = r; }), setTimeout, clearTimeout };
  const stop = watchSlowRequests(slow => told.push(slow), 5);
  const reading = window.fetch("/api/v1/analyses/x/triage"); await new Promise(r => setTimeout(r, 20));
  assert.deepEqual(told, [true]); answer("rows"); assert.equal(await reading, "rows"); assert.deepEqual(told, [true, false]);
  const upload = window.fetch("/api/v1/artifacts", { method: "POST" }); await new Promise(r => setTimeout(r, 20)); answer(); await upload;
  assert.equal(told.length, 2); stop();
});
