import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { findMatches, RESUME } from "./steps";

const API = "http://localhost:8000";
const CLOSED_JOB = "00000000-0000-0000-0000-000000000001"; // from backend/tests/site_api.py

/** Its last email to this address, as soon as it is there. */
async function linkFromMail(page: Page, address: string, kind: string): Promise<string> {
  let link: string | undefined;
  await expect.poll(async () => {
    const mails: string[] = await (await page.request.get(`${API}/test/mails`, { params: { to: address } })).json();
    link = mails.at(-1)?.match(new RegExp(`/email#${kind}=\\S+`))?.[0];
    return link;
  }).toBeTruthy();
  return link!;
}

/** The next pages come without their scripts, as on a slow phone, until the answer is called. */
async function holdScripts(page: Page): Promise<() => void> {
  let arrive = () => {};
  const arrived = new Promise<void>((done) => (arrive = done));
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await page.route(/\/_next\/static\/.*\.js/, async (route) => {
    await arrived;
    await route.continue();
  });
  return arrive;
}

/** axe finds nothing wrong. More than once, if need be: text that is still fading in has
 * too little contrast. */
const isReadable = (page: Page) => expect(async () => {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map(({ id, nodes }) => [id, ...nodes.map((node) => node.html)])).toEqual([]);
}).toPass({ timeout: 5_000 });

const matches = (page: Page) => page.locator("main ol > li");
const jobs = (page: Page) => page.locator("main ul > li h2");
const dialog = (page: Page) => page.getByRole("dialog");

test.describe("Browse", () => {
  test("filters stand in the address, and Back undoes them", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("Showing 1–10 of 48 jobs")).toBeVisible();

    await page.getByLabel("Keyword").fill("django");
    await page.keyboard.press("Enter");
    await expect(page.getByText("of 12 jobs")).toBeVisible();
    await expect(page).toHaveURL("/?q=django");

    await page.getByRole("button", { name: "More filters" }).click();
    await page.getByRole("button", { name: /^3–5 years/ }).click();
    await expect(page.getByText("of 2 jobs")).toBeVisible();
    await page.reload();
    await expect(page.getByText("of 2 jobs")).toBeVisible();

    await page.goBack();
    await expect(page.getByText("of 12 jobs")).toBeVisible();
    await page.getByRole("button", { name: "Clear all" }).click();
    await expect(page.getByText("of 48 jobs")).toBeVisible();
  });

  test("a city is found by its old name", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Places").fill("bangal");
    await page.getByRole("option", { name: /Bengaluru/ }).click();
    await expect(page).toHaveURL("/?location=Bengaluru");
  });

  test("a job opens beside the list, and from its link", async ({ page }) => {
    await page.goto("/?page=2");
    await expect(page.getByText("Showing 11–20 of 48 jobs")).toBeVisible();
    // The start of its text tells jobs with the same title apart, on a wide screen too.
    await expect(page.locator("main ul > li").getByText("Initech looks for a DevOps Engineer.")).toBeVisible();
    await jobs(page).nth(1).click();
    const details = page.locator("article");
    await expect(details.getByRole("heading", { level: 2 })).toHaveText("DevOps Engineer 12");
    await expect(details).toContainText("You know AWS, Docker, Kubernetes.");
    await expect(details.getByRole("link", { name: "Apply on Initech" })).toHaveAttribute("href", "https://jobs.example/0");

    await page.goto(`/?job=${CLOSED_JOB}`);
    await expect(page.getByText("This job is closed.")).toBeVisible();
  });

  test("the arrow keys go through the list", async ({ page }) => {
    await page.goto("/");
    await jobs(page).first().getByRole("button").focus();
    await page.keyboard.press("ArrowDown");
    await expect(page.locator("article").getByRole("heading", { level: 2 })).toHaveText("Frontend Engineer 2");
    await expect(jobs(page).nth(1).getByRole("button")).toBeFocused();
  });

  test("on a phone, a job slides in, and Back closes it", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 700 });
    await page.goto("/");
    await jobs(page).first().click();
    await expect(dialog(page).getByRole("heading", { level: 2 })).toHaveText("Backend Engineer 1");
    await page.goBack();
    await expect(dialog(page)).toBeHidden();
    await expect(jobs(page).first()).toBeVisible();
  });
});

