# Architecture

This document explains how JobLens is structured and *why* — the design
decisions, trade-offs, and the data flow end to end.

## 1. System overview

```
┌────────────────────┐      HTTPS / JSON       ┌─────────────────────────┐
│  Next.js 16 (Vercel)│ ───────────────────────▶│   FastAPI  (Render)      │
│  App Router · TSX   │ ◀───────────────────────│   domain-driven services │
│  Tailwind v4        │   Bearer-token auth      │   + Celery workers       │
└────────────────────┘                          └───────────┬─────────────┘
                                                             │ SQLAlchemy 2.0
                                                             ▼
                                              ┌─────────────────────────────┐
                                              │ PostgreSQL + pgvector (Neon) │
                                              │ exact vector distances       │
                                              └─────────────────────────────┘
        External job sources ───▶ refresh ───▶ jobs table (+ vectors)
        (Greenhouse · Lever · Amazon · Adzuna · LinkedIn/Indeed via Apify)
```

Three independently deployable tiers, connected only by HTTP and a database URL.
Each can be scaled, redeployed, or swapped without touching the others.

## 2. Backend: domain-driven design

The backend is organised by **business domain**, not by technical layer. Each
domain is a self-contained vertical slice:

```
backend/app/domains/<domain>/
  models.py       SQLAlchemy ORM (tables)
  schemas.py      Pydantic request/response contracts
  repository.py   all data-access / query logic (the only place that touches the DB session for reads/writes)
  service.py      business logic, transaction boundaries (pure of HTTP concerns)
  router.py       FastAPI routes (HTTP in, schema out — thin)
```

Domains: `candidates`, `resumes`, `jobs`, `matching`, `subscriptions`,
`ingestion`, `health`.

**Why this layout.** A new engineer can open one folder and understand a whole
feature without spelunking across `models/`, `views/`, `serializers/` trees. It
also enforces dependency direction: `router → service → repository → model`.
Routers never write SQL; services never parse HTTP.

### Cross-cutting core (`app/core/`)
- **`config.py`** — `pydantic-settings`, env-driven, with a production-secret
  guard (`model_validator`) that refuses to boot with default secrets when
  `ENVIRONMENT=production`, and normalizes managed `postgres://` URLs to the
  psycopg2 driver.
- **`types.py`** — dialect-aware `GUID` / `JSONType` / `Vector` column types.
  This is the key abstraction that lets the **same ORM models** run on
  PostgreSQL (prod, native `uuid`/`jsonb`/`vector`) and SQLite (local dev,
  `char(36)`/`json`) with **no `if dialect == ...` branching in models**.
- **`security.py`** — admin key, login tokens (only their SHA-256 is stored) and
  passwords (Argon2id; older scrypt hashes are renewed at the next login).
- **`ratelimit.py`** — sliding-window limits per visitor, kept in memory because
  one small process serves everything.
- **`middleware.py`** — security headers, and a JSON answer for unexpected errors
  that the browser can read.
- **`exceptions.py`** — domain exceptions mapped to HTTP responses centrally.
- **`database.py`** — lazy engine + session factory; every query has a time limit.

## 3. The matching engine

`app/domains/matching/service.py::calculate_match` is a **pure function**
(no DB, no I/O), so every rule below has a plain unit test.

```
Left out:       jobs that ask for more than one year above the person's experience
Skills part:    (matched × 100 + 30) / (named by the job + 1)
Text part:      similarity of résumé and job, from "unrelated" = 0 to "ideal" = 100
Smart Match:    0.6 × text + 0.4 × skills       Direct Filter: skills only
Then:           × 0.9   up to one year short of what the job asks for
                × 0.95  when the years of the job or the person aren't known
                × 0.9   posted over three months ago
```

**What isn't known counts a little, not fully and not zero.** The extra 30 in the skills
part means that five matches out of five say more than one out of one, and that a job
without any skill in its text lands between good and bad ones. A job whose vector is still
missing gets 30 for its text.

**The text part is measured.** Every model has its own numbers: with some, even a cook and
a software job are 50 % similar. So `matching/vectors.py` compares a sample of our jobs
with résumés from other professions and with ones that fit perfectly, once a month, and
puts every similarity between those two ends.

