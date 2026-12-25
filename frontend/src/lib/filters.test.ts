import assert from "node:assert/strict";
import { test } from "node:test";
import { EXPERIENCE, asksForYears, fromParams, jobsAtLevel, levelOf, pillsOf, toParams, type JobFilters } from "./filters.ts";

const EVERYTHING: Required<JobFilters> = {
  q: "c++ & go", location: ["Pune", "Remote"], roles: ["ML / AI"], companies: ["Paytm"], sources: ["Hevo Data", "Okta"],
  work_model: "hybrid", job_type: "full-time", experience_min: 1, experience_max: 3, experience_unknown: true,
  posted_within_days: 7,
};

const read = (address: string) => fromParams(new URLSearchParams(address));

test("the address keeps every filter", () => {
  assert.deepEqual(read(toParams(EVERYTHING).toString()), EVERYTHING);
  assert.equal(toParams({}).toString(), "");
});

test("equal filters make equal addresses, whatever was chosen first", () => {
  const reversed = Object.fromEntries(Object.entries(EVERYTHING).reverse()) as JobFilters;
  assert.equal(toParams(reversed).toString(), toParams(EVERYTHING).toString());
});

test("nonsense in an address is left out", () => {
  assert.deepEqual(
    read("q=%00 go &location=&location=Pune&location=Pune&experience_min=abc&experience_max=51&posted_within_days=0&color=red"),
    { q: "go", location: ["Pune"] }
  );
  assert.equal(read(`q=${"x".repeat(500)}`).q?.length, 200);
});

test("null, as the server writes it, means not set", () => {
  const saved = { q: null, location: [], experience_min: null, experience_max: null, posted_within_days: null } as unknown as JobFilters;
  assert.equal(toParams(saved).toString(), "");
  assert.deepEqual(pillsOf(saved), []);
});

test("a maximum of 0 years is a real limit", () => {
  const fresher = { experience_max: 0 };
  assert.equal(toParams(fresher).toString(), "experience_max=0");
  assert.equal(levelOf(fresher)?.label, "Fresher");
  assert.ok(!asksForYears({ experience_min: 0 }));
});

test("each pill takes away its own filter, and all together everything", () => {
  const labels = pillsOf(EVERYTHING).map((pill) => pill.label);
  assert.deepEqual(labels, [
    "“c++ & go”", "Pune", "Remote", "ML / AI", "Paytm", "from Hevo Data", "from Okta",
    "1–3 years or not stated", "Hybrid", "Full-time", "Last week",
  ]);
  let left: JobFilters = EVERYTHING;
  for (let pill; (pill = pillsOf(left)[0]); ) {
    const before = pillsOf(left).length;
    left = { ...left, ...pill.without };
    assert.equal(pillsOf(left).length, before - 1);
  }
  assert.equal(toParams(left).toString(), "");
});

test("numbers of jobs for a level of experience", () => {
  const byYears = { 0: 1, 1: 10, 3: 100, 8: 1000, 12: 10000, unknown: 7 };
  const jobs = Object.fromEntries(EXPERIENCE.map((level) => [level.value, jobsAtLevel(level, byYears)]));
  assert.deepEqual(jobs, { "0": 1, "0-1": 11, "1-3": 110, "3-5": 100, "5-8": 1000, "8+": 11000 });
});