test.describe("Match", () => {
  test("a guest gets matches, finds them again, and can delete everything", async ({ page }) => {
    await findMatches(page, { name: "Asha Test", email: "asha@example.com" });
    await expect(matches(page).first()).toContainText("Backend Engineer");
    await matches(page).first().getByRole("button").click();
    await expect(dialog(page).getByRole("region", { name: "Why it fits" })).toContainText("3 of 3");
    await page.keyboard.press("Escape");
    await expect(dialog(page)).toBeHidden();

    await page.reload();
    await expect(matches(page).first()).toContainText("Backend Engineer");
    const before = await matches(page).count();
    await page.getByRole("button", { name: "Not right? Change it" }).click();
    await page.getByLabel("Years of experience").fill("0");
    await page.getByRole("button", { name: "Save" }).click();
    await expect.poll(() => matches(page).count()).toBeLessThan(before);

    await expect(page.getByText("After 30 days we delete it, unless you have a job alert.")).toBeVisible();
    await page.getByRole("button", { name: "Delete my data" }).click();
    await dialog(page).getByRole("button", { name: "Delete everything" }).click();
    await expect(dialog(page)).toContainText("We have deleted everything about you.");
    await page.reload();
    await expect(page.getByLabel("Full name")).toHaveValue("");
  });

  test("somebody else on the same computer starts fresh", async ({ page }) => {
    await findMatches(page, { name: "Asha Test", email: "asha.two@example.com" });
    await page.getByRole("button", { name: "Change résumé" }).click();
    await page.getByRole("button", { name: "Not you? Start fresh" }).click();
    await expect(page.getByLabel("Full name")).toHaveValue("");
    await page.reload();
    await expect(page.getByLabel("Full name")).toHaveValue("");
    await expect(page.getByLabel("Email")).toHaveValue("");
  });

  test("on a phone, each step of the form starts at its top", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 568 });
    await page.goto("/match");
    await page.getByLabel("Full name").fill("Asha Test");
    await page.getByLabel("Email").fill("asha@example.com");
    await page.getByLabel("Résumé (PDF)").setInputFiles(RESUME);
    for (const name of ["Set preferences", "Review", "Back"]) {
      await page.getByRole("button", { name }).last().click();
      await expect.poll(() => page.evaluate(() => {
        const [header, steps] = ["header", "main ol"].map((one) => document.querySelector(one)!.getBoundingClientRect());
        return steps.top >= header.bottom && steps.bottom < innerHeight / 2;
      })).toBe(true);
    }
  });

  test("a file that isn't a PDF is refused, and the form stays", async ({ page }) => {
    await page.goto("/match");
    await page.getByLabel("Full name").fill("Asha Test");
    await page.getByLabel("Résumé (PDF)").setInputFiles({ name: "cv.txt", mimeType: "text/plain", buffer: Buffer.from("hello") });
    await expect(page.getByText("Please choose a PDF file.")).toBeVisible();
    await expect(page.getByLabel("Full name")).toHaveValue("Asha Test");
  });
});

test("an account: sign up, alert, forgotten password, delete", async ({ page }) => {
  test.slow();
  const email = "ravi@example.com";
  await page.goto("/");
  await page.getByRole("button", { name: "Sign up" }).click();
  await dialog(page).getByLabel("Full name").fill("Ravi Test");
  await dialog(page).getByLabel("Email").fill(email);
  await dialog(page).getByLabel(/^Password/).fill("first password");
  await dialog(page).getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("button", { name: "Account menu" })).toBeVisible();

  // An alert starts once the address is confirmed.
  await findMatches(page);
  await isReadable(page);
  await page.getByRole("button", { name: "Create alert" }).click();
  await expect(page.getByText(`we've sent a link to ${email}`)).toBeVisible();
  await page.goto(await linkFromMail(page, email, "confirm"));
  await page.getByRole("button", { name: "Confirm my email" }).click();
  await expect(page.getByText("your email is confirmed")).toBeVisible();
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "My alerts" }).click();
  await dialog(page).getByRole("button", { name: /^Stop the daily alert/ }).click();
  await expect(dialog(page)).toContainText("Alert stopped.");
  await page.keyboard.press("Escape");

  // A new password by email.
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await page.getByRole("button", { name: "Log in" }).click();
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await dialog(page).getByLabel("Email").fill(email);
  await dialog(page).getByRole("button", { name: "Email me a link" }).click();
  await expect(dialog(page)).toContainText("a link is on its way");
  await page.goto(await linkFromMail(page, email, "reset"));
  await page.getByLabel(/^Password/).fill("second password");
  await page.getByRole("button", { name: "Save my new password" }).click();
  await expect(page.getByText("Your new password is saved")).toBeVisible();

  await page.goto("/match");
  await expect(page.getByRole("heading", { name: "Your matches" })).toBeVisible();
  await expect(page.getByText("After 30 days")).toBeHidden(); // that is for guests
  await page.getByRole("button", { name: "Delete my account" }).click();
  await dialog(page).getByRole("button", { name: "Delete everything" }).click();
  await expect(dialog(page)).toContainText("We have deleted everything about you.");
  await expect(page.getByRole("button", { name: "Sign up", includeHidden: true })).toHaveCount(1);
});