**Vectors renew themselves.** `vector_key` stores the model and the text a vector was made
from. When either changes, the vector is made again after the next refresh or server start.
Vectors of different models are never compared.

**One spelling for each skill** (`app/services/skills.py`): `JS`, `javascript` and
`java script` are the same skill in résumés, jobs and the search. Everyday words that are
also names (Go, Spring, Spark, REST) only count where the text around them is technical.
Each result explains its score in a sentence.

**One ranking for everything.** `MatchingService.rank` serves both match modes and the
job alerts: filter, score *every* job that passes, sort, then cut. Postgres computes
the cosine distance (`<=>`) for all of them and returns only the few columns a score
needs; the full jobs are loaded for the visible page alone. For thousands of jobs that
takes milliseconds. A vector index (ANN) would look at 40 neighbours and filter them
afterwards, so good matches would silently go missing. On SQLite (dev) the distance is
computed in Python.

**One filter model.** `domains/jobs/filters.py::JobFilters` describes what a person can
narrow jobs down by. Search, matches and saved alerts all use it, and it refuses unknown
names, so a filter can't get lost on the way.

## 4. Data flow: résumé → matches

```
1. POST /api/candidates            → a new guest record with its own login token
2. POST /api/resumes/upload        → check login and size, save the PDF, row=pending
                                      → task: read (own process) → parse (Gemini/regex)
                                        → embed → ready, PDF deleted
3. GET  /api/resumes/{id}/stream   → SSE status until ready (falls back to polling)
4. GET  /api/jobs/eligible?...     → hard-filter + score + rank (Smart or Direct mode)
```

The upload answers at once (`202 Accepted`) and the work happens in the background;
the client watches it over a **Server-Sent Events** stream. With `docker-compose`
a Celery worker does it. The free tier has no worker, so there a pool of three
threads does the same inside the API process.

**A PDF comes from a stranger**, and a small one can be built to need gigabytes of
memory. So `services/pdf.py` reads it in a **process of its own** with limits on
memory, time, pages and text: a harmful file only stops itself, not the server.

**Whose data?** An email typed into the guest form proves nothing, so it never opens
an existing record: each visit gets a new one. Only a password, or the token of
that very visit, does. A forgotten password is replaced with a signed link sent to the
account's address: it works once, for an hour, and ends all other logins. Deleting the
person deletes their résumés, alerts and logins with them. A guest's visit is over when
its login ends, after 30 days, because then nobody can open it any more. The server
deletes such visits after each refresh and each start, except those with a running alert.

## 5. The refresh

`app/domains/ingestion/` keeps the jobs up to date:

```
portals.py    the list of sources: company boards (Greenhouse, Lever, Amazon) and search
              engines (Adzuna; LinkedIn and Indeed through Apify, paid for each search)
scrapers.py   reads a source and translates its answer into one form
facts.py      what we find in a posting: role, skills, years, work model, places, summary
service.py    starts a refresh, saves the jobs, closes the ones that are gone
```

- **Nothing is made up.** What a posting doesn't say stays empty. A source that can't be
  read raises an error; "no answer" is never taken for "no openings". Companies without a
  public job list only appear when a search engine finds their jobs.
- **One at a time.** Each refresh is a row in `scrape_runs`, and a unique index allows only
  one that is running. The row is also the progress report, and it keeps the paid searches
  a week apart. A refresh whose server was stopped is recognised by its silence.
- **What is gone gets closed.** Jobs that are missing from a completely read company board
  are closed at once. Search engines only show the newest jobs, so there a job is closed
  after 30 days without a sign of it.
- **Better rules reach all jobs.** Jobs that weren't seen today are read again with today's
  rules at every refresh.
- **Each job once.** A company's own board wins over the search engines, and the same
  opening posted several times becomes one job.
- **It looks after itself.** GitHub Actions starts the daily refresh. When that hasn't
  happened for two days, the server starts one by itself the next time it wakes up.

**Places** (`services/places.py`, table `job_places`): every job is filed under its cities
in one spelling, plus `India` and `Remote`, so "Bangalore, Karnataka" and "Bengaluru /
Pune" are both found with "bengaluru". The company boards list jobs from all over the
world; only those in India are kept.

## 6. Job alerts

