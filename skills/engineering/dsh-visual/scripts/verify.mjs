// Check a dsh visual explainer in Chrome at 390px and 1280px, light and dark.
//
// Usage:
//   node verify.mjs <page.html> [--shots all]
//   node verify.mjs --self-test
//
// Writes <page>.verify.json beside the page and screenshots in <page-dir>/verify/. Exit 0 = pass, 1 = fail.

import { chromium } from "playwright-core";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const WIDTHS = [390, 1280];
const SCHEMES = ["light", "dark"];
const MIN_SVG_PX = 12;
const IGNORABLE = /fonts\.googleapis\.com|fonts\.gstatic\.com|favicon/;

export async function verify(pagePath, { shots = "first" } = {}) {
  const file = resolve(pagePath);
  const url = pathToFileURL(file).href;
  const shotDir = join(dirname(file), "verify");
  const stem = basename(file).replace(/\.html?$/, "");
  mkdirSync(shotDir, { recursive: true });
  const checks = [];
  const warnings = [];
  const check = (name, ok, detail, where = {}) => checks.push({ name, ...where, ok, ...(detail === undefined ? {} : { detail }) });

  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const open = async (width, scheme) => {
      const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: scheme });
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
      page.on("console", (m) => m.type() === "error" && errors.push(`console.error: ${m.text()}`));
      page.on("requestfailed", (r) => {
        const msg = `request failed: ${r.url()} (${r.failure()?.errorText})`;
        IGNORABLE.test(r.url()) ? warnings.push(msg) : errors.push(msg);
      });
      page.on("response", (r) => {
        if (r.status() < 400) return;
        const msg = `HTTP ${r.status()}: ${r.url()}`;
        IGNORABLE.test(r.url()) ? warnings.push(msg) : errors.push(msg);
      });
      await page.goto(url, { waitUntil: "load" });
      await page.evaluate(() => document.fonts.ready);
      return { context, page, errors };
    };

    for (const width of WIDTHS) {
      for (const scheme of SCHEMES) {
        const where = { width, scheme };
        const { context, page, errors } = await open(width, scheme);

        if (width === WIDTHS[0] && scheme === SCHEMES[0]) {
          const dom = await page.evaluate(() => {
            const counts = {};
            for (const el of document.querySelectorAll("[id]")) counts[el.id] = (counts[el.id] || 0) + 1;
            const dead = [...document.querySelectorAll('a[href^="#"]')]
              .map((a) => a.getAttribute("href").slice(1))
              .filter((id) => id && !document.getElementById(decodeURIComponent(id)) && !document.getElementsByName(decodeURIComponent(id)).length);
            const scripts = [...document.querySelectorAll("script:not([src])")]
              .filter((s) => !s.type || /^(module|text\/javascript|application\/javascript)$/.test(s.type))
              .map((s) => ({ module: s.type === "module", code: s.textContent }));
            return { dupes: Object.keys(counts).filter((k) => counts[k] > 1), dead: [...new Set(dead)], scripts };
          });
          check("duplicate ids", dom.dupes.length === 0, dom.dupes.length ? dom.dupes : undefined);
          check("anchor targets", dom.dead.length === 0, dom.dead.length ? dom.dead.map((id) => `#${id}`) : undefined);
          const tmp = mkdtempSync(join(tmpdir(), "verify-js-"));
          const bad = [];
          dom.scripts.forEach((s, i) => {
            const f = join(tmp, `script-${i}.${s.module ? "mjs" : "js"}`);
            writeFileSync(f, s.code);
            try {
              execFileSync(process.execPath, ["--check", f], { stdio: "pipe" });
            } catch (e) {
              bad.push(`inline script ${i}: ${String(e.stderr).trim().split("\n").slice(0, 4).join(" ")}`);
            }
          });
          rmSync(tmp, { recursive: true, force: true });
          check("inline scripts parse", bad.length === 0, bad.length ? bad : `${dom.scripts.length} checked`);
        }

        if (scheme === "light") await page.screenshot({ path: join(shotDir, `${stem}-${width}-first.png`) });

        const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
        const rgba = bg.match(/[\d.]+/g)?.map(Number) ?? [];
        const lum = rgba.length >= 3 ? (0.2126 * rgba[0] + 0.7152 * rgba[1] + 0.0722 * rgba[2]) / 255 : NaN;
        const opaque = rgba.length >= 3 && (rgba[3] ?? 1) > 0;
        check("body background", opaque && (scheme === "dark" ? lum < 0.5 : lum >= 0.5), bg, where);

        // Measure with every <details> open so hidden figures and content count.
        await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));

        const overflow = await page.evaluate(() => {
          const vw = window.innerWidth;
          const sw = document.documentElement.scrollWidth;
          if (sw <= vw) return null;
          const clipped = (el) => {
            for (let p = el.parentElement; p && p !== document.body; p = p.parentElement)
              if (getComputedStyle(p).overflowX !== "visible") return true;
            return false;
          };
          const label = (el) => el.tagName.toLowerCase() + (el.id ? `#${el.id}` : "") + (el.classList.length ? `.${[...el.classList].join(".")}` : "");
          const wide = [...document.body.querySelectorAll("*")].filter((el) => el.getBoundingClientRect().right > vw + 1 && !clipped(el));
          const outer = wide.filter((el) => !wide.includes(el.parentElement));
          return { scrollWidth: sw, innerWidth: vw, culprits: outer.slice(0, 10).map((el) => `${label(el)} right=${Math.round(el.getBoundingClientRect().right)}`) };
        });
        check("no horizontal overflow", !overflow, overflow ?? undefined, where);

        const svgs = await page.evaluate(() =>
          [...document.querySelectorAll("svg")].map((svg, i) => {
            const fig = svg.closest("figure,section,[id]");
            const name = (svg.getAttribute("aria-label") || svg.querySelector("title")?.textContent || fig?.id || `svg ${i}`).trim().slice(0, 60);
            const rendered = svg.getBoundingClientRect().width;
            const vb = svg.viewBox?.baseVal;
            const scale = vb && vb.width ? rendered / vb.width : 1;
            let min = Infinity, sample = "";
            for (const t of svg.querySelectorAll("text, tspan")) {
              if (!t.textContent.trim() || !t.getClientRects().length) continue;
              const px = parseFloat(getComputedStyle(t).fontSize) * scale;
              if (px < min) [min, sample] = [px, t.textContent.trim().slice(0, 40)];
            }
            const hasText = [...svg.querySelectorAll("text")].some((t) => t.textContent.trim());
            return { name, rendered, hasText, min: min === Infinity ? null : Math.round(min * 10) / 10, sample };
          }),
        );
        for (const s of svgs) {
          if (s.min === null) {
            if (s.hasText) warnings.push(`${s.name}: not rendered at ${width}/${scheme}`);
            continue;
          }
          check(`svg text >= ${MIN_SVG_PX}px: ${s.name}`, s.min >= MIN_SVG_PX, `${s.min}px ("${s.sample}")`, where);
        }

        check("no page or request errors", errors.length === 0, errors.length ? errors : undefined, where);
        await context.close();
      }
    }

    const ok = checks.every((c) => c.ok);
    if (shots === "all" || !ok) {
      for (const width of WIDTHS)
        for (const scheme of SCHEMES) {
          const { context, page } = await open(width, scheme);
          const sections = await page.$$("section");
          for (const [i, el] of sections.entries()) {
            const id = (await el.getAttribute("id")) || `section-${i}`;
            await el.screenshot({ path: join(shotDir, `${stem}-${width}-${scheme}-${String(i).padStart(2, "0")}-${id}.png`) });
          }
          await context.close();
        }
    }
    const report = { page: file, generated: new Date().toISOString(), ok, checks, warnings: [...new Set(warnings)], screenshots: shotDir };
    writeFileSync(file.replace(/\.html?$/, "") + ".verify.json", JSON.stringify(report, null, 2) + "\n");
    return report;
  } finally {
    await browser.close();
  }
}