test("nothing is lost that was typed before the scripts were there", async ({ page }) => {
  let arrive = await holdScripts(page);
  await page.goto("/match", { waitUntil: "commit" });
  await page.getByLabel("Full name").fill("Asha Test");
  await page.getByLabel("Email").fill("asha@example.com");
  await page.getByLabel("Résumé (PDF)").setInputFiles(RESUME);
  arrive();
  await page.getByRole("button", { name: "Set preferences" }).click();
  await page.getByRole("button", { name: "Review" }).last().click();
  await expect(page.locator("dl")).toContainText("Asha Test · asha@example.com");
  await expect(page.locator("dl")).toContainText(RESUME.name);

  // A word in the search field, with Enter after the scripts are there …
  const keyword = page.getByRole("combobox", { name: "Keyword" });
  arrive = await holdScripts(page);
  await page.goto("/", { waitUntil: "commit" });
  await keyword.fill("django");
  arrive();
  await expect(page.getByText("of 48 jobs")).toBeVisible();
  await expect(keyword).toHaveValue("django");
  await keyword.press("Enter");
  await expect(page).toHaveURL("/?q=django");
  await expect(page.getByText("of 12 jobs")).toBeVisible();

  // … and before.
  arrive = await holdScripts(page);
  await page.goto("/", { waitUntil: "commit" });
  await keyword.fill("django");
  await keyword.press("Enter");
  await page.waitForURL("/?q=django", { waitUntil: "commit" });
  arrive();
  await expect(page.getByText("of 12 jobs")).toBeVisible();

  // A place: its list opens.
  arrive = await holdScripts(page);
  await page.goto("/", { waitUntil: "commit" });
  await page.getByRole("combobox", { name: "Places" }).fill("bangal");
  arrive();
  await page.getByRole("option", { name: /Bengaluru/ }).click();
  await expect(page).toHaveURL("/?location=Bengaluru");
});

test("a sleeping server: the page waits, and goes on by itself", async ({ page }) => {
  let asleep = true;
  await page.route(`${API}/**`, (route) => (asleep ? route.abort() : route.continue()));
  await page.goto("/?q=django");
  await expect(page.getByText(/waking up/i).first()).toBeVisible();
  asleep = false;
  await expect(page.getByText("of 12 jobs")).toBeVisible({ timeout: 15_000 });
});

test("the log-in box opens without the network", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("of 48 jobs")).toBeVisible();
  await page.context().setOffline(true);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("a slow answer, and one that fails", async ({ page }) => {
  let failing = true;
  let answer = () => {};
  const held = new Promise<void>((done) => (answer = done));
  await page.route(/\/api\/jobs\/search/, async (route) => {
    await held;
    if (!failing) return route.continue();
    await route.fulfill({ status: 500, headers: { "Access-Control-Allow-Origin": "*" }, json: {} });
  });
  await page.clock.install();
  await page.goto("/");
  // Again, if the page's own clock hadn't started yet.
  await expect(async () => {
    await page.clock.fastForward(5_000);
    await expect(page.getByText("Still trying")).toBeVisible({ timeout: 500 });
  }).toPass();

  answer();
  await expect(page.locator("main").getByRole("alert")).toContainText("The server answered with an error (500).");
  failing = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("of 48 jobs")).toBeVisible();
});

test("an address that doesn't exist", async ({ page }) => {
  expect((await page.goto("/nothing-here"))?.status()).toBe(404);
  await expect(page).toHaveTitle("Page not found · JobLens");
  await page.getByRole("link", { name: "See all open jobs" }).click();
  await expect(page.getByText("of 48 jobs")).toBeVisible();
});

test("light or dark like the device, until somebody chooses", async ({ page }) => {
  const html = page.locator("html");
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  await expect(html).toHaveClass(/\bdark\b/);
  await page.emulateMedia({ colorScheme: "light" }); // many devices do this in the morning
  await expect(html).toHaveClass(/\blight\b/);

  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await page.reload();
  await expect(html).toHaveClass(/\bdark\b/);

  // Back at the look of the device, the site follows the device again.
  await page.getByRole("button", { name: "Switch to light mode" }).click();
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(html).toHaveClass(/\bdark\b/);
});

for (const theme of ["light", "dark"]) {
  test(`everybody can read and use it (${theme})`, async ({ page }) => {
    test.slow();
    await page.addInitScript((name) => localStorage.setItem("theme", name), theme);
    // Nothing sticks out at the side, and no field is too low for its text.
    const fits = async (width: number) => {
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      expect(await page.locator(".field").evaluateAll((fields) => fields.filter((field) => {
        const style = getComputedStyle(field);
        const room = field.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
        return room < (parseFloat(style.lineHeight) || 1.2 * parseFloat(style.fontSize));
      }).map((field) => field.outerHTML))).toEqual([]);
    };
    for (const width of [320, 1280]) {
      await page.setViewportSize({ width, height: 800 });
      await page.goto("/?q=python");
      await expect(jobs(page).first()).toBeVisible();
      await page.getByRole("button", { name: "More filters" }).click();
      await expect(page.getByRole("button", { name: /^3–5 years/ })).toContainText("jobs"); // with its number
      await isReadable(page);
      await fits(width);
      await page.getByRole("button", { name: "Log in" }).click();
      await expect(dialog(page)).toBeVisible();
      await isReadable(page);
      await fits(width);
      await findMatches(page, { name: "Asha Test", email: `asha-${theme}-${width}@example.com` });
      await isReadable(page);
      await fits(width);
      await page.evaluate(() => localStorage.removeItem("jobmatch.session"));
    }
  });
}
