# Design decisions

Decisions made where the plan was silent. Newest at the bottom of each section.

## Scaffold
- **Local dev without Docker.** `make dev` uses a local `.venv` and SQLite (`backend/nirmaan.db`); `docker-compose up` uses PostgreSQL. Same models and migrations for both (Alembic `render_as_batch=True` so SQLite ALTERs work).
- **Auth.** JWT bearer tokens (HS256) stored in `localStorage`; bcrypt password hashes. `require_role(...)` is the single extension point for future roles.
- **Background jobs.** A `job` table polled every second by a daemon thread started in the FastAPI lifespan (`RUN_WORKER=true`). The same `run_pending()` drains the queue synchronously in tests and CLI scripts. A nightly `refresh_suggestions` job is enqueued at `NIGHTLY_HOUR`.
- **Extra tables** beyond plan section 5: `record_block_key` (blocking index), `app_setting` (runtime-tunable thresholds), `opt_out` (messaging opt-out list), `job` (worker queue). `portal.api_key_hash` stores the hashed per-portal API key.
- **Eligibility reference date.** `AS_OF_DATE` (empty = today) so the synthetic timeline can be replayed deterministically by the evaluator.

## Synthetic data
- **Timeline date** fixed at 2025-06-30 (`--as-of`) so output is deterministic. The school 2022 file is a snapshot at 2022-06-30; students still active then re-appear in the 2024 file with the same Student ID and an updated status.
- **Enrollment status columns.** The plan's portal column lists have no enrollment status/dates, which the eligibility engine and dashboard need, so each portal export also has them in its own vocabulary: School `Admission Date`/`Programme Status` (Studying/Passed Out/Dropout)/`Exit Date`/`Academic Year`; Skills `Batch Start`/`Batch End`/`Status` (Ongoing/Completed/Dropped); Hiring `Retention Status` (Active/Retained 12M/Left)/`Exit Date`.
- **2024 school CSV uses different header names** (`Name of Student`, `Father's Name`, `Parent Mobile No.`) to exercise automatic column mapping.
- **School types.** Adopted schools are either higher-primary (SA ends at class 7) or high schools (SA ends at class 10). This lets "SA only, completed" people exist without automatically being eligible for skilling.
- **Ground-truth eligibility** (`datagen/truth_rules.py`) is computed independently from noise-free data using the same rule semantics as the seeded app rules; "education" is the highest level any program recorded (what a perfect linker could know).
- **Synthetic identifiers.** Aadhaar-like numbers use prefix `00` (never valid for real Aadhaar); emails use `example.*` domains.
- Status mix is per final enrollment (65/20/15); intermediate enrollments of multi-stage journeys are completed by construction, so the overall mix is ~79/13/8.

## Normalization
- **Double Metaphone** comes from the `metaphone` package (jellyfish only ships single Metaphone).
- **Education ordinal scale:** Class N -> N, ITI -> 11, Diploma -> 13, Graduate -> 15, Post-graduate -> 16.
- **Age-only DOB:** approximate birth year from the record's reference date (start/joining date, else ingestion date); stored as July 1 of that year with `dob_precision=age_only`.
- **Two-digit years** pivot on the current year (`yy <= current yy` -> 20yy).
- **Aadhaar:** only 12-digit length is validated (the synthetic `00` prefix would fail real Verhoeff checks). Raw values are masked to `XXXX-XXXX-1234` in `raw_json`, previews and error CSVs; only the salted hash and last 4 are kept.
- **District gazetteer** is the 31 Karnataka districts with old names/HQ city aliases; unknown districts are kept title-cased. Hiring-portal `City` is used as the district when nothing else is known.
