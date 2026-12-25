/* What the tests share with the script that takes pictures (scripts/shoot.mjs). */
import type { Page } from "@playwright/test";

/** A one-page PDF. */
function pdf(...lines: string[]): Buffer {
  const text = `BT /F1 12 Tf 72 740 Td 14 TL ${lines.map((line) => `(${line}) Tj T*`).join(" ")} ET`;
  return Buffer.from(`%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >> endobj
4 0 obj << /Length ${text.length} >> stream
${text}
endstream endobj
trailer << /Root 1 0 R >>
%%EOF`);
}

/** Asha's résumé, as a file field takes it. */
export const RESUME = { name: "resume.pdf", mimeType: "application/pdf", buffer: pdf(
  "Asha Test", "Backend Engineer", "Experience: 4 years",
  "Skills: Python, Django, FastAPI, PostgreSQL, Redis, Docker, AWS"
) };

/** From the form on the match page to the list of matches. `filters`: as in the address. */
export async function findMatches(page: Page, guest?: { name: string; email: string }, filters = ""): Promise<void> {
  await page.goto(`/match${filters}`);
  if (guest) {
    await page.getByLabel("Full name").fill(guest.name);
    await page.getByLabel("Email").fill(guest.email);
  }
  await page.getByLabel("Résumé (PDF)").setInputFiles(RESUME);
  await page.getByRole("button", { name: "Set preferences" }).click();
  await page.getByRole("button", { name: "Review" }).last().click();
  await page.getByRole("button", { name: "Find matching jobs" }).click();
  await page.getByRole("heading", { name: "Your matches" }).waitFor();
  await page.locator("main ol > li").first().waitFor();
}
