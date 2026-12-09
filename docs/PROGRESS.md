# Progress log

## Milestone 0 — Repo scaffold
- FastAPI backend skeleton (`backend/app`), SQLAlchemy models for every table in plan section 5, JWT auth with a role-aware dependency (`require_role`), seeded admin (`admin@nirmaan.local` / `ADMIN_PASSWORD`).
- In-process job worker polling a `job` table (no Celery/Redis).
- React + TypeScript + Vite + Tailwind + TanStack Query frontend with login and app shell.
- `Makefile` (`make dev`, `make seed`, `make test`, `make test-quality`), `docker-compose.yml` (Postgres, backend, frontend), `.env.example`.
- Tests: login, bad password, auth required, health.
