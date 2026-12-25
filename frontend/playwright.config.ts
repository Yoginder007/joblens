import { defineConfig } from "@playwright/test";

/* Tries the whole site in a real browser, together with the real API: made-up jobs, an
 * empty database and a mail server of its own (backend/tests/site_api.py).
 *
 *   npm run build && npm run test:site
 *
 * needs the ports 3000 and 8000, the packages of backend/requirements-test.txt, and Edge
 * or Chrome, whichever is installed. */
const python = process.env.PYTHON ?? "python";

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    baseURL: "http://localhost:3000",
    channel: process.platform === "win32" ? "msedge" : "chrome",
    contextOptions: { reducedMotion: "reduce" },
    screenshot: "only-on-failure",
  },
  webServer: [
    { command: `${python} -m tests.site_api`, cwd: "../backend", url: "http://localhost:8000/api/alive" },
    { command: "npm start", url: "http://localhost:3000" },
  ],
});
