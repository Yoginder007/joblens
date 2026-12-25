# JobLens — Résumé-to-Roles Matching Platform

> Upload a résumé and JobLens surfaces the roles that actually fit — ranked by a
> two-pass engine combining **pgvector semantic similarity** with skill overlap,
> across multiple live career portals.

**🔗 Live demo:** [joblens-match.vercel.app](https://joblens-match.vercel.app) · **API + Swagger docs:** [joblens-api-xi3l.onrender.com/api/docs](https://joblens-api-xi3l.onrender.com/api/docs)

`FastAPI` · `SQLAlchemy 2.0` · `PostgreSQL + pgvector` · `Celery` · `Next.js 16` · `Tailwind v4` · `TypeScript`

> ℹ️ The backend runs on a free Render instance that sleeps after ~15 min idle.
> Cold starts show an **animated waking screen** while the app retries in the
> background — content appears by itself once the server is up (~30–50 s).

📚 **Docs:** [Architecture](ARCHITECTURE.md) · [API reference](API.md) · [Deployment guide](DEPLOY.md) · [Contributing](CONTRIBUTING.md)

---

## Screenshots

**Browse: every open job, with its details beside the list**

![The list of open jobs with a search field, and the details of the chosen job](docs/screenshots/browse.png)

**Filters that say how many jobs are behind each choice**

![Filters for role, experience, work model and job type with their numbers](docs/screenshots/filters.png)

**Matches: a score for each job, the skills you have, and the ones it asks for besides**

![The matches for a résumé, best first, with scores and skills](docs/screenshots/matches.png)

---

## What it does

- **Résumé upload → profile → vector.** **Gemini Flash** reads the PDF's text and returns
  a structured profile (title, years of experience, skills, fields of work, a short
  summary). When it can't be reached, simple rules step in. The profile becomes a vector
  with **Gemini embeddings (`gemini-embedding-001`)**: résumés as *queries*, jobs as
  *documents*, cut to 384 dimensions so they fit the free hosting tier.
- **Two match modes.** **Smart Match** is 0.6 × similar text + 0.4 × shared skills.
  **Direct Filter** looks at the skills only. Both leave out jobs that ask for clearly
  more experience, score *every* job that passes the filters, and explain each score in a
  sentence. [How the score works](ARCHITECTURE.md#3-the-matching-engine)
- **One spelling for skills and places.** `JS` = JavaScript, `k8s` = Kubernetes,
  Bangalore = Bengaluru, Gurgaon = Gurugram: in résumés, jobs and the search.
- **Only engineering jobs in India, with honest facts.** Every title is sorted into a role
  (Backend, Data, DevOps/SRE, ML/AI, …) and other jobs are left out. What a posting doesn't
  say, such as the years it asks for or remote work, is shown as unknown and never made up.
- **Real jobs from live sources.** The boards of Indian and global companies (Greenhouse,
  Lever, Amazon), the Adzuna search, and LinkedIn and Indeed through Apify (paid, at most
  once a week). Every job keeps the link to its original posting.
- **Filters with numbers.** Role, years of experience, work model, job type, date, company
  and career portal, each choice with its number of open jobs. "Browse" and "Match" share
  them. They stand in the web address, so a link shows the same list, a reload keeps it,
  and the Back button undoes the last step.
- **Job alerts.** Save a search with your résumé and get only the *new* matches,
  daily or weekly, by email (confirmed address, one-click stop) or as a signed
  webhook call. Nothing is sent twice, and nothing counts as sent until it was.
- **Your data stays yours.** The file is deleted once it has been read. One click deletes
  an account, or a guest's visit, with everything in it. After 30 days a guest's visit is
  deleted automatically, unless it has a job alert.
- **Always up to date.** A daily refresh adds new jobs and closes the ones that have left
  their company's board. GitHub Actions starts it; when that fails to happen, the server
  notices and starts it by itself.
- **Dates that mean what they say.** "Posted" filters, sorting and job cards use
  the date the source published the job (or the day it was first listed, when the
  source gives none), never the day of our last refresh.

## Architecture

```
Next.js 16 (Vercel)  ──HTTPS──▶  FastAPI (Render)  ──▶  PostgreSQL + pgvector (Neon)
  App Router, Tailwind v4,           domain-driven           exact vector
  bearer-token session in            services + Celery        distances
  localStorage                       workers (alerts)
```

**Backend is domain-driven** — each domain (`candidates`, `resumes`, `jobs`,
`matching`, `subscriptions`, `ingestion`, `health`) is a self-contained
`models · schemas · repository · service · router` slice. A dialect-aware type
layer (`core/types.py`) lets the *same* models run on Postgres (prod) and SQLite
(local dev) with no `if`-branching.

```
backend/app/
  core/        config · database · types (GUID/JSONType/Vector) · security · ratelimit · exceptions
  domains/<x>/ models · schemas · repository · service · router
  services/    embedding (pluggable provider) · résumé parsing · skills · roles · places · job texts
  workers/     celery app · tasks · beat schedules
backend/alembic/   migrations own the Postgres schema
scripts/           maintenance.py (what GitHub Actions runs each day) · seed_local.py
frontend/src/
  app/         pages: / (browse) · /match · /email (links in our emails) · theme
  components/  filters · job list and details · résumé form · matches · alerts · account
  lib/         API client · filters and web address · login · match flow · is the server awake?
```

## What this project demonstrates

- **System design:** clean layering, a repository pattern, race-safe upserts
  (`INSERT … ON CONFLICT`), and a single schema that targets two databases.
- **Applied ML/IR:** real Gemini embeddings with asymmetric task types
  (query vs document), vector search with pgvector that scores every job passing
  the filters, and a transparent, weighted scoring function — behind a pluggable provider so
  tests/CI run fully offline on deterministic vectors.
- **Production thinking:** Alembic-owned schema, env-driven config with a
  production-secret guard, logins that reach only the person's own data
  (Argon2id, hashed tokens with an end date), rate limits per visitor, uploads
  read in a separate process with hard limits, SSRF-guarded webhook destinations,
  an async SSE status stream, a refresh that recovers by itself, and a memory-aware deploy
  (API-based embeddings instead of a local model) for free-tier hosting.
- **Frontend craft:** light or dark like the visitor's device, with one set of colour names and
  enough contrast in both, everything usable with the keyboard and on a small phone,
  live résumé status (SSE), a waking screen for the sleeping free server after which the
  page goes on by itself, and restrained motion that respects `prefers-reduced-motion`.

## Run locally (no Docker required)

```powershell
# Backend — SQLite + in-process tasks + deterministic embeddings
cd backend
pip install -r requirements-dev.txt
python ../scripts/seed_local.py     # seed real, URL-bearing jobs (free sources; --all adds paid)
./run_local.ps1                     # http://localhost:8000/api/docs

# Frontend
cd frontend
npm install
npm run dev                         # http://localhost:3000
```

The committed production stack (Postgres + pgvector + Redis/Celery) also runs
end-to-end via `docker compose up`.

## Tests

```bash
cd backend && pytest
cd frontend && npm run lint && npm test && npm run build
```

## Deployment (free tier)

Hosted across three free services — see [DEPLOY.md](DEPLOY.md) for the
step-by-step guide:

| Layer | Host | Notes |
|-------|------|-------|
| Database | **Neon** | free Postgres **with pgvector** |
| Backend | **Render** | free web service; `render.yaml` blueprint included |
| Frontend | **Vercel** | free Next.js hosting |

---

Built by [Yoginder](https://github.com/Yoginder007).
