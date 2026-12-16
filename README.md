# EventSync – Enterprise Live Workshop Check-In & Attendance Management System

EventSync is a full-stack enterprise workshop and event management platform covering the complete event lifecycle across **Phases 1–8**.

> **Note:** The root directory also preserves the earlier Flask v1 prototype (`app/`, `run.py`). The Enterprise application lives in `backend/` (Django + DRF + Channels + Celery) and `frontend/` (React + TypeScript + Vite + Tailwind CSS).

---

## Architecture & Technology Stack

- **Backend (`backend/`):** Python 3.12, Django 5.1, Django REST Framework, SimpleJWT (with rotation & token blacklist), `drf-spectacular` (OpenAPI 3), Django Channels + Daphne (ASGI WebSockets), Celery, ReportLab (PDF), OpenPyXL (XLSX), `qrcode`
- **Frontend (`frontend/`):** React 18, TypeScript, Vite (with `@rollup/wasm-node` override for Windows App Control compatibility), Tailwind CSS, React Router, TanStack Query, Recharts, Lucide React
- **Database & Broker:** PostgreSQL + Redis in production (`DATABASE_URL`, `REDIS_URL`); SQLite + `InMemoryChannelLayer` + eager Celery locally when env vars are unset
- **Timezone:** Stored in UTC; business rules and user-facing displays normalized to `Asia/Kolkata` (IST)

---

## Implemented Django Applications (`backend/apps/`)

1. `core` — Health check (`/api/v1/health/`), IST timezone utilities, `bootstrap_enterprise` command
2. `organisations` — Multi-tenant `Organisation` model
3. `accounts` — Custom email-based `User`, email verification, JWT login/logout/refresh, password reset
4. `permissions` — 6-role RBAC (`super_admin`, `admin`, `organizer`, `staff`, `volunteer`, `participant`) + `EventAssignment` scoping
5. `audit` — Strictly append-only `AuditLog`
6. `venues` — Physical venues with coordinates, capacity, and search
7. `events` — Event lifecycle (`draft` → `pending_approval` → `published` → `registration_closed` → `ongoing` → `completed` / `cancelled`), command centre stats, `NotificationOutbox`
8. `event_sessions` — Sessions (schedule & venue overlap validation) and Speakers (restricted contact visibility)
9. `registrations` — Public/manual/CSV-Excel bulk registration, custom questions, approval queue, atomic capacity locking, FIFO waitlist with fixed 12-hour confirmation deadline
10. `tickets` — Opaque cryptographic QR tokens (SHA-256 hashed), branded PDF tickets, reissue & revocation
11. `attendance` — `EventAttendance` (1 per registration) and `SessionAttendance` (1 per participant/session), corrections, CSV export
12. `checkin` — Online QR/manual/OTP check-in, 5-min OTP + 60s cooldown + 5-attempt lockout, Haversine geolocation + authorized exception approval, WebSocket `ws/checkin/<event_id>/`
13. `volunteers` — Volunteer profiles, event assignments, overlap-free shifts, volunteer dashboard
14. `notifications` — In-app notification centre, preferences, templates, delivery attempts, Celery retry task (demo mode `queued_demo` when external credentials are unset)
15. `analytics` — Rule-based database aggregations and trends
16. `reports` — Exportable CSV, XLSX, and PDF reports
17. `certificates` — Eligibility-verified PDF certificates, public verification (`/api/v1/certificates/verify/<code>/`), revocation & reissue
18. `feedback` — Event/session ratings, duplicate prevention, anonymous privacy, moderation

---

## Local Setup & Commands (Windows PowerShell)

### Backend
```powershell
cd C:\Users\LENOVO\.gemini\antigravity\scratch\EventSync\backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py bootstrap_enterprise
.\.venv\Scripts\python.exe -m daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

### Frontend
```powershell
cd C:\Users\LENOVO\.gemini\antigravity\scratch\EventSync\frontend
npm install
npm run dev
```

### Automated Tests & Production Build
```powershell
# Backend (all Phases 1–8 tests)
cd C:\Users\LENOVO\.gemini\antigravity\scratch\EventSync\backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend TypeScript + Vite build
cd C:\Users\LENOVO\.gemini\antigravity\scratch\EventSync\frontend
npm run build
```

---

## Local Demo Accounts (6 Roles)

- `superadmin@eventsync.local` / `SuperAdmin@123`
- `admin@eventsync.local` / `Admin@123`
- `organizer@eventsync.local` / `Organizer@123`
- `staff@eventsync.local` / `Staff@123`
- `volunteer@eventsync.local` / `Volunteer@123`
- `participant@eventsync.local` / `Participant@123`

---

## Feature Status Matrix

| Feature | Status | Notes |
| :--- | :--- | :--- |
| Auth, JWT Rotation/Blacklist, 6-Role RBAC, Audit Logs | **Implemented & Tested** | Local SQLite & ASGI verified |
| Events, Venues, Sessions, Speakers, Approvals, Cancellation | **Implemented & Tested** | Lifecycle state machine enforced |
| Registrations, Custom Questions, Waitlist (12h FIFO), Bulk Import | **Implemented & Tested** | PostgreSQL `select_for_update` pending live PG test |
| Tickets, PDF Tickets, Opaque QR, Reissue/Revoke | **Implemented & Tested** | Zero PII in QR payload |
| QR/Manual/OTP Check-In, Geolocation, WebSocket Live Feed | **Implemented & Tested** | Online-only check-in |
| Volunteers, Shifts, Notifications, Rule-Based Analytics | **Implemented & Tested** | Email/SMS/WhatsApp in `queued_demo` mode |
| Reports (CSV/XLSX/PDF), Certificates, Feedback | **Implemented & Tested** | Public cert verification enabled |
| Production PostgreSQL & Redis Verification | **Pending** | Not installed on local Windows host |
