const { chromium } = require("playwright");
const fs = require("fs");
const OUT = process.env.OUT || "ui-shots";
const BASE = process.env.BASE || "http://localhost:3000";
const PAGES = ["/app/dashboard","/app/cases","/app/workspace","/app/review","/app/triage","/app/panels","/app/quality","/app/pedigree","/app/reports","/app/reanalysis","/app/resources","/app/specifications","/app/operations","/app/audit","/app/settings"];
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("console", m => { if (m.type() === "error") errors.push(`${page.url()} :: ${m.text().slice(0,200)}`); });
  page.on("pageerror", e => errors.push(`${page.url()} :: PAGEERROR ${e.message.slice(0,200)}`));
  await page.goto(BASE + "/setup");
  await page.waitForTimeout(1500);
  const inputs = page.locator("form input");
  if (await inputs.count() >= 5) {
    await inputs.nth(0).fill("SIRALOOM Validation Laboratory");
    await inputs.nth(1).fill("Lab Director");
    await inputs.nth(2).fill("director@lab.example");
    await inputs.nth(3).fill("Validation-Pass-2026!");
    await inputs.nth(4).fill("Validation-Pass-2026!");
    await page.locator("form button[type=submit], form button").last().click();
    await page.waitForTimeout(3000);
  }
  if (!page.url().includes("/app")) {
    await page.goto(BASE + "/login"); await page.waitForTimeout(1500);
    await page.locator('input[type=email]').fill("director@lab.example");
    await page.locator('input[type=password]').fill("Validation-Pass-2026!");
    await page.locator("form button").last().click();
    await page.waitForTimeout(3000);
  }
  console.log("after auth:", page.url());
  const report = {};
  for (const lang of ["en", "ar"]) {
    await ctx.addCookies([{ name: "siraloom.language", value: lang, url: BASE }]);
    for (const p of PAGES) {
      await page.goto(BASE + p); await page.waitForTimeout(2500);
      const name = `${lang}${p.replaceAll("/", "_")}`;
      await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true });
      if (lang === "ar") {
        const latin = await page.evaluate(() => {
          const out = new Set();
          const walk = document.createTreeWalker(document.querySelector("main") || document.body, NodeFilter.SHOW_TEXT);
          let n; while ((n = walk.nextNode())) { const s = n.textContent.trim(); if (/[A-Za-z]{3,}\s+[a-z]{3,}/.test(s) && !/[؀-ۿ]/.test(s)) out.add(s.slice(0,90)); }
          document.querySelectorAll("main input[placeholder], main textarea[placeholder]").forEach(e => { const s = e.getAttribute("placeholder"); if (/[a-z]{3,}\s+[a-z]{3,}/.test(s) && !/[؀-ۿ]/.test(s)) out.add("PH:" + s); });
          return [...out];
        });
        report[p] = latin;
      }
    }
  }
  fs.writeFileSync(`${OUT}/report.json`, JSON.stringify({ errors, latin: report }, null, 1));
  console.log("errors", errors.length); for (const e of errors.slice(0, 30)) console.log(e);
  for (const [p, l] of Object.entries(report)) if (l.length) console.log(p, JSON.stringify(l));
  await browser.close();
})();
