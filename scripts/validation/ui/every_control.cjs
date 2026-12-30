// Every control of one page: use it from a fresh page and record what happened. Dead = nothing at all happened. Unseen = a button after which the visible part of the page is the same as before.
//   BASE=http://localhost:3000 USER_EMAIL=.. USER_PASSWORD=.. OUT=dir [LANGUAGE=ar] [FROM=0 TO=20] [ANALYSIS=id] [PICK=selector] \
//     node every_control.cjs /app/settings            (a main page)
//     node every_control.cjs /app/cases/<id> 7        (tab number 7 of a case)
// It really clicks: use a test laboratory, never a laboratory with patients. Split long pages with FROM/TO and run in parallel.
const { chromium } = require("playwright"); const fs = require("fs");
const BASE = process.env.BASE || "http://localhost:3000"; const OUT = process.env.OUT || "every-control";
const [,, path, caseTab] = process.argv; const who = process.env.USER_EMAIL.split("@")[0];
async function session() {
  const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 1440, height: 1000 } });
  await ctx.addCookies([{ name: "siraloom.language", value: process.env.LANGUAGE || "en", url: BASE }]);
  const p = await ctx.newPage(); const errors = [];
  p.on("pageerror", e => errors.push("PAGEERROR " + e.message.slice(0, 200)));
  p.on("dialog", d => d.accept("SOP-LAB-001 reviewed"));
  await p.goto(BASE + "/login"); await p.locator("input[type=email]").fill(process.env.USER_EMAIL);
  await p.locator("input[type=password]").fill(process.env.USER_PASSWORD);
  await p.locator("form button").last().click(); await p.waitForURL(/\/app/, { timeout: 30000 });
  return { b, p, errors };
}
const SEL = "main button, main select, main input, main textarea, main a[href], main summary, main [role=button], main [role=tab], .case-bar button, .case-bar select, .case-tabs a";
(async () => {
  const s = await session(); const p = s.p; const out = [];
  let req = [], bad = [], dl = 0, dlg = [];
  p.on("request", r => { if (/api\/v1/.test(r.url())) req.push(r.method() + " " + r.url().replace(/^.*api\/v1/, "").replace(/[0-9a-f-]{36}/g, "ID").slice(0, 90)); });
  p.on("response", r => { if (r.status() >= 400) bad.push(`${r.status()} ${r.request().method()} ${r.url().replace(/^.*api\/v1/, "").replace(/[0-9a-f-]{36}/g, "ID").slice(0, 110)}`); });
  p.on("download", () => { dl++; }); p.on("dialog", d => dlg.push(d.message().slice(0, 80))); p.on("popup", x => { dl++; x.close().catch(() => {}); });
  let pend = 0; const api = r => /api\/v1/.test(r.url()); p.on("request", r => { if (api(r)) pend++; }); p.on("requestfinished", r => { if (api(r)) pend--; }); p.on("requestfailed", r => { if (api(r)) pend--; });
  const settle = async (ms = 900) => { await p.waitForTimeout(ms); let quiet = 0; for (let i = 0; i < 60 && quiet < 2; i++) { quiet = pend <= 0 ? quiet + 1 : 0; await p.waitForTimeout(150); } };
  // ANALYSIS (and CASE for the /app/review, /app/pedigree and /app/triage pages) are chosen before the page is read.
  const choose = () => p.evaluate(([a, c]) => { if (a) localStorage.setItem("siraloom.analysis_id", a); if (c) localStorage.setItem("siraloom.case_id", c); }, [process.env.ANALYSIS, process.env.CASE]);
  const open = async () => { pend = 0; await choose(); if (path.includes("#")) await p.goto("about:blank"); await p.goto(BASE + path); await settle(1200); await choose();
    if (caseTab) { await p.locator(".case-tabs a").nth(+caseTab).click(); pend = 0; await settle(1200); }
    if (process.env.PICK) { await p.locator(process.env.PICK).first().click({ timeout: 5000 }); await settle(900); }
    for (let r = 0; r < 4; r++) { const n = await p.evaluate(() => { const d = [...document.querySelectorAll("main details:not([open])")]; d.forEach(x => { x.removeAttribute("name"); x.open = true; }); return d.length; }); if (!n) break; await settle(400); } };
  await open(); const total = await p.locator(SEL).count(); const from = +(process.env.FROM || 0), to = Math.min(total, +(process.env.TO || 90));
  const seen = {}; fs.mkdirSync(OUT, { recursive: true }); const save = () => fs.writeFileSync(`${OUT}/partial_${process.pid}.json`, JSON.stringify(out));
  for (let i = from; i < to; i++) {
    const c = p.locator(SEL).nth(i);
    const d = await c.evaluate(e => ({ tag: e.tagName, type: e.type || "", dis: !!e.disabled, vis: !!(e.offsetWidth || e.offsetHeight), ro: !!e.readOnly, href: e.getAttribute("href"),
      name: (e.getAttribute("aria-label") || e.innerText || e.closest("label")?.innerText || e.placeholder || e.title || "").replace(/\s+/g, " ").trim().slice(0, 60), title: e.title || "", inRow: !!e.closest("tbody tr"), cls: e.className?.toString?.().slice(0, 30) })).catch(() => null);
    if (!d || !d.vis) continue;
    const key = d.tag + d.type + (d.inRow ? "row" : d.name); if (d.inRow) { seen[key] = (seen[key] || 0) + 1; if (seen[key] > 4) continue; } else if (seen[key]) continue; else seen[key] = 1;
    if (d.cls.includes("compact-select") && d.inRow && /settings/.test(path)) { out.push({ ...d, result: "tested separately" }); continue; }
    if (d.dis) { out.push({ ...d, result: "disabled" }); continue; }
    if (d.tag === "A" && !/^#/.test(d.href || "") && !caseTab && !d.inRow) { out.push({ ...d, result: "link" }); }
    req = []; bad = []; dl = 0; dlg = []; const e0 = s.errors.length, url = p.url(); if (d.tag === "BUTTON") await c.scrollIntoViewIfNeeded({ timeout: 1500 }).catch(() => {}); const before = await p.locator("body").innerHTML(), seen0 = d.tag === "BUTTON" ? (await p.screenshot()).toString("base64") : ""; let val = ""; let fail = "";
    try {
      if (d.tag === "SELECT") { const o = await c.evaluate(e => [...e.options].filter(x => !x.disabled && x.value !== e.value).map(x => x.value)); if (!o.length) { out.push({ ...d, result: "one option only" }); continue; } await c.selectOption(o[0], { timeout: 2000 }); val = await c.inputValue({ timeout: 1000 }).catch(() => o[0]); if (val !== o[0] && !bad.length) fail = "value did not stay"; }
      else if (d.tag === "TEXTAREA" || (d.tag === "INPUT" && !/checkbox|radio|file|submit|button|range/.test(d.type))) { const v = d.type === "number" ? "5" : d.type === "date" ? "2020-02-03" : d.type === "email" ? "a@b.example" : d.type === "datetime-local" ? "2020-02-03T10:00" : "BRCA1"; await c.fill(v, { timeout: 2000 }); await p.waitForTimeout(200); val = await c.inputValue({ timeout: 1000 }).catch(() => ""); if (!val) fail = "value did not stay"; }
      else if (d.type === "file") { out.push({ ...d, result: "file input" }); continue; }
      else if (/checkbox|radio/.test(d.type)) { const was = await c.isChecked(); await c.click({ timeout: 2000 }); await p.waitForTimeout(300); if (d.type === "checkbox" && (await c.isChecked({ timeout: 800 }).catch(() => !was)) === was) fail = "did not change"; val = "toggled"; }
      else await c.click({ timeout: 2500 });
    } catch (e) { fail = e.message.split("\n")[0].slice(0, 120); }
    await settle(500); const after = await p.locator("body").innerHTML().catch(() => "");
    const unseen = d.tag === "BUTTON" && !fail && p.url() === url && !dl && !dlg.length && (await p.screenshot()).toString("base64") === seen0;
    const msg = (await p.locator("main .notice, main [role=status], main [role=alert], main .error, main .form-error").allInnerTexts().catch(() => [])).join(" | ").replace(/\s+/g, " ").slice(0, 160);
    const effect = [p.url() !== url && "page " + p.url().replace(BASE, "").replace(/[0-9a-f-]{36}/g, "ID"), req.length && [...new Set(req)].slice(0, 3).join(", "), dl && "file/new window", dlg.length && "asks: " + dlg[0], after !== before && "screen", val && "value " + val.slice(0, 20)].filter(Boolean);
    const valid = await c.evaluate(e => e.form && !e.form.checkValidity() ? "required field empty" : "").catch(() => "");
    out.push({ ...d, result: fail ? "FAIL " + fail : unseen ? "UNSEEN" : effect.length ? "ok" : valid ? "asks " + valid : "DEAD", effect: effect.join("; "), bad: [...new Set(bad)].join("; "), errors: s.errors.slice(e0).filter(x => /PAGEERROR/.test(x)).join("; "), msg });
    save(); if (p.url() !== url || after !== before || req.length) await open();
  }
  const name = `${who}_${process.env.LANGUAGE || "en"}_${path.replace(/[0-9a-f-]{36}/, "CASE").replace(/\W+/g, "_")}${caseTab ? "_tab" + caseTab : ""}_${from}`;
  fs.mkdirSync(OUT, { recursive: true }); fs.writeFileSync(`${OUT}/${name}.json`, JSON.stringify({ total, out }, null, 1));
  const n = {}; out.forEach(o => { const k = o.result.split(" ")[0]; n[k] = (n[k] || 0) + 1; }); console.log(name, "controls", total, JSON.stringify(n));
  out.filter(o => /FAIL|DEAD|UNSEEN/.test(o.result) || o.bad || o.errors).forEach(o => console.log("   ", o.tag, `"${o.name}"`, o.result, o.bad, o.errors, "|", o.msg)); await s.b.close();
})().catch(e => { console.error("CRAWL FAILED", who, path, e.message.slice(0, 300)); process.exit(1); });
