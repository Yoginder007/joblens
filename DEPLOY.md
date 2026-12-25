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
4. **Deploy.** The first start creates the tables. About a minute later the server begins
   to fill the empty database with jobs by itself; `https://<service>.onrender.com/api/health`
   shows how many there are.
5. Copy the backend URL (e.g. `https://joblens-api.onrender.com`).

> Free-tier notes: the instance sleeps after ~15 min idle (first request after
> that takes ~30 s to wake — normal). It runs `EMBEDDING_PROVIDER=gemini` (an
> HTTP call — no torch in the 512 MB image) and eager Celery (no Redis/worker),
> both preset in `render.yaml`.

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
- To refresh the jobs at any time: GitHub → **Actions → Scheduled maintenance → Run
  workflow**, with the task `refresh`.
- In Render's settings, the **Health Check Path** should be `/api/alive`. It doesn't ask
  the database, so Neon can sleep when nobody visits.
- **Only tested versions go live.** Render: **Settings → Auto-Deploy → After CI Checks Pass**
  (`render.yaml` sets it for a new service). Vercel: **Settings → Build and Deployment →
  Deployment Checks → Add Checks → GitHub**, and choose both jobs of the "CI" workflow.
  It knows them by name, so choose a job again after renaming it. In an emergency,
  **Force Promote** on a deployment's page puts it live without the checks.

## 6. Keeping the free instance warm (optional)

Render free web services sleep after **15 min** idle. The site shows a waking screen and
goes on by itself, so this step is purely a nicety.

**Do not use GitHub Actions for this.** `schedule:` is best-effort and gets
dropped under load — a `*/10` cron on this repo was delivered ~7–8 times/day
(median gap **104 min**), far outside the 15 min window, and the flood of
dispatch requests appeared to delay `maintenance.yml` by 1.5–4 h as well.

Use a dedicated pinger that honours short intervals instead:

1. Sign up at [cron-job.org](https://cron-job.org) (free).
2. New job → URL `https://<your-api>.onrender.com/api/alive`, method `GET`.
3. Interval **every 10 min**, restricted to your active hours
   (e.g. 02:30–18:30 UTC ≈ 08:00–24:00 IST).

Keep the window — don't ping 24/7. Render allows 750 free instance-hours/month;
round-the-clock is ~720 h and leaves no headroom for a second service or for
the maintenance runs below. A ~16 h/day window is ~490 h.

## 7. The daily refresh and what it costs

`.github/workflows/maintenance.yml` runs `scripts/maintenance.py`:

| When (UTC) | Task | |
|---|---|---|
| daily, 02:17 | `refresh` | company boards and Adzuna, free |
| Mondays, 03:43 | `paid` | LinkedIn and Indeed through **Apify**, paid for each result |
| daily, 08:23 | `alerts` | job alerts that are due |

You can start each of them by hand under **Actions → Scheduled maintenance → Run workflow**.

**Cost limits for Apify:** the server allows a paid search once a week, each search ends at
`APIFY_MAX_ITEMS` results or `APIFY_MAX_USD` dollars, and nothing but the `paid` task starts
one. Set a monthly limit in your Apify account as well.

**When something goes wrong** the run turns red, and GitHub emails you: a source that can't
be read, a refresh that doesn't finish, an alert that can't be sent. Sources without a
matching job are only a warning. Each run shows a table with what every source brought.

> ⏰ GitHub starts these runs up to some hours late. That does no harm, only the alert
> emails arrive later.
>
> Scheduled workflows in a **public** repo are switched off after **60 days without a
> commit**. The server then still refreshes the free sources by itself, but only when
> somebody visits. Push anything (or enable them again in the Actions tab).

**Get told when refreshes stop.** A switched-off workflow can't report itself, so let
something outside GitHub ask once a day. At [cron-job.org](https://cron-job.org) (free),
make a job for `https://<your-api>.onrender.com/api/health/catalogue`, every day at 18:00
and 18:05, with an email after **2 failures in a row**. The first call may only wake the
server, because cron-job.org waits 30 seconds at most. The second one gets the answer:
`503` when half of the sources haven't been read for two days, with their names. The call
also helps by itself: a server that wakes up with an old list starts a refresh.

Don't ask every few minutes, as many uptime monitors do. This address reads the database,
which could then never sleep, and Neon's free hours would run out before the month does.

## 8. Email: job alerts and forgotten passwords (optional)

Until this is set up, the site offers neither email alerts nor "Forgot password?".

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
   both. Make an alert for yourself: the first email asks you to confirm your address.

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
| A push doesn't go live | its checks on GitHub have failed or are still running (**Actions → CI**) |
| The `alerts` run fails | the mail settings are wrong, or the port is blocked (use 2525); the reason is in Render's log |
| The `refresh` run names a source every day | its job board has moved: look for the new address on the company's career page and change `ingestion/portals.py` |
| First request very slow | free instance waking from sleep — expected |
