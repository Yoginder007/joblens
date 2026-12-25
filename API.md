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
Search with filters. All are optional. A list repeats its name
(`?location=Pune&location=Delhi, India`), and any one of its values has to fit.
An unknown parameter is refused with `422`, so a typo can't show unfiltered jobs.

| param | type | notes |
|-------|------|-------|
| `q` | string | text in the title or description |
| `location` | list | a **country** name stands for all its cities |
| `work_model` | string | `remote` · `hybrid` · `on-site` |
| `job_type` | string | `full-time` · `part-time` · `contract` · `internship` |
| `industry` | string | |
| `roles` | list | role categories, e.g. `Backend` |
| `sources` / `companies` | list | portals / employers |
| `experience_min` / `experience_max` | int | years, 0–50 |
| `posted_within_days` | int | 1–365; uses the source's posting date, or the first-listed date when there is none |
| `salary_min` / `salary_max` | int | |
| `sort_by` | string | `date` (default) · `relevance` · `salary` |
| `include_facets` | bool | number of jobs per filter value |
| `limit` / `offset` | int | paging, `limit` ≤ 100 |

Returns `{ total, jobs[], facets }`.

### `GET /api/jobs/options`
Distinct filter values from live data: `locations`, `countries`, `industries`,
`titles`, `companies`, `sources`, `work_models`, `job_types`. Powers the UI
dropdowns so users only pick values that return results.

### `GET /api/portals`
Configured career portals with `{ company, careers_url, live, ats }`.

---

## Matching  🔒

### `GET /api/jobs/eligible`
The jobs that fit a résumé, best match first. Every job that passes the filters and
the experience check gets its score before the list is cut.

| param | notes |
|-------|-------|
| `resume_id` | required |
| all filters of the search | same names, same meaning |
| `match_mode` | `semantic` (default) or `direct` |
| `limit` / `offset` | paging, `limit` ≤ 200 |

`semantic` → `0.6×semantic + 0.4×skills`; `direct` → skill overlap only.
Returns `{ resume_id, candidate_experience_years, total_eligible, eligible_jobs[] }`.
Each job carries `match_score`, `semantic_similarity`, `skill_match_percentage`,
`matched_skills[]` (with `found_in_resume`), and a human-readable `reasoning`.

---

## Job alerts

New jobs that fit a résumé and its filters, once a day or once a week. An alert starts
with jobs listed after it was made, and never sends the same job twice.

### `POST /api/subscriptions`  🔒
`{ resume_id, filters?, min_score?, frequency?, channel?, destination? }`

- `filters`: the filters of the search, e.g. `{ "roles": ["Backend"], "location": ["Pune, India"] }`.
- `frequency`: `daily` (default) or `weekly`.
- `channel`: `email` (default) goes to your own address, after you have clicked the
  link that this call sends there. `webhook` needs an `https://` address in
  `destination`; the reply then holds a `signing_secret`, which is shown only once.

`409` when you already have this alert, have ten of them, or when the server can't
send emails (`email_alerts` in `/api/health`).

### `GET /api/subscriptions`  🔒 · `DELETE /api/subscriptions/{id}`  🔒
Your running alerts, and stopping one (`204`). `confirmed: false` means that the
email address still waits for its confirmation.

### `POST /api/subscriptions/stop?token=…`
Stops an alert with the token from its emails, without a login. `204`.

### `POST /api/auth/confirm-email` · `POST /api/auth/confirm-email/send`  🔒
Confirm an address with the token from the link (`{ token }`), or send that link again.

### Webhook calls
`POST` with `{ subscription_id, matches: [{ job_id, title, company, location, job_url, match_score }] }`.
Answer with any `2xx`; everything else is tried again the next day. Calls are signed
the [Standard Webhooks](https://www.standardwebhooks.com) way (`webhook-id`,
`webhook-timestamp`, `webhook-signature`), so its libraries can check them with your
`signing_secret`.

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
not re-seen in N days), `POST /api/maintenance/alerts` (send the job alerts that are
due; returns how many were `sent` and `failed`), and `POST /api/reembed` (re-embed all vectors after a provider
switch — background; poll `GET /api/reembed/status`).

---

## Health

### `GET /api/health`
`{ status, service, version, commit, database, email_alerts, active_jobs, candidates, ready_resumes, last_refreshed_at }`.
`commit` is the version of the code that is running; `email_alerts` says whether the
server can send emails.

### `GET /api/health/catalogue`
`{ status, last_refreshed_at }` — `200` while jobs are being refreshed, `503` once
the last refresh is over two days old. Point an uptime monitor at it.
