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
| Log in (also with a link from an email), sign up | 10 a minute, each |
| Wrong passwords for one email | 10 in 15 minutes |
| Links sent to one email address | 5 an hour |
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

### `POST /api/auth/forgot-password`
`{ "email": "you@example.com" }` sends a link for choosing a new password. The answer is
always `202`, also when nobody has this address, so it tells nothing about who has an
account. `409` when the server can't send emails (`email_alerts` in `/api/health`).

### `POST /api/auth/reset-password`
`{ token, password }` with the token from that link sets the new password and logs in
(`200 → { …, access_token }`). All other logins of this person end. The link works once,
and for one hour; after that the answer is `422`.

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

The visit ends with its token, after 30 days. Then it is deleted, unless it has a
running alert.

### `GET /api/candidates/me`  🔒
Returns the authenticated candidate. `401` without a valid token.

### `DELETE /api/candidates/me`  🔒
Deletes the person, an account or a guest, with all their résumés, alerts and logins.
`204`. There is no way back.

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
`parsed_data` (title, years of experience, skills, summary). `parser` in it says who
read the résumé: `gemini`, or `regex` when Gemini couldn't be reached and only simple
rules were used.

### `PATCH /api/resumes/{id}`  🔒
`{ "total_years_experience": 4.5 }` corrects the years that were read from the résumé
(0 to 40, or `null` for "not known"). They decide which jobs fit. Returns the résumé.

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
(`?location=Pune&location=Remote`), and any one of its values has to fit.
An unknown parameter is refused with `422`, so a typo can't show unfiltered jobs.

| param | type | notes |
|-------|------|-------|
| `q` | string | every word has to be in the title, company, skills or description, as a whole word: `java` doesn't find JavaScript, but `k8s` finds Kubernetes; the first 12 words count |
| `location` | list | a place in any spelling (`Bangalore` and `Bengaluru` are the same), `India` or `Remote` |
| `work_model` | string | `remote` · `hybrid` · `on-site` |
| `job_type` | string | `full-time` · `part-time` · `contract` · `internship` |
| `roles` | list | role categories, e.g. `Backend` |
| `sources` / `companies` | list | portals / employers |
| `experience_min` / `experience_max` | int | years, 0–50 |
| `experience_unknown` | bool | with one of the two above: also jobs that don't say how many years they ask for |
| `posted_within_days` | int | 1–365; uses the source's posting date, or the first-listed date when there is none |
| `salary_min` / `salary_max` | int | only finds jobs that state their pay |
| `sort_by` | string | `date` (default) · `relevance` · `salary` |
| `include_facets` | bool | number of jobs per filter value |
| `limit` / `offset` | int | paging, `limit` ≤ 100 |

Returns `{ total, jobs[], facets }`. A job says only what its source says: whatever is
missing there (years, work model, type, pay) is `null`. `summary` holds the first
sentences; the full text comes with the single job. `facets` counts the jobs behind each
choice as if that filter were still empty.

### `GET /api/jobs/{id}`
One job with its full description, also when it is closed (`is_active: false`).

### `GET /api/jobs/options`
What there is to choose from among the open jobs: `total`, `places` (`{ name, also, jobs }`,
most jobs first; `also` holds older names of a city), `companies`, `keywords`, `sources`, `roles`, `work_models`, `job_types`.

### `GET /api/portals`
The sources: `{ company, careers_url, group, jobs, live }`. `group` is `india`, `global`
or `aggregator`; `live` means that it has open jobs right now.

---

## Matching  🔒

### `GET /api/jobs/eligible`
The jobs that fit a résumé, best match first. Every job that passes the filters gets its
score before the list is cut. Jobs that ask for more than one year above the person's
experience are left out.

| param | notes |
|-------|-------|
| `resume_id` | required |
| all filters of the search | same names, same meaning |
| `match_mode` | `semantic` (default) or `direct` |
| `limit` / `offset` | paging, `limit` ≤ 200 |

`semantic` → 0.6 × similar text + 0.4 × shared skills; `direct` → skills only.
[ARCHITECTURE.md](ARCHITECTURE.md#3-the-matching-engine) explains the score.
Returns `{ resume_id, candidate_experience_years, total_eligible, eligible_jobs[] }`.
Each job carries `match_score`, `semantic_similarity` (`null` until its text is
compared), `skill_match_percentage`, `matched_skills[]` (with `found_in_resume`), and a
`reasoning` in plain words.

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

## Refresh and admin  (`X-API-Key`)

### `POST /api/ingest`
Refresh the jobs in the background: `{ companies?, tier?, force? }`.

- `tier`: `free` (default: company boards and Adzuna), `paid` (LinkedIn and Indeed, which
  cost money for every search) or `all`.
- `companies`: only these sources instead.
- Paid sources that were searched less than a week ago are left out and listed in
  `too_early`, unless `force` is `true`.

`202 { state: "running", sources, too_early }`, `200` when there is nothing to do, `409`
while another refresh is running.

### `GET /api/ingest/status`
The latest refresh: `state` (`never`, `running`, `done`, `failed`, or `stopped` when its
server was restarted), and in `results` for each source what was `read`, `found` (kept),
`inserted`, `updated`, `closed` and `skipped`, and the `problem` if there was one.
`outdated_vectors` is the number of jobs whose text still has to be turned into a vector.

### `POST /api/scraper-webhook`
Jobs from a scraper of your own: `{ source, jobs[] }`, up to 300 at once. A job needs
`source_id`, `title`, `company` and an `http(s)` `job_url`. Sending it again updates it.

### `POST /api/maintenance/alerts`
Sends the job alerts that are due and returns how many were `sent` and `failed`.

---

## Health

### `GET /api/health`
`{ status, service, version, commit, database, email_alerts, active_jobs, last_refreshed_at, outdated_vectors }`,
with `503` when the database can't be reached. `commit` is the version of the code that is
running; `email_alerts` says whether the server can send emails. The numbers are up to a
minute old.

### `GET /api/alive`
`200` as long as the server runs, without asking the database. For Render's own check.

### `GET /api/health/catalogue`
`{ status, last_refreshed_at, old_sources }`: `200` while jobs are being refreshed, `503`
once half of the sources haven't been read for two days (nine days for the paid ones).
Let something outside ask it once a day, not every few minutes: it keeps the database awake
([DEPLOY.md, step 7](DEPLOY.md#7-the-daily-refresh-and-what-it-costs)).

### `GET /api/health/totals`  (`X-API-Key`)
`{ candidates, ready_resumes }`
