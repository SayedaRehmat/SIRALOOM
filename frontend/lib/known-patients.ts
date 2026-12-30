export type KnownRow = { case: string; variant: string; expected: string };

/** Lines "case; variant; expected class", separated by semicolon, tab or comma. A first line with titles is left out. */
export function readKnown(text: string): { rows: KnownRow[]; wrong: number[] } {
  const rows: KnownRow[] = [], wrong: number[] = [];
  text.replace(/^\ufeff/, "").split(/\r?\n/).forEach((line, i) => {
    if (!line.trim()) return;
    const mark = line.includes(";") ? ";" : line.includes("\t") ? "\t" : ",";
    const cells = line.split(mark).map(c => c.trim().replace(/^"(.*)"$/, "$1"));
    if (i === 0 && /^(case|patient|sample)/i.test(cells[0]) && /class|expected|answer|result/i.test(cells[cells.length - 1])) return;
    if (cells.length !== 3 || !cells[0] || !cells[2]) wrong.push(i + 1);
    else rows.push({ case: cells[0], variant: cells[1], expected: cells[2] });
  });
  return { rows, wrong };
}

/** 95% confidence interval of a share, in percent (Wilson). */
export function confidence(n: number, of: number): [number, number] {
  const z = 1.959964, p = n / of, d = 1 + z * z / of, middle = (p + z * z / (2 * of)) / d, half = z * Math.sqrt(p * (1 - p) / of + z * z / (4 * of * of)) / d;
  return [100 * Math.max(0, middle - half), 100 * Math.min(1, middle + half)];
}
