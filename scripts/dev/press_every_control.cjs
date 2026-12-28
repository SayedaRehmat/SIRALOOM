// Presses every button and changes every input of a page once, each on a freshly opened page, and lists what did not work.
// For a TEST installation only: it saves settings and starts work. Questions of the browser ("are you sure?") are answered with no.
//   BASE=http://localhost:8080 EMAIL=... PASSWORD=... CASE=<id> ANALYSIS=<id> node scripts/dev/press_every_control.cjs /app/cases "/app/settings#files"
// Listed: PAGE ERROR, SERVER ERROR, REFUSED (a control that this role may not use), VALUE LOST, NOTHING (no effect at all), FAILED. Exit code 1 for the first three.
const { chromium } = require("playwright");
const { BASE, EMAIL, PASSWORD, CASE, ANALYSIS } = process.env;
const CONTROLS = "main button,main input,main select,main textarea,main summary";
const HARD = ["PAGE ERROR", "SERVER ERROR", "REFUSED"];

(async () => {
  const browser = await chromium.launch(), page = await (await browser.newContext({ acceptDownloads: true })).newPage();
  let seen = { calls: 0, status: [], broken: [], other: 0 };
  page.setDefaultTimeout(4000);
  page.on("dialog", d => { seen.other++; d.dismiss().catch(() => {}); });
  page.on("download", () => seen.other++);
  page.on("pageerror", e => seen.broken.push(e.message.slice(0, 160)));
  page.on("request", r => { if (r.url().includes("/api/v1/") && !(r.method() === "GET" && /notifications|session|capacity|work-summary/.test(r.url()))) seen.calls++; });
  page.on("response", r => { if (r.status() >= 400) seen.status.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`); });
  await page.goto(BASE + "/login");
  await page.locator("input[type=email]").fill(EMAIL); await page.locator("input[type=password]").fill(PASSWORD);
  await page.locator("form button").last().click(); await page.waitForURL(/\/app/, { timeout: 15000 });
  await page.evaluate(([c, a]) => { if (c) localStorage.setItem("siraloom.case_id", c); if (a) localStorage.setItem("siraloom.analysis_id", a); }, [CASE, ANALYSIS]);

  const open = async url => {
    await page.goto("about:blank"); await page.goto(BASE + url);
    await page.waitForLoadState("networkidle", { timeout: 7000 }).catch(() => {}); await page.waitForTimeout(500);
    for (let i = 0; i < 2; i++) await page.evaluate(() => document.querySelectorAll("main details").forEach(d => { d.open = true; }));
    return page.evaluate(selector => {
      const found = new Set();
      return [...document.querySelectorAll(selector)].map(e => {
        const name = (e.getAttribute("aria-label") || (/INPUT|SELECT|TEXTAREA/.test(e.tagName) ? [...(e.closest("label")?.childNodes ?? [])].filter(n => n.nodeName !== "SELECT").map(n => n.textContent).join(" ").trim() || e.placeholder : e.innerText) || "").replace(/\s+/g, " ").trim().slice(0, 60);
        const key = `${e.tagName}:${e.type ?? ""}:${name.replace(/\d+/g, "#").replace(/["\\]/g, "")}`;
        if (found.has(key)) return null; // the same button of the next row
        found.add(key); e.setAttribute("data-press", key);
        return { key, name, tag: e.tagName, type: e.type ?? "", usable: !!(e.offsetWidth || e.offsetHeight) && !e.matches(":disabled") && !e.readOnly };
      }).filter(Boolean);
    }, CONTROLS);
  };
  const state = () => page.evaluate(() => location.href + document.querySelector("main")?.innerText + [...document.querySelectorAll("main input,main select,main textarea")].map(e => e.value + e.checked) + [...document.querySelectorAll("main details")].map(d => d.open) + [...document.querySelectorAll("main button")].map(b => b.disabled + b.className) + document.activeElement?.tagName);

  const count = {}; let hard = 0;
  for (const url of process.argv.slice(2)) for (const c of await open(url)) {
    let result = "ok";
    if (!c.usable || c.type === "file" || /^sign out$/i.test(c.name)) result = "not usable now";
    else {
      await open(url);
      const e = page.locator(`[data-press="${c.key}"]`).first();
      if (!await e.count()) await open(url); // the page drew it anew after it was marked
      seen = { calls: 0, status: [], broken: [], other: 0 };
      const before = await state().catch(() => "");
      try {
        let kept = true;
        if (c.tag === "SELECT") {
          const value = await e.evaluate(x => [...x.options].find(o => !o.disabled && o.value !== x.value)?.value);
          if (value !== undefined) { await e.selectOption(value); await page.waitForTimeout(500); kept = await e.inputValue().catch(() => value) === value; }
        } else if (/checkbox|radio/.test(c.type)) { await e.evaluate(x => x.click()); await page.waitForTimeout(500); }
        else if (/INPUT|TEXTAREA/.test(c.tag)) {
          const value = { number: "3", date: "2026-12-01", email: "x@example.invalid" }[c.type] ?? "Zq7";
          await e.fill(value); await page.waitForTimeout(500); kept = await e.inputValue().catch(() => value) === value;
        } else { await e.click({ timeout: 2500 }).catch(() => e.evaluate(x => x.click())); await page.waitForTimeout(1300); }
        result = seen.broken.length ? "PAGE ERROR" : seen.status.some(s => s[0] === "5") ? "SERVER ERROR" : seen.status.some(s => s.startsWith("403")) ? "REFUSED"
          : !kept && !seen.other ? "VALUE LOST" : await state().catch(() => "") === before && !seen.calls && !seen.other ? "NOTHING" : "ok";
      } catch (error) { result = "FAILED"; seen.broken.push(error.message.split("\n")[0]); }
    }
    count[result] = (count[result] ?? 0) + 1; if (HARD.includes(result)) hard++;
    if (!["ok", "not usable now"].includes(result)) console.log(result, "|", url, "|", c.tag, c.name, "|", [...seen.broken, ...seen.status].slice(0, 2).join(" ; "));
  }
  console.log(JSON.stringify(count)); await browser.close(); process.exit(hard ? 1 : 0);
})().catch(error => { console.error(error.message); process.exit(2); });
