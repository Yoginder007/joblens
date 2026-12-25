import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { companyLogo, dateLabel, daysAgo, initials, payLabel, refreshLabel, yearsLabel } from "./ui.ts";

mock.timers.enable({ apis: ["Date"], now: new Date(2026, 11, 26, 9, 30) }); // in the morning of 26 December

const daysBack = (days: number) => new Date(Date.now() - days * 86_400_000 - 1000).toISOString();

test("a card says whether it knows the posting date", () => {
  assert.equal(dateLabel({ posted_date: daysBack(3), scraped_at: daysBack(1) }), "Posted 3 days ago");
  assert.equal(dateLabel({ posted_date: null, scraped_at: daysBack(1) }), "Added yesterday");
  assert.equal(dateLabel({ posted_date: daysBack(0), scraped_at: daysBack(0) }), "Posted today");
  assert.equal(dateLabel({ posted_date: daysBack(65), scraped_at: daysBack(0) }), "Posted 2 months ago");
});

test("days are counted by the calendar, not in steps of 24 hours", () => {
  const at = (day: number, hour: number) => new Date(2026, 11, day, hour).toISOString();
  assert.equal(daysAgo(at(26, 0)), "today");
  assert.equal(daysAgo(at(25, 23)), "yesterday"); // only ten hours ago
  assert.equal(daysAgo(at(24, 12)), "2 days ago");
  assert.deepEqual(refreshLabel(at(24, 12)), { text: "Updated 2 days ago", stale: false }); // not yet 48 hours
});

test("the list warns once the daily refresh has missed two days", () => {
  assert.deepEqual(refreshLabel(daysBack(1)), { text: "Updated yesterday", stale: false });
  assert.ok(refreshLabel(daysBack(2)).stale);
});

test("pay is shown as the source gives it, and only then", () => {
  const pay = (min: string | null, max: string | null, currency: string | null = "INR") =>
    payLabel({ salary_min: min, salary_max: max, salary_currency: currency });
  assert.equal(pay("1200000.00", "1800000.00"), "₹12,00,000 – ₹18,00,000");
  assert.equal(pay("1200000", null), "From ₹12,00,000");
  assert.equal(pay(null, "1800000"), "Up to ₹18,00,000");
  assert.equal(pay("1200000", "1200000.00"), "₹12,00,000");
  assert.equal(pay(null, null), null);
  assert.equal(pay("5", "6", null), null);
});

test("small texts", () => {
  assert.equal(yearsLabel(0), "Freshers welcome");
  assert.equal(yearsLabel(4), "4+ years");
  assert.equal(initials(" Goldman  Sachs "), "GS");
  assert.equal(initials("okta"), "OK");
  assert.equal(initials(""), "?");
  assert.equal(companyLogo("A company we don't know"), null); // no guessed logos
});
