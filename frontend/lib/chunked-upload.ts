// Upload a VCF or index to a case. Small files go in one request; large files (genomes, gVCFs)
// go in resumable chunks: after a dropped connection or a page reload the upload continues
// from the offset the server has, instead of starting again.

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;

export const CHUNKED_UPLOAD_THRESHOLD = 64 * 1024 * 1024;
const SESSION_PREFIX = "siraloom.upload-session.v1.";
const MAX_RETRIES = 8;

export type UploadProgress = (sentBytes: number, totalBytes: number) => void;

async function sessionKey(caseId: string, file: File): Promise<string> {
  const descriptor = JSON.stringify({ caseId, name: file.name, size: file.size, lastModified: file.lastModified });
  const bytes = new TextEncoder().encode(descriptor);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return SESSION_PREFIX + Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export async function uploadCaseFile(
  apiFetch: ApiFetch,
  caseId: string,
  file: File,
  fields: Record<string, string>,
  headers: Record<string, string> = {},
  onProgress?: UploadProgress,
): Promise<any> {
  if (file.size <= CHUNKED_UPLOAD_THRESHOLD) {
    const form = new FormData();
    form.append("file", file, file.name);
    for (const [name, value] of Object.entries(fields)) if (value) form.append(name, value);
    const result = await apiFetch(`/cases/${caseId}/artifacts`, { method: "POST", headers, body: form });
    onProgress?.(file.size, file.size);
    return result;
  }

  const key = await sessionKey(caseId, file);
  let sessionId = window.localStorage.getItem(key);
  let offset = 0;
  let chunkBytes = 32 * 1024 * 1024;
  if (sessionId) {
    try {
      const existing = await apiFetch(`/upload-sessions/${sessionId}`);
      offset = Number(existing.offset) || 0;
      chunkBytes = Number(existing.chunk_bytes) || chunkBytes;
    } catch {
      sessionId = null;
    }
  }
  if (!sessionId) {
    const created = await apiFetch(`/cases/${caseId}/upload-sessions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: file.name, size_bytes: file.size }),
    });
    sessionId = String(created.session_id);
    chunkBytes = Number(created.chunk_bytes) || chunkBytes;
    window.localStorage.setItem(key, sessionId);
  }

  let failures = 0;
  while (offset < file.size) {
    onProgress?.(offset, file.size);
    try {
      const sent = await apiFetch(`/upload-sessions/${sessionId}?offset=${offset}`, {
        method: "PUT",
        headers: { "Content-Type": "application/octet-stream" },
        body: file.slice(offset, Math.min(offset + chunkBytes, file.size)),
      });
      offset = Number(sent.offset);
      failures = 0;
    } catch (error) {
      failures += 1;
      if (failures > MAX_RETRIES) throw error;
      await wait(Math.min(30_000, 1000 * 2 ** failures));
      // Resume from what the server actually holds (a chunk may have landed before the error).
      const current = await apiFetch(`/upload-sessions/${sessionId}`).catch(() => null);
      if (current) offset = Number(current.offset) || 0;
    }
  }
  onProgress?.(file.size, file.size);
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) if (value) form.append(name, value);
  const result = await apiFetch(`/upload-sessions/${sessionId}/complete`, { method: "POST", headers, body: form });
  window.localStorage.removeItem(key);
  return result;
}
