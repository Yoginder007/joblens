# API Reference

Base URL (production): `https://joblens-api-xi3l.onrender.com`
Interactive Swagger UI: [`/api/docs`](https://joblens-api-xi3l.onrender.com/api/docs) ·
ReDoc: `/api/redoc`

## Authentication

Résumé, matching and alert endpoints (🔒) only reach the signed-in person's own
data. Signing up, logging in and starting a guest visit each return an
`access_token`. Send it with every request:

```
Authorization: Bearer <access_token>
```

A token works for 30 days, or until you log out with it. One person can have
several at the same time, for example on a laptop and a phone.

Admin endpoints (adding jobs, maintenance) take the `X-API-Key` header instead. They
aren't listed in the Swagger docs.

## Limits

| What | Limit |
|------|-------|
| Log in, sign up | 10 a minute, each |
| Wrong passwords for one email | 10 in 15 minutes |
| Guest visits | 20 a minute |
| Uploads | 6 a minute, 10 MB each |
| Matching, alerts | 30 a minute, each |
| Browsing, account and résumé status | 120 a minute, each |
| Any other request body | 1 MB |

They count per visitor. Above them the answer is `429` with a `Retry-After`
header, or `413` when the body is too large.

---

## Accounts

Passwords are stored as Argon2id hashes. An email is trimmed and lower-cased, so
its spelling doesn't matter.

### `POST /api/auth/signup`
```jsonc
// request
{ "email": "you@example.com", "full_name": "Your Name", "password": "min-8-chars" }
// 201 — { id, email, full_name, created_at, access_token }
```
`409` if an account with that email already exists. A guest who sends their own
token along, and signs up with the email of that visit, keeps their résumé and
alerts. Without that token the new account starts empty: the email alone proves
nothing.

### `POST /api/auth/login`
```jsonc
{ "email": "you@example.com", "password": "•••" }   // 200 → { …, access_token }
```
`401` on a wrong email or password. The answer, and the time it takes, are the
same in both cases. Other logins of the same person stay valid.

### `POST /api/auth/logout`  🔒
Ends the login whose token is sent. `204`.

---

## Candidates

### `POST /api/candidates`  (guest)
Start a visit without a password. Every call makes a new record, also for an email
that is known already, so nobody can open someone else's data by typing their
address.

```jsonc
{ "email": "you@example.com", "full_name": "Your Name" }
// 201 — { id, email, full_name, created_at, access_token }
```

### `GET /api/candidates/me`  🔒
Returns the authenticated candidate. `401` without a valid token.

---

## Résumés

### `POST /api/resumes/upload`  🔒
`multipart/form-data` with a `file` field (PDF, up to 10 MB). Returns `202` at
once; the résumé is read in the background and the file is then deleted. Uploading
the same file again returns the résumé that is already there.

```jsonc
{ "id": "uuid", "candidate_id": "uuid", "file_name": "resume.pdf", "status": "pending" }
```

### `GET /api/resumes/{id}`  🔒
Poll for status: `pending → processing → embedding → ready` (or `failed`, with a
reason in `error` that can be shown to the person). When `ready`, includes
`parsed_data` (experience, skills, title).

### `GET /api/resumes/{id}/stream`  🔒
Server-Sent Events with the status until it is `ready` or `failed`: one connection
instead of polling. The token goes into the header as everywhere else, so browsers
need `fetch` here (`EventSource` can't send headers). The site falls back to
polling when the stream is unavailable.

### `GET /api/resumes`  🔒
Your résumés, newest first.

### `DELETE /api/resumes/{id}`  🔒
Deletes a résumé, everything read from it, and the alerts that use it. `204`.

---

## Jobs & search (public)

### `GET /api/jobs/search`
Faceted search. Query params (all optional):

| param | type | notes |
|-------|------|-------|
| `q` | string | free-text over title + description |
| `location` | csv | multi-location OR; a **country** name expands to all its cities |
| `work_model` | enum | `remote` · `hybrid` · `on-site` |
| `job_type` | enum | `full-time` · `contract` · `internship` |
| `industry` | string | |
| `experience_min` / `experience_max` | int | |
| `salary_min` / `salary_max` | int | |
| `posted_within_days` | int | 1–365; uses the source's posting date, or the first-listed date when there is none |
| `companies` | csv | filter to specific companies |
| `sources` | csv | filter to specific portals |
| `sort_by` | enum | `date` · `relevance` · `salary` |
| `include_facets` | bool | aggregated counts per filter dimension |
| `limit` / `offset` | int | pagination (limit ≤ 300) |

Returns `{ total, jobs[], facets }`.

### `GET /api/jobs/recent`
Recent active jobs (`days`, `source`, `location`, `limit`).

### `GET /api/jobs/options`
Distinct filter values from live data: `locations`, `countries`, `industries`,
`titles`, `companies`, `sources`, `work_models`, `job_types`. Powers the UI
dropdowns so users only pick values that return results.

### `GET /api/portals`
Configured career portals with `{ company, careers_url, live, ats }`.

### `GET /api/boards`
Integrated job-board directory.

---

## Matching  🔒

### `GET /api/jobs/eligible`
Jobs the candidate qualifies for (experience hard-filter), scored + ranked.

| param | notes |
|-------|-------|
| `resume_id` | required |
| `location`, `title_keyword`, `experience_min`, `max_experience`, `work_model`, `job_type`, `posted_within_days`, `sources` | filters |
| `match_mode` | `semantic` (default) or `direct` |
| `limit` | ≤ 200 |

`semantic` → `0.6×semantic + 0.4×skills`; `direct` → skill overlap only.
Each result carries `match_score`, `semantic_similarity`,
`skill_match_percentage`, `matched_skills[]` (with `found_in_resume`), and a
human-readable `reasoning`.

### `GET /api/jobs/matches`
Vector ANN + scalar filters, grouped by company; persists results to
`job_matches`.

---

## Subscriptions (continuous alerts)  🔒

| method | path | purpose |
|--------|------|---------|
| `POST` | `/api/subscriptions` | subscribe a résumé to ongoing alerts (filters, frequency, channel) |
| `GET` | `/api/subscriptions` | list the candidate's subscriptions |
| `DELETE` | `/api/subscriptions/{id}` | deactivate |

A scheduled worker scores each subscription against current jobs, dedupes
against past deliveries, and pushes only the **new** matches.

---

## Ingestion

### `POST /api/scraper-webhook`  (`X-API-Key`)
Bulk upsert jobs `{ source, jobs[] }` — race-safe on `(source, source_id)`.

### `POST /api/ingest`  (`X-API-Key`)
Trigger fetch + upsert. Body: `{ companies?, tier?, force?, background? }`. With
`companies` empty, `tier` selects the cost tier — `"free"` (ATS /
Adzuna), `"paid"` (Apify LinkedIn/Indeed, weekly-guarded), or `"all"`. `force`
overrides the weekly paid-scrape guard; `background: true` runs it as a task
(poll `GET /api/ingest/status`, which also names the sources that `failed` or came
back `empty`).

### Scheduled ops  (`X-API-Key`)
Driven by the GitHub Actions cron: `POST /api/maintenance/stale` (deactivate jobs
not re-seen in N days), `POST /api/maintenance/alerts?frequency=` (run alert
subscriptions), and `POST /api/reembed` (re-embed all vectors after a provider
switch — background; poll `GET /api/reembed/status`).

---

## Health

### `GET /api/health`
`{ status, service, version, commit, database, active_jobs, candidates, ready_resumes, last_refreshed_at }`.
`commit` is the version of the code that is running.

### `GET /api/health/catalogue`
`{ status, last_refreshed_at }` — `200` while jobs are being refreshed, `503` once
the last refresh is over two days old. Point an uptime monitor at it.
