# Design decisions

Decisions made where the plan was silent. Newest at the bottom of each section.

## Scaffold
- **Local dev without Docker.** `make dev` uses a local `.venv` and SQLite (`backend/nirmaan.db`); `docker-compose up` uses PostgreSQL. Same models and migrations for both (Alembic `render_as_batch=True` so SQLite ALTERs work).
- **Auth.** JWT bearer tokens (HS256) stored in `localStorage`; bcrypt password hashes. `require_role(...)` is the single extension point for future roles.
- **Background jobs.** A `job` table polled every second by a daemon thread started in the FastAPI lifespan (`RUN_WORKER=true`). The same `run_pending()` drains the queue synchronously in tests and CLI scripts. A nightly `refresh_suggestions` job is enqueued at `NIGHTLY_HOUR`.
- **Extra tables** beyond plan section 5: `record_block_key` (blocking index), `app_setting` (runtime-tunable thresholds), `opt_out` (messaging opt-out list), `job` (worker queue). `portal.api_key_hash` stores the hashed per-portal API key.
- **Eligibility reference date.** `AS_OF_DATE` (empty = today) so the synthetic timeline can be replayed deterministically by the evaluator.
