import { refusalText } from "./server-text";
import { getAccessToken } from "./auth-client";
import { API_BASE } from "./api-base";

/** Saves a stored file under the given name; throws when the server refuses. */
export async function downloadArtifact(artifactId: string, filename: string): Promise<void> {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}/artifacts/${artifactId}/download`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!response.ok) throw new Error(refusalText(await response.json().catch(() => null), response.status));
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url; link.download = filename; link.click();
  URL.revokeObjectURL(url);
}
