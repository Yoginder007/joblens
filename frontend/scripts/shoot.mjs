// @ts-check
/**
 * Pictures of the pages in both themes, on a phone, a tablet and a desktop, to look them
 * through. The site and the API have to be running (see CONTRIBUTING.md).
 *
 *   node scripts/shoot.mjs                                     all of them → frontend/.shots/
 *   SHOT=matches THEME=dark VP=mobile node scripts/shoot.mjs   some of them
 *   node scripts/shoot.mjs --readme                            those in the README → docs/screenshots/
 */
import { mkdir, rm } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "@playwright/test";
import { findMatches } from "../e2e/steps.ts";
import config from "../playwright.config.ts";

const README = process.argv.includes("--readme");
const OUT = join(import.meta.dirname, README ? "../../docs/screenshots" : "../.shots");

const VIEWPORTS = {
  mobile: { width: 390, height: 844 },
  tablet: { width: 834, height: 1112 },
  desktop: { width: 1440, height: 900 },
};

/** The way to each picture. @type {Record<string, (page: import("@playwright/test").Page) => Promise<unknown>>} */
const SHOTS = {
  browse: (page) => page.goto("/"),
  filters: async (page) => {
    await page.goto("/?roles=Backend&roles=Data&experience_min=3&experience_max=5");
    await page.getByRole("button", { name: "More filters" }).click();
  },
  match: (page) => page.goto("/match"),
  matches: (page) => findMatches(page, { name: "Asha Test", email: "asha@example.com" }, "?roles=Backend&roles=Full-Stack"),
  login: async (page) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Log in" }).click();
  },
};

/** @param {string} name @param {string[]} all @param {string} inReadme */
function chosen(name, all, inReadme) {
  const wanted = process.env[name] ?? (README ? inReadme : undefined);
  return all.filter((one) => !wanted || wanted.split(",").includes(one));
}

if (!README) await rm(OUT, { recursive: true, force: true });
await mkdir(OUT, { recursive: true });
const browser = await chromium.launch({ channel: config.use?.channel });
for (const theme of chosen("THEME", ["light", "dark"], "light")) {
  for (const size of chosen("VP", Object.keys(VIEWPORTS), "desktop")) {
    for (const shot of chosen("SHOT", Object.keys(SHOTS), "browse,filters,matches")) {
      const context = await browser.newContext({
        baseURL: process.env.BASE_URL ?? config.use?.baseURL,
        viewport: VIEWPORTS[/** @type {keyof typeof VIEWPORTS} */ (size)],
        deviceScaleFactor: README ? 2 : 1,
        reducedMotion: "reduce",
      });
      await context.addInitScript((name) => localStorage.setItem("theme", name), theme);
      const page = await context.newPage();
      const path = join(OUT, README ? `${shot}.png` : `${shot}-${size}-${theme}.png`);
      try {
        await SHOTS[shot](page);
        await page.waitForLoadState("networkidle");
        await page.screenshot({ path, fullPage: !README && shot !== "login" });
        console.log(path);
      } catch (e) {
        console.error(`${path}: ${e}`);
        process.exitCode = 1;
      }
      await context.close();
    }
  }
}
await browser.close();
