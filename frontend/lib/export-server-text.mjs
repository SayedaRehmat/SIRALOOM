// The PDF report is made by the server, in Python. It uses the same Arabic sentences and words as the screens:
//   cd frontend && node --experimental-strip-types lib/export-server-text.mjs
// server-text.test.mjs fails when the exported file is older than the rules.
import { readFileSync, writeFileSync } from "node:fs";
import { SERVER_TEXT_RULES } from "./server-text-rules.mjs";
import { ENUM_AR } from "./enum-labels.ts";

const TARGET = new URL("../../backend/app/reporting/server_text_ar.json", import.meta.url);
const current = JSON.stringify({ rules: SERVER_TEXT_RULES.map(([p, ar]) => [p.source, ar]), words: ENUM_AR }, null, 1) + "\n";
if (process.argv.includes("--check")) process.exit(readFileSync(TARGET, "utf8") === current ? 0 : 1);
writeFileSync(TARGET, current);
