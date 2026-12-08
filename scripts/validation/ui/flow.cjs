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
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await ctx.addCookies([{ name: "siraloom.language", value: "en", url: BASE }]);
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", e => errors.push("PAGEERROR " + e.message.slice(0, 200)));
  page.on("console", m => { if (m.type() === "error") errors.push(page.url() + " " + m.text().slice(0, 200)); });
  page.on("dialog", d => d.accept(d.message().includes("SOP") ? "SOP-VCF-001" : "Validated under laboratory SOP for this test."));
  if (process.env.SKIP_ADMIN) { await runCase(browser, errors); return; }
  await login(page, "director@lab.example", "Validation-Pass-2026!"); step("admin login " + page.url());
  // invite a lab director
  await page.goto(BASE + "/app/settings"); await page.waitForTimeout(2000);
  await page.locator('input[type=email]').fill("scientist.director@lab.example");
  await page.locator("select").filter({ has: page.locator('option[value="lab_director"]') }).last().selectOption("lab_director");
  await page.getByRole("button", { name: "Create invitation" }).click(); await page.waitForTimeout(2000);
  const link = (await page.locator(".notice code").textContent() || "").trim(); step("invite link " + (link ? "ok" : "MISSING"));
  await page.screenshot({ path: `${OUT}/flow_invite.png`, fullPage: true });
  // accept invitation
  const ctx2 = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const p2 = await ctx2.newPage();
  p2.on("pageerror", e => errors.push("PAGEERROR2 " + e.message.slice(0, 200)));
  await p2.goto(link); await p2.waitForTimeout(2000);
  await p2.locator("input[type=email]").fill("scientist.director@lab.example");
  const txt = p2.locator("form input:not([type=email]):not([type=password])"); if (await txt.count()) await txt.first().fill("Dr Director");
  await p2.locator("input[type=password]").fill("Director-Pass-2026!");
  await p2.locator("form button").last().click(); await p2.waitForTimeout(3000);
  step("invite accepted -> " + p2.url());
  await p2.screenshot({ path: `${OUT}/flow_accept.png`, fullPage: true });
  if (!p2.url().includes("/app")) await login(p2, "scientist.director@lab.example", "Director-Pass-2026!");
  // director approves policies
  await p2.goto(BASE + "/app/settings"); await p2.waitForTimeout(2500);
  const pol = p2.locator("section", { hasText: "Validated caller pipelines" });
  await pol.getByLabel("Version").fill("4.2.6.1");
  await pol.getByLabel("SOP reference").first().fill("SOP-BIO-012");
  await pol.getByLabel("Reason (minimum 10 characters)").first().fill("GATK pipeline validated per SOP-BIO-012.");
  await pol.getByRole("button", { name: "Approve pipeline" }).click(); await p2.waitForTimeout(2000);
  await pol.getByLabel("Maximum population AF").fill("0.02");
  await pol.getByLabel("SOP reference").nth(1).fill("SOP-INT-004");
  await pol.getByLabel("Reason (minimum 10 characters)").nth(1).fill("Classification scope per SOP-INT-004.");
  await pol.getByRole("button", { name: "Approve scope" }).click(); await p2.waitForTimeout(2000);
  step("policy notice: " + await pol.locator(".notice").textContent().catch(() => "none"));
  await p2.screenshot({ path: `${OUT}/flow_policies.png`, fullPage: true });
  // case intake
  await p2.goto(BASE + "/app/cases"); await p2.waitForTimeout(2000);
  await p2.locator("form input").first().fill("E2E-CASE-" + Date.now());
  await p2.locator("form textarea").first().fill("Epileptic encephalopathy");
  await p2.locator("form button.primary").click(); await p2.waitForTimeout(2500);
  step("case created; notice: " + (await p2.locator(".notice").first().textContent().catch(() => "")));
  await p2.getByPlaceholder("VCF sample name").fill(SAMPLE);
  await p2.screenshot({ path: `${OUT}/flow_specimen.png`, fullPage: true });
  await p2.getByRole("button", { name: "Register specimen" }).click(); await p2.waitForTimeout(2500);
  step("specimen: " + (await p2.locator(".notice").first().textContent().catch(() => "")));
  const cont = p2.getByRole("button", { name: "Continue" }); if (await cont.count()) { await cont.first().click(); await p2.waitForTimeout(1500); }
  await p2.locator('input[type=file]').first().setInputFiles(VCF); await p2.waitForTimeout(8000);
  await p2.screenshot({ path: `${OUT}/flow_upload.png`, fullPage: true });
  step("upload page text: " + (await p2.locator("main").innerText()).slice(0, 600).replace(/\n/g, " | "));
  console.log("ERRORS", errors.length); errors.slice(0, 20).forEach(e => console.log(e));
  await browser.close();
})().catch(e => { console.error("FAIL", e.message); process.exit(1); });
