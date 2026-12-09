# Nirmaan One developer commands. Uses a local venv (.venv) and SQLite by default;
# set DATABASE_URL (see .env.example) to use PostgreSQL, or run `docker-compose up`.
SHELL := /bin/bash
PY := $(CURDIR)/.venv/bin/python
SEED ?= 42
N ?= 3000
# The synthetic data describes the world on this date; ages and eligibility are computed against it.
# Override with AS_OF_DATE= (empty) to use today, or set it in .env.
AS_OF_DATE ?= 2025-06-30
export AS_OF_DATE

.PHONY: install dev backend frontend migrate seed datagen fixtures scans test test-backend test-frontend test-quality eval e2e clean

install:
	@test -x $(PY) || uv venv --python 3.11 .venv || python3 -m venv .venv
	@if command -v uv >/dev/null; then VIRTUAL_ENV=.venv uv pip install -q -e "backend[dev]"; else $(PY) -m pip install -q -e "backend[dev]"; fi
	cd frontend && npm install --legacy-peer-deps --no-audit --no-fund

migrate:
	cd backend && $(PY) -m app.cli migrate && $(PY) -m app.cli seed-reference

datagen:
	$(PY) -m datagen.generate --seed $(SEED) --n $(N) --out datagen/out
	$(PY) -m datagen.scans --seed $(SEED) --out datagen/out

fixtures:
	$(PY) -m datagen.generate --seed $(SEED) --n 200 --out datagen/fixture

# Fresh demo database: generate synthetic data, migrate, seed reference data, load all portal files
seed: datagen
	rm -f backend/nirmaan.db backend/nirmaan.db-wal backend/nirmaan.db-shm
	$(MAKE) migrate
	cd backend && $(PY) -m app.cli load-demo --dir ../datagen/out && $(PY) -m app.cli refresh-suggestions

backend:
	cd backend && $(PY) -m uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

dev: migrate
	@trap 'kill 0' EXIT; \
	(cd backend && $(PY) -m uvicorn app.main:app --reload --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

test: test-backend test-frontend

test-backend:
	cd backend && $(PY) -m pytest -q

test-frontend:
	cd frontend && npx vitest run

# Matching / suggestion quality gate (section 12.8): fails if targets regress
test-quality:
	$(PY) -m datagen.evaluate --data datagen/out --report docs/MATCHING_REPORT.md --gate

eval:
	$(PY) -m datagen.evaluate --data datagen/out --report docs/MATCHING_REPORT.md

e2e:
	cd frontend && npx playwright test

clean:
	rm -rf backend/nirmaan.db* backend/storage frontend/dist
