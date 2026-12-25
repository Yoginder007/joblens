# Deploying JobLens (free tier)

Three free services: **Neon** (database), **Render** (backend), **Vercel**
(frontend). End-to-end ~20 minutes. Do them in this order.

---

## 0. Adzuna keys (2 min — do first)

1. Sign up at <https://developer.adzuna.com/> → register an app.
2. Copy your **App ID** and **App Key**. You'll paste them into Render in step 2.
   (Without them the live site still works — it just shows fewer jobs.)

---

## 1. Database — Neon

1. Create a free project at <https://neon.tech>.
2. After it provisions, open **Connection Details** and copy the connection
   string (looks like `postgresql://user:pass@ep-xxx.aws.neon.tech/neondb`).
3. pgvector is supported out of the box — the app's first migration runs
   `CREATE EXTENSION IF NOT EXISTS vector` automatically. Nothing else to do.

Keep that connection string for step 2.

---

## 2. Backend — Render

1. Push this repo to GitHub (already done).
2. At <https://render.com> → **New → Blueprint**, point it at your repo. Render
   reads `render.yaml` and creates the `joblens-api` web service.
3. In the service's **Environment**, set the secret vars (`sync: false` ones):
   - `DATABASE_URL` → the Neon string from step 1 (paste as-is; the app
     normalises `postgresql://` → the psycopg2 driver automatically).
   - `GOOGLE_API_KEY` → a Gemini API key (used for embeddings + résumé parsing).
   - `SCRAPER_API_KEY` → a random value of at least 32 characters (it opens the
     admin endpoints): `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
     Save the same value as the `SCRAPER_API_KEY` secret of the GitHub repo.
   - `CORS_ORIGINS` → leave as a placeholder for now; you'll set it to the
     Vercel URL in step 4 (e.g. `https://joblens.vercel.app`).
   - `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` → free job aggregator (from step 0).
   - **Apify (optional — paid LinkedIn/Indeed, weekly):** `APIFY_TOKEN`,
     `APIFY_LINKEDIN_INPUT`, `APIFY_INDEED_INPUT` (copy from `backend/.env.example`).
     Leave `APIFY_TOKEN` blank to disable; the rest of the catalogue still works.
4. **Deploy.** First boot runs migrations + seeds jobs (`start_prod.sh`), then
   serves. Watch the logs; when healthy, hit `https://<service>.onrender.com/api/health`.
5. Copy the backend URL (e.g. `https://joblens-api.onrender.com`).

> Free-tier notes: the instance sleeps after ~15 min idle (first request after
> that takes ~30 s to wake — normal). It runs `EMBEDDING_PROVIDER=gemini` (an
> HTTP call — no torch in the 512 MB image) and eager Celery (no Redis/worker),
> both preset in `render.yaml`. After first deploy, run `POST /api/reembed` once.

---

## 3. Frontend — Vercel

1. At <https://vercel.com> → **Add New → Project**, import the same repo.
2. **Set Root Directory to `frontend`** (Settings → Root Directory). This is the
   key step for the monorepo — Vercel then auto-detects Next.js.
3. Add an environment variable:
   - `NEXT_PUBLIC_API_URL` → your Render backend URL from step 2.
4. **Deploy.** Copy the resulting URL (e.g. `https://joblens.vercel.app`).

---

## 4. Connect them (CORS)

1. Back in **Render → Environment**, set `CORS_ORIGINS` to your exact Vercel URL
   (no trailing slash), e.g. `https://joblens.vercel.app`. Save → redeploys.
2. Open the Vercel URL — Browse should load jobs; upload a résumé and match.

---

## 5. Finishing touches

- Put the live Vercel URL in the GitHub repo's **About → Website** field and at
  the top of `README.md`.
- After the first successful seed you can set `SEED_ON_START=false` in Render so
  redeploys are faster (jobs persist in Neon).
- To re-seed manually later: Render **Shell** → `python -m app.scripts.seed_prod`.

## 6. Keeping the free instance warm (optional)

Render free web services sleep after **15 min** idle. Cold starts are already
handled in-app by `BackendWakingScreen`, so this step is purely a nicety.

**Do not use GitHub Actions for this.** `schedule:` is best-effort and gets
dropped under load — a `*/10` cron on this repo was delivered ~7–8 times/day
(median gap **104 min**), far outside the 15 min window, and the flood of
dispatch requests appeared to delay `maintenance.yml` by 1.5–4 h as well.

