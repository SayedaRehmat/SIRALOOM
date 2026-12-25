/** Sample names of a VCF chosen in the browser, read from its header only; nothing is sent anywhere. */
const LIMIT = 16 * 1024 * 1024;

async function inflate(blob) {
  const reader = blob.stream().pipeThrough(new DecompressionStream("gzip")).getReader();
  const parts = [];
  try {
    for (;;) { const { done, value } = await reader.read(); if (done) break; parts.push(value); }
  } catch { /* a cut-off end or a second gzip member: what was read so far still holds the header */ }
  return new Uint8Array(await new Blob(parts).arrayBuffer());
}

function names(text) {
  const start = text.startsWith("#CHROM") ? 0 : text.indexOf("\n#CHROM") + 1;
  if (start === 0 && !text.startsWith("#CHROM")) return null;
  const end = text.indexOf("\n", start);
  return end < 0 ? null : text.slice(start, end).replace(/\r$/, "").split("\t").slice(9);
}

export async function vcfSampleNames(file) {
  const head = new Uint8Array(await file.slice(0, 18).arrayBuffer());
  const decode = bytes => new TextDecoder().decode(bytes);
  if (head[0] !== 0x1f || head[1] !== 0x8b) return names(decode(await file.slice(0, LIMIT).arrayBuffer())) ?? [];
  const bgzf = (head[3] & 4) && head[12] === 66 && head[13] === 67;
  if (!bgzf) return names(decode(await inflate(file.slice(0, LIMIT)))) ?? [];
  let text = "";
  for (let at = 0; at < Math.min(file.size, LIMIT);) {
    const h = new Uint8Array(await file.slice(at, at + 18).arrayBuffer());
    if (h.length < 18) break;
    const size = h[16] + h[17] * 256 + 1;
    text += decode(await inflate(file.slice(at, at + size)));
    const found = names(text);
    if (found) return found;
    at += size;
  }
  return [];
}