`SubscriptionService.run_due` runs once a day and sends daily and weekly alerts:

- **Due, then claimed.** An alert is due when its last run is long enough ago. Each run
  first claims it with one `UPDATE … WHERE still due`, so a repeated or parallel call
  sends nothing twice.
- **Sent means accepted.** Jobs count as delivered only after the mail server or the
  webhook has taken them. When that fails, the claim is undone and the next call tries
  again.
- **Only to people who asked.** Emails go to the person's own address after they have
  clicked a signed link sent there, and every email can stop its alert with one click.
- **Webhooks** are signed (Standard Webhooks). The server resolves the host itself,
  refuses anything that isn't a public address, and connects to exactly the address it
  checked.

## 7. The website

Three prepared (static) pages: `/` lists all open jobs, `/match` leads from a résumé to its
matches, and `/email` is where the links in our emails end. All data comes from the API.

- **The web address holds what the visitor has chosen** (`lib/filters.ts`, `lib/address.ts`):
  filters, sorting, page and the open job. Reload, links and the Back button work without
  any extra code, and both lists read their filters from the same place.
- **One hook asks** (`lib/useAnswer.ts`). An answer that arrives after the question has
  changed is ignored, so a slow old search can't replace a newer one. Public answers are
  kept for a minute or more, and the next page is loaded ahead.
- **The match flow lives above the pages** (`lib/useMatchFlow.ts`), so a visit to "Browse"
  loses nothing. A résumé that has been read before shows its matches at once.
- **The free server sleeps.** `lib/server.ts` asks until it answers. Reading calls that failed
  meanwhile wait for that and are then repeated; what somebody has typed stays.
- **What is typed early stays** (`lib/useEarlyInput.ts`). On a slow phone the page can be seen
  seconds before its scripts are there. React would empty the fields then, so it is told what
  they hold. Enter in the keyword field needs no script at all (the field is called `q`, as in
  the address).

## 8. Schema ownership & migrations

Alembic **owns** the Postgres schema (`backend/alembic/`). The first migration
also runs `CREATE EXTENSION IF NOT EXISTS vector`. A migration runs while the previous
version still serves visitors, so it only adds or loosens things. Local SQLite dev
bootstraps tables directly on startup — migrations are a Postgres concern only.

## 9. Notable trade-offs

| Decision | Why | Trade-off |
|----------|-----|-----------|
| Gemini API embeddings in prod (`gemini-embedding-001`) | `sentence-transformers`+torch needs >512 MB; free tier has 512 MB — an HTTP call needs ~0 | Real semantic vectors with no local model: résumés embed as `RETRIEVAL_QUERY`, jobs as `RETRIEVAL_DOCUMENT`, MRL-truncated to 384 dims + re-normalised so the pgvector schema stays provider-agnostic. After a switch all vectors renew themselves, in batches that respect the free limits |
| Eager Celery in prod | avoids a paid Redis instance | no distributed worker pool in the demo (fine at demo scale); a GitHub Actions timetable starts the refresh and the alerts through key-protected endpoints (`scripts/maintenance.py`) |
| LLM résumé parsing (Gemini Flash, JSON-schema output) with regex fallback | structured extraction beats keyword regex on any layout | parsing degrades gracefully offline/over-quota — `parsed_data.parser` records which engine produced each result |
| Dialect-aware types vs. two model sets | one source of truth for models | a thin custom `TypeDecorator` layer to maintain |
| Login tokens in `localStorage`, one row per login | works across the two domains (Vercel, Render) without cookies; logins end after 30 days or on log-out | a script injected into the site could read the token, so the site sets a content policy |

## 10. Testing

- **Backend:** `pytest` over the pure parts (score, skills, places, texts) and, over
  HTTP, accounts, uploads, search, matches, the refresh and alerts. Outside services are
  replaced (alerts go to a small mail server inside the tests), so no network, key or
  model is needed. The tests run on
  SQLite, or on Postgres when `TEST_DATABASE_URL` is set; there they also run every
  migration on data as older versions left it.
- **Frontend:** `npm run lint`, `npm test` (filters, web address and small texts) and
  `npm run build` (type-checks the whole tree).
- **CI:** GitHub Actions runs the backend tests on both databases, and the
  frontend checks.
