import assert from "node:assert/strict";
import test from "node:test";
import { analysisOfCase, inputFile, isWorkspaceAnalysisReady, isWorkspaceCaseReady, rememberCase, syncWorkspaceContext, workspaceIdentityKey } from "./workspace-context.mjs";

test("case workspace is hidden until the selected case has loaded", () => {
  assert.equal(isWorkspaceCaseReady("case-b", "case-a"), false);
  assert.equal(isWorkspaceCaseReady("case-b", null), false);
  assert.equal(isWorkspaceCaseReady("case-b", "case-b"), true);
  assert.equal(isWorkspaceCaseReady("", null), true);
});

test("analysis results are hidden until the selected analysis has loaded", () => {
  assert.equal(isWorkspaceAnalysisReady("analysis-b", "analysis-a"), false);
  assert.equal(isWorkspaceAnalysisReady("analysis-b", null), false);
  assert.equal(isWorkspaceAnalysisReady("analysis-b", "analysis-b"), true);
  assert.equal(isWorkspaceAnalysisReady("", "analysis-a"), false);
});

test("workspace component identity changes across Firebase accounts and signout", () => {
  assert.equal(workspaceIdentityKey("user-a"), "user:user-a");
  assert.notEqual(workspaceIdentityKey("user-a"), workspaceIdentityKey("user-b"));
  assert.notEqual(workspaceIdentityKey("user-a"), workspaceIdentityKey(null));
  assert.equal(workspaceIdentityKey("  "), "signed-out");
});

function createStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
    snapshot: () => Object.fromEntries(values),
  };
}

test("preserves selected case context for the same identity", () => {
  const storage = createStorage({
    "siraloom.auth_uid": "user-a",
    "siraloom.case_id": "case-a",
    "siraloom.case_identifier": "LAB-1",
    "siraloom.analysis_id": "analysis-a",
  });

  syncWorkspaceContext(storage, "user-a");

  assert.equal(storage.getItem("siraloom.case_id"), "case-a");
  assert.equal(storage.getItem("siraloom.analysis_id"), "analysis-a");
});

test("clears selected case context when the Firebase identity changes", () => {
  const storage = createStorage({
    "siraloom.auth_uid": "user-a",
    "siraloom.case_id": "case-a",
    "siraloom.case_identifier": "LAB-1",
    "siraloom.analysis_id": "analysis-a",
  });

  syncWorkspaceContext(storage, "user-b");

  assert.equal(storage.getItem("siraloom.case_id"), null);
  assert.equal(storage.getItem("siraloom.case_identifier"), null);
  assert.equal(storage.getItem("siraloom.analysis_id"), null);
  assert.equal(storage.getItem("siraloom.auth_uid"), "user-b");
});

test("clears selected case context on signout", () => {
  const storage = createStorage({
    "siraloom.auth_uid": "user-a",
    "siraloom.case_id": "case-a",
    "siraloom.analysis_id": "analysis-a",
  });

  syncWorkspaceContext(storage, null);

  assert.equal(storage.getItem("siraloom.case_id"), null);
  assert.equal(storage.getItem("siraloom.analysis_id"), null);
  assert.equal(storage.getItem("siraloom.auth_uid"), null);
});

test("storage errors do not escape into the authentication callback", () => {
  const storage = {
    getItem() { throw new Error("storage unavailable"); },
    setItem() { throw new Error("storage unavailable"); },
    removeItem() { throw new Error("storage unavailable"); },
  };

  assert.doesNotThrow(() => syncWorkspaceContext(storage, "user-a"));
});

const memory = (start = {}) => { const m = new Map(Object.entries(start)); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v), removeItem: (k) => m.delete(k), all: () => Object.fromEntries(m) }; };

test("opening another case forgets the analysis of the patient before", () => {
  const storage = memory({ "siraloom.case_id": "A", "siraloom.case_identifier": "Patient A", "siraloom.analysis_id": "a1" });
  rememberCase(storage, "B");
  assert.deepEqual(storage.all(), { "siraloom.case_id": "B" });
  rememberCase(storage, "B", "Patient B", "b1");
  rememberCase(storage, "B", "Patient B");
  assert.equal(storage.getItem("siraloom.analysis_id"), "b1");
});

test("the analysis shown always belongs to the open case", () => {
  const storage = memory({ "siraloom.analysis_id": "a1" });
  assert.equal(analysisOfCase(storage, { analyses: [] }), "");
  assert.equal(storage.getItem("siraloom.analysis_id"), null);
  storage.setItem("siraloom.analysis_id", "a1");
  assert.equal(analysisOfCase(storage, { analyses: [{ analysis_id: "b2" }, { analysis_id: "b1" }] }), "b2");
  storage.setItem("siraloom.analysis_id", "b1");
  assert.equal(analysisOfCase(storage, { analyses: [{ analysis_id: "b2" }, { analysis_id: "b1" }] }), "b1");
});

test("the file just added is waited for, and files of two people are not chosen between", () => {
  const file = (artifact_id, validation_status = "VALID", specimen_id = "kid") => ({ artifact_id, artifact_type: "VCF", validation_status, workflow_eligibility: validation_status === "VALID" ? "SAMPLE_LEVEL" : "PENDING_VALIDATION", specimen_id });
  assert.equal(inputFile([file("old")], "", ""), "old");
  assert.equal(inputFile([file("new", "PENDING"), file("old")], "old", "new"), "");
  assert.equal(inputFile([file("new"), file("old")], "", "new"), "new");
  assert.equal(inputFile([file("new", "INVALID"), file("old")], "", "new"), "");
  assert.equal(inputFile([file("m", "VALID", "mum"), file("k")], "", ""), "");
  assert.equal(inputFile([file("m", "VALID", "mum"), file("k")], "k", ""), "k");
});
