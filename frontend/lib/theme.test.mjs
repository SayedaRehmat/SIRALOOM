import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";

const FOLDERS = ["app", "components"];
const files = FOLDERS.flatMap(f => readdirSync(new URL(`../${f}/`, import.meta.url)).filter(n => n.endsWith(".css")).map(n => `${f}/${n}`));
const css = files.map(f => [f, readFileSync(new URL(`../${f}`, import.meta.url), "utf8")]);

function hue([r, g, b]) {
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  if (d < 18) return null;   // grey, black, white
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
}

test("no blue, violet or bright green outside the palette", () => {
  const strange = [];
  for (const [file, text] of css) {
    for (const [found, hex] of text.matchAll(/#([0-9a-fA-F]{3,8})\b/g)) {
      const six = hex.length < 6 ? [...hex.slice(0, 3)].map(c => c + c).join("") : hex.slice(0, 6);
      const h = hue([0, 2, 4].map(i => parseInt(six.slice(i, i + 2), 16)));
      if (h !== null && h > 125 && h < 345) strange.push(`${file} ${found}`);
    }
    for (const [found, rgb] of text.matchAll(/rgba?\(([^)]+)\)/g)) {
      const h = hue(rgb.split(",").slice(0, 3).map(Number));
      if (h !== null && h > 125 && h < 345) strange.push(`${file} ${found}`);
    }
  }
  assert.deepEqual(strange, []);
});

test("every color name without a second choice is defined", () => {
  const all = css.map(([, text]) => text).join("\n");
  const defined = new Set([...all.matchAll(/(--[a-z0-9-]+)\s*:/g)].map(m => m[1]));
  const missing = [...all.matchAll(/var\((--[a-z0-9-]+)\)/g)].map(m => m[1]).filter(n => !defined.has(n));
  assert.deepEqual([...new Set(missing)], []);
});
