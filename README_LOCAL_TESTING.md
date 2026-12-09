# Nirmaan One — Local Testing Guide

This guide covers running **Nirmaan One** locally against **local PostgreSQL** without deploying to Azure.

---

## 1. Prerequisites

- **PostgreSQL 16+** running locally (either native PostgreSQL on port `5432` or `docker compose up -d db`)
- **Python 3.11+** with backend dependencies (`pip install -e "backend[dev]"`)
- **Node.js 20+** with frontend dependencies (`cd frontend && npm install --legacy-peer-deps`)

---

## 2. Environment Setup (`.env`)

Copy `.env.example` to `.env` in the repository root and verify your local PostgreSQL credentials:

```bash
cp .env.example .env
```

Default `.env.example` settings:
- `DATABASE_URL=postgresql+psycopg://nirmaan:nirmaan@localhost:5432/nirmaan`
- `JWT_SECRET=change-me-to-a-long-random-string-0123456789`
- `ADMIN_EMAIL=admin@nirmaan.local` / `ADMIN_PASSWORD=admin123`
- `PM_EMAIL=pm@nirmaan.local` / `PM_PASSWORD=pm123`
- `FIELD_EMAIL=field@nirmaan.local` / `FIELD_PASSWORD=field123`

Ensure the local Postgres database exists before seeding (e.g. `createdb nirmaan` or `docker compose up -d db`).

---

## 3. Seed the Database (`npm run seed`)

Run migrations, seed the 3 test users, sample projects, assignments, beneficiaries, milestones, `identity_links`, and a sample pending merge request (idempotent — preserves existing data):

```bash
npm run seed
```

---

## 4. Start Local Development Servers (`npm run dev`)

Start both the FastAPI backend (`http://127.0.0.1:8000`) and the React/Vite frontend (`http://127.0.0.1:5173`):

```bash
npm run dev
```

Or run them in separate terminals:
```bash
# Terminal 1 (Backend)
cd backend && python -m uvicorn app.main:app --reload --port 8000

# Terminal 2 (Frontend)
cd frontend && npm run dev
```

---

## 5. Seeded Test Accounts & Routes

| Role | Email | Password | Dashboard Route |
|---|---|---|---|
| **Admin** | `admin@nirmaan.local` | `admin123` | `http://127.0.0.1:5173/dashboard/admin` |
| **Project Manager** | `pm@nirmaan.local` | `pm123` | `http://127.0.0.1:5173/dashboard/pm` |
| **Field Operator** | `field@nirmaan.local` | `field123` | `http://127.0.0.1:5173/dashboard/field` |

---

## 6. Verification Checklist

1. **Login as each of the 3 test users**:
   - Admin lands on `/dashboard/admin`
   - Project Manager lands on `/dashboard/pm`
   - Field Operator lands on `/dashboard/field`
2. **RBAC enforcement**:
   - Field Operator attempting to create a project (`POST /api/projects`), approve/reject merges, unmerge, or access `/dashboard/admin` or `/dashboard/pm` receives `403 Forbidden` (API) / Access Denied (UI).
   - Project Manager sees only managed projects (`Bengaluru North School Cohort 2025`, `Mysuru Retail Skilling Batch 1`) and cannot see Admin-only projects (`Bengaluru Impact Hiring Drive`) or `/users` / `/audit`.
   - Admin has access to all projects, user/role management (`/users`), merge approvals (`/merge-requests`), unmerge, and `app_logs` (`/audit`).
3. **Merging & Unmerging Flow**:
   - Field Operator enters a beneficiary matching an existing person on `phone + dob` or `name + dob + centre` -> system creates a `pending` `merge_requests` row without auto-merging.
   - Project Manager accepts -> both `identity_links` point to one `canonical_beneficiary_id`, enrollments/milestones move to canonical profile, funnel count does not double count, and `app_logs` records the merge.
   - Project Manager rejects -> pair is marked `rejected` and not suggested again unless beneficiary data changes.
   - Admin clicks **Unmerge (Admin)** -> removes one `identity_links` row and restores separate active profiles without deleting any data.
4. **Automated Tests**:
   ```bash
   cd backend && python -m pytest -q
   cd frontend && npm test
   ```

