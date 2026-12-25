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
        External job sources ───▶ ingestion ───▶ jobs table (+ embeddings)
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
(no DB, no I/O) — trivially unit-testable.

```
Pass 1 — Hard filter:  candidate_years >= job.required_experience   (else rejected)
Pass 2 — Score:
   semantic      = cosine(resume_vec, job_vec) mapped to 0–100
   skill_overlap = |matched canonical skills| / |required canonical skills| × 100
   Smart Match   = 0.6 × semantic + 0.4 × skill_overlap
   Direct Filter = skill_overlap            (semantic dropped on purpose)
```

**Alias-aware skills** (`app/services/skills.py`): both résumé and job skills are
normalized to canonical tokens via a curated synonym map, so `JS`, `javascript`,
and `java script` collapse to one skill before overlap is computed. Results carry
canonical display names and a generated "why matched" explanation.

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
that very visit, does.

## 5. Ingestion

`app/domains/ingestion/` fetches from multiple providers behind one normalized
schema, selected per portal by an `ats` key in a single registry and split into
two **cost tiers**:

- **Free (refreshed daily):** Greenhouse & Lever public board APIs, Amazon
  search.json (queried per major city for coverage), the Adzuna aggregator
  (skipped when keys are unset). Companies without a public API are not faked:
  their openings appear only when an aggregator returns them.
- **Paid (refreshed weekly):** LinkedIn and Indeed via **Apify** pay-per-result
  actors. These are throttled in-app — a `scrape_runs` ledger guards them to one
  run per 7 days (override with `force`) and `APIFY_MAX_ITEMS` caps results
  billed per run. The GitHub Actions cron drives the free tier nightly and the
  paid tier weekly.

A flexible field-mapper tolerates the differing JSON shapes the various actors
return, and a stable `source_id` (provider id, or a hash of the apply URL) means
re-ingestion upserts rather than duplicates.

Upserts are **race-safe**: on Postgres, `INSERT … ON CONFLICT (source, source_id)
DO UPDATE` keeps the catalogue idempotent under concurrent ingestion; SQLite uses
a check-then-write equivalent — both behind one shared, dialect-aware `upsert()`.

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

## 7. Schema ownership & migrations

Alembic **owns** the Postgres schema (`backend/alembic/`). The first migration
also runs `CREATE EXTENSION IF NOT EXISTS vector` and builds the HNSW index.
Local SQLite dev bootstraps tables directly on startup — migrations are a
Postgres concern only.

## 8. Notable trade-offs

| Decision | Why | Trade-off |
|----------|-----|-----------|
| Gemini API embeddings in prod (`gemini-embedding-001`) | `sentence-transformers`+torch needs >512 MB; free tier has 512 MB — an HTTP call needs ~0 | Real semantic vectors with no local model: résumés embed as `RETRIEVAL_QUERY`, jobs as `RETRIEVAL_DOCUMENT`, MRL-truncated to 384 dims + re-normalised so the pgvector schema stays provider-agnostic. Provider switches re-vector everything via key-protected `POST /api/reembed` (batched, rate-limit-aware) |
| Eager Celery in prod | avoids a paid Redis instance | no distributed worker pool in the demo (fine at demo scale); Beat schedules are driven by a GitHub Actions cron hitting key-protected `/api/maintenance/*` + background `/api/ingest` endpoints |
| LLM résumé parsing (Gemini Flash, JSON-schema output) with regex fallback | structured extraction beats keyword regex on any layout | parsing degrades gracefully offline/over-quota — `parsed_data.parser` records which engine produced each result |
| Dialect-aware types vs. two model sets | one source of truth for models | a thin custom `TypeDecorator` layer to maintain |
| Login tokens in `localStorage`, one row per login | works across the two domains (Vercel, Render) without cookies; logins end after 30 days or on log-out | a script injected into the site could read the token, so the site sets a content policy |

## 9. Testing

- **Backend:** `pytest` over the pure parts (matching, skills, URL parsing) and,
  over HTTP, accounts, uploads, limits, alerts and the maintenance endpoints. Outside
  services are replaced (alerts go to a small mail server inside the tests), so no
  network, key or model is needed. The tests run on
  SQLite, or on Postgres when `TEST_DATABASE_URL` is set; there they also run every
  migration on data as older versions left it.
- **Frontend:** `npm run lint` + `npm run build` (type-checks the whole tree).
- **CI:** GitHub Actions runs the backend tests on both databases, and the
  frontend checks.
