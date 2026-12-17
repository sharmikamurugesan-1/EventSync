<div align="center">

# ⚡ EventSync

### Enterprise Live Workshop Check-In & Attendance Management System

[![Live Demo](https://img.shields.io/badge/Live%20App-eventsync--mlp3.onrender.com-FF7A18?style=for-the-badge&logo=render&logoColor=white)](https://eventsync-mlp3.onrender.com)
[![GitHub CI](https://img.shields.io/github/actions/workflow/status/sharmikamurugesan-1/EventSync/ci.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/sharmikamurugesan-1/EventSync/actions)
[![Django](https://img.shields.io/badge/Django-5.1.4-092E20?style=for-the-badge&logo=django&logoColor=white)](https://www.djangoproject.com/)
[![React](https://img.shields.io/badge/React-18.3-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-3.4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)

**Live Production Deployment:** **[https://eventsync-mlp3.onrender.com](https://eventsync-mlp3.onrender.com)**  
**API Documentation (OpenAPI / Swagger):** **[https://eventsync-mlp3.onrender.com/api/v1/docs/](https://eventsync-mlp3.onrender.com/api/v1/docs/)**

</div>

---

## Overview

**EventSync** is a full-stack, production-oriented workshop and event operations platform built with **Django + Django REST Framework + Channels (ASGI) + Celery** on the backend and **React + TypeScript + Vite + Tailwind CSS + Recharts** on the frontend.

Designed with a **metallic black, crimson-red, and ember-orange** enterprise dark-mode interface, EventSync manages the complete workshop lifecycle—from event creation, venue/session scheduling, and atomic capacity-locked registrations with FIFO waitlists, to cryptographic QR ticketing, online-only OTP/geolocation check-in, live WebSocket attendance feeds, volunteer shift coordination, analytics, reports, eligibility-verified PDF certificates, and moderated feedback.

---

## System Architecture

```mermaid
flowchart LR
    Client["React 18 + TypeScript + Vite SPA<br/>(Recharts, TanStack Query, Lucide)"]
    API["Django 5.1 + DRF + Channels ASGI<br/>(Daphne / WhiteNoise / JWT RBAC)"]
    Worker["Celery 5.4 Background Worker<br/>(Waitlist Expiry, Imports, Reports, Outbox)"]
    DB[("PostgreSQL / SQLite<br/>(Atomic Row Locks & Audit Logs)")]
    Redis[("Redis<br/>(Channels Layer & Celery Broker)")]

    Client -->|REST /api/v1/| API
    Client -->|WebSockets /ws/| API
    API --> DB
    API --> Redis
    Redis --> Worker
    Worker --> DB
```

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18.3, TypeScript 5.6, Vite 6.0, Tailwind CSS 3.4, React Router 7, TanStack Query 5, Recharts 2.14, Zod, Lucide React |
| **Backend** | Python 3.12, Django 5.1.4, Django REST Framework 3.15, SimpleJWT 5.4, drf-spectacular 0.28 (OpenAPI 3) |
| **Real-Time & Async** | Django Channels 4.2, Daphne 4.1 (ASGI), channels-redis 4.2, Celery 5.4 |
| **Data & Documents** | PostgreSQL (`psycopg2-binary`, `dj-database-url`), Redis, ReportLab 4.2 (PDF Tickets & Certificates), QRCode 8.0, OpenPyXL 3.1 (Excel/CSV) |
| **Static & Hosting** | WhiteNoise 6.8 (serving built React SPA + Django static assets), Render Blueprint (`render.yaml`) |
| **Testing** | pytest 8.3, pytest-django 4.9, pytest-asyncio 0.25, TypeScript `tsc`, Vite production build |

---

## Core Modules (Phases 1–8)

| Phase | Module | Key Capabilities |
| :---: | :--- | :--- |
| **1–2** | **Foundation, Auth & RBAC** | 6-role RBAC (`Super Admin`, `Admin`, `Organizer`, `Staff`, `Volunteer`, `Participant`), JWT with refresh rotation & logout blacklisting, organisation scoping, append-only audit logs |
| **3** | **Events, Venues & Sessions** | Full event lifecycle (`Draft` → `Pending Approval` → `Published` → `Registration Closed` → `Ongoing` → `Completed` / `Cancelled`), venues with coordinates & capacity, multi-session schedules, speaker profiles, Event Command Centre |
| **4** | **Registration & Waitlist** | Public, manual, and bulk CSV/Excel registration imports; custom registration questions; atomic capacity locking; automatic **FIFO waitlist** with a 12-hour confirmation window |
| **5** | **Tickets & Cryptographic QR** | Branded ReportLab PDF tickets, hashed cryptographic QR tokens (zero PII in QR payload), ticket reissue (immediately revoking old QR tokens), revocation & validation history |
| **6** | **Check-In & Live Attendance** | Online-only QR scan check-in, manual lookup check-in, 6-digit hashed Email/SMS OTP (5-min expiry, 60-sec cooldown, 5-attempt lockout), Haversine geolocation radius verification + audited exceptions, separate Event vs Session attendance, live Channels WebSocket updates |
| **7** | **Volunteers, Notifications & Analytics** | Volunteer profiles, event assignments, overlap-checked shifts with accept/reject/attendance, multi-channel `NotificationOutbox` (In-App, Email, SMS, WhatsApp with demo fallback), backend-aggregated Recharts analytics |
| **8** | **Reports, Certificates & Feedback** | CSV / XLSX / PDF report exports, backend-verified certificate eligibility, unique verification codes with public verification endpoint, moderated event & session feedback with anonymous mode |

---

## Role-Based Access Control (6 Roles)

| Role | Scope & Primary Responsibilities |
| :--- | :--- |
| **Super Admin** | Full platform governance, multi-organisation control, role assignment, security & audit oversight |
| **Admin** | Organisation-level management, event approvals, staff/volunteer oversight, analytics & exports |
| **Organizer** | Event creation, venues, sessions, speakers, registration approvals, waitlist, certificates, reports |
| **Staff** | Assigned event operations, QR scanning, manual check-in, OTP & geolocation exception approval |
| **Volunteer** | Assigned shifts, invitation responses, shift attendance, restricted operational check-in |
| **Participant** | Event discovery, registration, waitlist confirmation, PDF/QR tickets, attendance history, certificates & feedback |

---

## API & Real-Time Endpoints

All REST APIs are versioned under `/api/v1/` with interactive OpenAPI documentation at `/api/v1/docs/`:

- **Health & Core:** `/api/v1/health/`, `/api/v1/docs/`, `/api/v1/schema/`
- **Auth & RBAC:** `/api/v1/auth/login/`, `/api/v1/auth/register/`, `/api/v1/auth/refresh/`, `/api/v1/auth/logout/`, `/api/v1/auth/me/`
- **Events & Venues:** `/api/v1/events/`, `/api/v1/venues/`, `/api/v1/sessions/`, `/api/v1/speakers/`
- **Registrations & Waitlist:** `/api/v1/registrations/`, `/api/v1/waitlist/`, `/api/v1/imports/`
- **Tickets & Check-In:** `/api/v1/tickets/`, `/api/v1/tickets/{id}/pdf/`, `/api/v1/checkin/qr/`, `/api/v1/checkin/manual/`, `/api/v1/checkin/otp/`
- **Attendance & Live Feed:** `/api/v1/attendance/`, `/ws/events/{event_id}/attendance/`
- **Volunteers & Notifications:** `/api/v1/volunteers/`, `/api/v1/shifts/`, `/api/v1/notifications/`
- **Analytics, Reports, Certificates & Feedback:** `/api/v1/analytics/`, `/api/v1/reports/`, `/api/v1/certificates/`, `/api/v1/certificates/verify/`, `/api/v1/feedback/`

---

## Local Development & Testing

### 1. Backend (Django + DRF + Channels)

```bash
cd backend
python -m venv .venv
# Windows: .\.venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

python manage.py migrate
python manage.py bootstrap_enterprise
python manage.py runserver
```

Run backend checks and tests:

```bash
cd backend
python manage.py check
pytest -v
```

### 2. Frontend (React + TypeScript + Vite)

```bash
cd frontend
npm install
npm run dev
```

Build for production:

```bash
cd frontend
npm run build
```

---

## Demo Accounts (Seeded by `bootstrap_enterprise`)

| Role | Email | Password |
| :--- | :--- | :--- |
| **Super Admin** | `superadmin@eventsync.local` | `SuperAdmin@123` |
| **Admin** | `admin@eventsync.local` | `Admin@123` |
| **Organizer** | `organizer@eventsync.local` | `Organizer@123` |
| **Staff** | `staff@eventsync.local` | `Staff@123` |
| **Volunteer** | `volunteer@eventsync.local` | `Volunteer@123` |
| **Participant** | `participant@eventsync.local` | `Participant@123` |

---

## Render Deployment

The repository includes a complete [`render.yaml`](render.yaml) Blueprint configuring:
1. **`eventsync-api`** — Django ASGI (`daphne config.asgi:application`) + WhiteNoise SPA serving
2. **`eventsync-worker`** — Celery background worker (`celery -A config worker`)
3. **`eventsync-db`** — Managed PostgreSQL database
4. **`eventsync-redis`** — Managed Redis key-value store
5. **`eventsync-frontend`** — Vite static site build

> **Note:** A legacy Flask prototype is preserved in the root directory (`app/`, `run.py`) for reference; the production EventSync application runs from `backend/` and `frontend/`.
