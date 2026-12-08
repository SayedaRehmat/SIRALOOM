const { chromium } = require("playwright");
const OUT = process.env.OUT || "ui-shots";
const BASE = process.env.BASE || "http://localhost:3000";
const VCF = process.env.VCF;
const SAMPLE = process.env.SAMPLE;
const step = (m) => console.log("STEP", m);
async function login(page, email, pw) {
  await page.goto(BASE + "/login"); await page.waitForTimeout(1200);
  await page.locator("input[type=email]").fill(email); await page.locator("input[type=password]").fill(pw);
  await page.locator("form button").last().click(); await page.waitForURL(/\/app/, { timeout: 15000 });
}
(async () => {
  const browser = await chromium.launch();
  const ctx2 = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await ctx2.addCookies([{ name: "siraloom.language", value: process.env.LANG2 || "en", url: BASE }]);
  const p2 = await ctx2.newPage(); const errors = [];
  p2.on("pageerror", e => errors.push("PAGEERROR " + e.message.slice(0, 200)));
  p2.on("console", m => { if (m.type() === "error") errors.push(p2.url() + " " + m.text().slice(0, 200)); });
  p2.on("dialog", d => d.accept("SOP-VCF-001"));
  await login(p2, "scientist.director@lab.example", "Director-Pass-2026!");
  // case intake
  await p2.goto(BASE + "/app/cases"); await p2.waitForTimeout(2000);
  await p2.locator("form input").first().fill("E2E-CASE-" + Date.now());
  await p2.locator("form textarea").first().fill("Epileptic encephalopathy");
  await p2.locator("form button.primary").click(); await p2.waitForTimeout(2500);
  step("case created; notice: " + (await p2.locator(".notice").first().textContent().catch(() => "")));
  await p2.getByPlaceholder("e.g. SP-0001").fill("SPEC-" + Date.now()); await p2.getByPlaceholder("VCF sample name").fill(SAMPLE);
  await p2.screenshot({ path: `${OUT}/flow_specimen.png`, fullPage: true });
  await p2.getByRole("button", { name: "Register specimen" }).click(); await p2.waitForTimeout(2500); await p2.screenshot({ path: `${OUT}/flow_after_specimen.png`, fullPage: true });
  step("specimen: " + (await p2.locator(".notice").first().textContent().catch(() => "")));
  const cont = p2.getByRole("button", { name: "Continue" }); if (await cont.count()) { await cont.first().click(); await p2.waitForTimeout(1500); }
  await p2.locator('input[type=file]').first().setInputFiles(VCF); await p2.waitForTimeout(45000);
  await p2.screenshot({ path: `${OUT}/flow_upload.png`, fullPage: true });
  step("upload page text: " + (await p2.locator("main").innerText()).slice(0, 600).replace(/\n/g, " | "));
  await p2.getByRole("button", { name: "Continue to index" }).click(); await p2.waitForTimeout(1000);
  await p2.getByRole("button", { name: /Skip index/ }).click().catch(() => {}); await p2.waitForTimeout(2000);
  await p2.screenshot({ path: `${OUT}/flow_ready.png`, fullPage: true });
  step("ready: " + (await p2.locator("main").innerText()).slice(-700).replace(/\n/g, " | "));
  await p2.locator("a.link-button.primary").click().catch(e => step("no workspace link " + e.message.slice(0,80)));
  await p2.waitForTimeout(3000);
  await p2.screenshot({ path: `${OUT}/flow_workspace.png`, fullPage: true });
  console.log("ERRORS", errors.length); errors.slice(0, 20).forEach(e => console.log(e));
  await browser.close();
})().catch(e => { console.error("FAIL", e.message); process.exit(1); });