function summary(report) {
  for (const c of report.checks.filter((c) => !c.ok))
    console.log(`FAIL ${c.name}${c.width ? ` @${c.width}/${c.scheme}` : ""}: ${JSON.stringify(c.detail)}`);
  for (const w of report.warnings) console.log(`warn ${w}`);
  console.log(`${report.ok ? "PASS" : "FAIL"} ${report.checks.length} checks; report ${report.page.replace(/\.html?$/, "")}.verify.json`);
}

async function selfTest() {
  const dir = mkdtempSync(join(tmpdir(), "verify-self-"));
  const head = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>:root{color-scheme:light dark}body{background:#fff;color:#111;margin:0}
@media (prefers-color-scheme: dark){body{background:#111;color:#eee}}</style>`;
  const clean = `${head}<a href="#s">s</a><section id="s"><svg viewBox="0 0 100 40" width="200"><text x="0" y="20" font-size="8">label</text></svg></section><script>let a = 1;</script>`;
  const bad = `${head}<section id="s"><div style="width:2000px">wide</div><svg viewBox="0 0 100 40" width="100"><text x="0" y="20" font-size="6">tiny</text></svg><p id="s">dupe</p></section>`;
  writeFileSync(join(dir, "clean.html"), clean);
  writeFileSync(join(dir, "bad.html"), bad);
  try {
    const good = await verify(join(dir, "clean.html"));
    if (!good.ok) throw new Error(`clean page failed: ${JSON.stringify(good.checks.filter((c) => !c.ok))}`);
    const worse = await verify(join(dir, "bad.html"));
    const failed = new Set(worse.checks.filter((c) => !c.ok).map((c) => c.name.replace(/:.*/, "")));
    for (const want of ["no horizontal overflow", "svg text >= 12px", "duplicate ids"])
      if (!failed.has(want)) throw new Error(`bad page did not fail "${want}": ${[...failed]}`);
    const culprit = worse.checks.find((c) => c.name === "no horizontal overflow" && !c.ok).detail.culprits.join();
    if (!culprit.includes("div")) throw new Error(`overflow culprit not named: ${culprit}`);
    console.log("verify.mjs self-test: ok");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

const args = process.argv.slice(2);
if (args[0] === "--self-test") {
  await selfTest();
} else if (args[0] && !args[0].startsWith("--")) {
  const shots = args.includes("--shots") ? args[args.indexOf("--shots") + 1] : "first";
  const report = await verify(args[0], { shots });
  summary(report);
  process.exitCode = report.ok ? 0 : 1;
} else {
  console.error("usage: node verify.mjs <page.html> [--shots all] | --self-test");
  process.exitCode = 2;
}