Use a dedicated pinger that honours short intervals instead:

1. Sign up at [cron-job.org](https://cron-job.org) (free, 1-min resolution) or
   [UptimeRobot](https://uptimerobot.com) (free, 5-min).
2. New job → URL `https://<your-api>.onrender.com/api/health`, method `GET`.
3. Interval **every 10 min**, restricted to your active hours
   (e.g. 02:30–18:30 UTC ≈ 08:00–24:00 IST).

Keep the window — don't ping 24/7. Render allows 750 free instance-hours/month;
round-the-clock is ~720 h and leaves no headroom for a second service or for
the maintenance runs below. A ~16 h/day window is ~490 h.

## 7. Scraping sources & cost

The catalogue is built from providers on two cadences (GitHub Actions cron):

- **Free (daily, 02:30 UTC):** ATS boards (Greenhouse/Lever/Amazon) + **Adzuna**
  aggregator. No per-call cost.
- **Paid (weekly, Mon 03:00 UTC):** **Apify** LinkedIn + Indeed actors
  (pay-per-result). Throttled in-app to once every 7 days via a `scrape_runs`
  ledger; `APIFY_MAX_ITEMS` caps results billed per run. Est. ~$1–2/month, within
  Apify's $5 free monthly credit.

Trigger manually (header `X-API-Key: <SCRAPER_API_KEY>`):
- Free: `POST /api/ingest -d '{"background":true,"tier":"free"}'`
- Paid: `POST /api/ingest -d '{"background":true,"tier":"paid"}'`
  (add `"force":true` to bypass the weekly guard).

> ⏰ Treat those cron times as *earliest*, not exact. GitHub's scheduler has been
> firing them 1.5–4 h late; the jobs are order-independent and self-wake the
> instance, so lateness is cosmetic — but the daily alert email lands mid-
> afternoon IST rather than at 13:30.
>
> Scheduled workflows in a **public** repo are auto-disabled after **60 days with
> no commits**. Push anything (or re-enable them in the Actions tab) to reset it.

**Get told when refreshes stop.** A switched-off workflow can't report itself, so
let something outside GitHub watch it: in UptimeRobot (or cron-job.org with failure
emails on) add a monitor for `https://<your-api>.onrender.com/api/health/catalogue`,
once or twice a day. It returns `503` when nothing was refreshed for two days.

After each refresh the workflow also lists its sources: one that can't be read
**fails the run** (GitHub emails you), one with no matching jobs shows a warning.

## 8. Email alerts (optional)

Until this is set up, the site doesn't offer email alerts.

Render's free plan blocks the usual mail ports 25, 465 and 587
([announcement](https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports)),
so pick a provider that also listens on **2525**. Brevo does, and its free plan sends
300 emails a day:

1. Create an account at <https://www.brevo.com>. Add the address you want to send from
   as a sender and verify it. (With your own domain, set up the DNS records it shows
   you: emails sent for a free address like Gmail often end up in spam.)
2. In its SMTP settings, create an **SMTP key** and note the login shown next to it.
3. In **Render → Environment** set:
   - `SMTP_HOST` → `smtp-relay.brevo.com`
   - `SMTP_USER` → the login, `SMTP_PASSWORD` → the SMTP key
   - `SMTP_FROM` → `JobLens <the verified address>`

   `SMTP_PORT` is already 2525 in `render.yaml`; add it if your service doesn't have it.
4. After the restart, `/api/health` shows `"email_alerts": true` and the site offers
   alerts. Make one for yourself: the first email asks you to confirm your address.

The links in the emails lead to the first address in `CORS_ORIGINS`; set `SITE_URL` if
the site runs somewhere else. When an alert can't be sent, the daily workflow turns red
(GitHub emails you) and the next one tries again.

## Troubleshooting

| Symptom | Fix |
|--------|-----|
| Frontend loads but no jobs / CORS error in console | `CORS_ORIGINS` on Render must exactly match the Vercel origin |
| Backend 500 on boot | check `DATABASE_URL` is the full Neon string; check logs for migration errors |
| "SCRAPER_API_KEY must be a random value…" | set a key of at least 32 characters, in Render and as the GitHub secret |
| Which version is live? | `commit` in `/api/health` |
| The "Send job alerts" step fails | the mail settings are wrong, or the port is blocked (use 2525); the reason is in Render's log |
| First request very slow | free instance waking from sleep — expected |
