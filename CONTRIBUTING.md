# Contributing & Development Guide

Conventions and local workflow for JobLens. Even as a solo project, it follows
team-grade practices so the codebase stays consistent and reviewable.

## Local setup

**Prerequisites:** Python 3.11+, Node 24+. No Docker required for dev.

```bash
# Backend — SQLite + in-process tasks + deterministic embeddings
cd backend
python -m venv .venv && . .venv/Scripts/activate   # (Windows) or source .venv/bin/activate
pip install -r requirements-dev.txt
python ../scripts/seed_local.py        # seed real, URL-bearing jobs
./run_local.ps1                        # → http://localhost:8000/api/docs

# Frontend
cd frontend
npm install
npm run dev                            # → http://localhost:3000
```

The full stack (Postgres + pgvector + Redis/Celery) runs with `docker compose up`,
after you copied `backend/.env.example` to `backend/.env`.

## Project layout

```
backend/app/
  core/        cross-cutting: config, db, types, security, exceptions
  domains/<x>/ vertical slices: models · schemas · repository · service · router
  services/    pure, infra-free logic (embedding, parsing, skills)
  workers/     Celery app · tasks · beat schedules
  alembic/     migrations (own the Postgres schema)
frontend/src/
  app/         App-Router pages, theme, icon
  components/  UI components
  lib/         api client · session · motion
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the *why*.

## Coding conventions

**Python**
- Keep routers thin: HTTP in → service → schema out. No SQL in routers.
- All DB access goes through a domain `repository`.
- Services raise domain exceptions (`app/core/exceptions.py`), never `HTTPException`.
- Pure logic (matching, skills, parsing) stays in `app/services/` — no DB/HTTP — so it's unit-testable.
- New schema changes = a new Alembic revision; never `create_all` on Postgres.
- Type hints everywhere; `pydantic` models at every API boundary.

**TypeScript / React**
- Components are typed; API calls go through `lib/api.ts` (single source for the contract).
- Theming is monochrome (shadcn-ui tokens — `bg-card`, `bg-muted`,
  `text-foreground`, `border-border`, …) plus legacy `--fg`/`--bg` CSS-variable
  utilities (`.glass`, `.bg-accent`, `on-accent`). **Light is the default theme.**
- Keep the company-chip, skill-chips and meta-pill primitives shared (e.g.
  `CompanyAvatar`) — don't re-roll per-card markup.
- Respect `prefers-reduced-motion`; reuse the easings in `lib/motion.ts`.

## Testing & checks (run before every commit)

```bash
# Backend
cd backend
pytest                                 # SQLite, no settings needed
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/test pytest
                                       # the same on Postgres; EMPTIES that database

# Frontend
cd frontend
npm run lint
npm run build      # also type-checks
```

CI (GitHub Actions) runs the backend tests on SQLite and on Postgres with pgvector,
plus the frontend lint and build, on every push to `main` and to `check/…` branches.

## Commit conventions

[Conventional Commits](https://www.conventionalcommits.org/):

```
feat:     a user-facing feature
fix:      a bug fix
chore:    tooling / housekeeping
docs:     documentation only
refactor: no behaviour change
test:     tests only
```

Keep commits focused; describe the *why* in the body when non-obvious.

## Branching

A push to `main` goes live on Render and Vercel. To run the checks first, push the
same commits to a `check/…` branch, and to `main` once they are green:

```bash
git push origin HEAD:check/my-change
git push origin main && git push origin --delete check/my-change
```

## Environment variables

Never commit secrets. Copy the examples and fill locally:
- `backend/.env.example` → `backend/.env`
- `frontend/.env.example` → `frontend/.env.local`

Production values are set in the host dashboards (Render / Vercel), not in the repo.
