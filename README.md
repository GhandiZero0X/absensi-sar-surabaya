<div align="center">

<img src="app/static/images/logo-sar.png" alt="Logo Kantor SAR Surabaya" width="120" />

<h1>Absensi &amp; Operational Management SAR Surabaya</h1>

<p><strong>Integrated Flask platform uniting personnel attendance, 24/7 operational standby scheduling (<em>Piket Siaga</em>), and employee performance &amp; allowance management for Kantor SAR Surabaya.</strong></p>

<p>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/Flask-3.0-0F172A?style=flat-square&logo=flask&logoColor=white" alt="Flask 3" />
  <img src="https://img.shields.io/badge/MariaDB_%2F_MySQL-PyMySQL-003545?style=flat-square&logo=mariadb&logoColor=white" alt="MariaDB / MySQL" />
  <img src="https://img.shields.io/badge/Bootstrap-5-7952B3?style=flat-square&logo=bootstrap&logoColor=white" alt="Bootstrap 5" />
  <img src="https://img.shields.io/badge/Workspaces-3_Operational_Dashboards-EA580C?style=flat-square" alt="3 Operational Dashboards" />
  <img src="https://img.shields.io/badge/Security-RBAC_%26_CSRF_Protected-15803D?style=flat-square" alt="RBAC & CSRF Protected" />
  <img src="https://img.shields.io/badge/License-MIT-0369A1?style=flat-square" alt="MIT License" />
</p>

<p>
  <a href="#visual-walkthrough">Visual Walkthrough</a> &middot;
  <a href="#overview">Overview</a> &middot;
  <a href="#module-guide">Module Guide</a> &middot;
  <a href="#quick-start">Quick Start</a> &middot;
  <a href="#demo-accounts">Demo Accounts</a> &middot;
  <a href="#configuration">Configuration</a> &middot;
  <a href="#project-structure">Project Structure</a> &middot;
  <a href="#security">Security</a> &middot;
  <a href="#troubleshooting">Troubleshooting</a> &middot;
  <a href="#license">License</a>
</p>

</div>

---

## Visual Walkthrough

<table>
  <tr>
    <td width="33%" align="center" valign="top">
      <strong>Portal Home &amp; Attendance Control (Dashboard 1)</strong><br /><br />
      <img src="docs/media/demo-portal-absensi.webp" width="100%" alt="Portal Home and Dashboard 1 Attendance Control Demo" /><br /><br />
      <sub>Public operational portal, telephone directory search, Admin login, disciplinary reminders, fingerprint normalization, and multi-unit attendance report export.</sub>
    </td>
    <td width="33%" align="center" valign="top">
      <strong>Standby Duty &amp; Tiered Approval (Dashboard 2)</strong><br /><br />
      <img src="docs/media/demo-piket-siaga.webp" width="100%" alt="Dashboard 2 Piket Siaga and Tiered Authorization Demo" /><br /><br />
      <sub>24-hour <em>Piket Siaga</em> readiness matrix, unit shift attendance logging, and sequential two-level authorization by <em>Kasiops</em> and <em>Kakansar</em>.</sub>
    </td>
    <td width="33%" align="center" valign="top">
      <strong>Employee Performance Self-Service (Dashboard 3)</strong><br /><br />
      <img src="docs/media/demo-kinerja-pegawai.webp" width="100%" alt="Dashboard 3 Employee Performance and Benefits Demo" /><br /><br />
      <sub>Personnel performance KPIs, profile &amp; password settings, daily logbook (<em>Buku Harian</em>), <em>SKP</em> tracking, and monthly <em>Tunjangan Kinerja</em> breakdown.</sub>
    </td>
  </tr>
</table>

---

## Overview

**Absensi & Operational Management — SAR Surabaya** is purpose-built for **Kantor Pencarian dan Pertolongan (Basarnas) Surabaya** to consolidate daily civil-service attendance rules, field standby rescue shifts (*Piket Siaga*), official duty assignments (*Dinas Luar / Sprin*), and individual performance reporting (*SKP* and *Buku Harian*) into a single auditable web system.

### At a Glance: 4 Integrated Workspaces

| Workspace | Target Roles | Core Modules | Primary Outputs |
| :--- | :--- | :--- | :--- |
| **Public Portal** (`/`) | Guest &amp; All Authenticated Users | Hero announcements, live closing/active-user strip, personnel telephone directory, operational info modals | Quick staff lookup, standby duty roster check, secure session login |
| **Dashboard 1 — Kepegawaian &amp; Absensi** | `superadmin`, `admin_kepegawaian` | Master files, employee records, *Dinas Luar* &amp; leave, fingerprint normalization, closing lock | TLM/PSW deduction calculations, disciplinary tracking, Excel/PDF reports |
| **Dashboard 2 — Piket Siaga &amp; Otorisasi** | `superadmin`, `kasi_operasi`, `kakansar` | Standby team builder, shift schedule generator, daily shift attendance, rescheduling, 2-tier approval | 24/7 readiness matrix, standby overtime &amp; meal-allowance recaps, signed approvals |
| **Dashboard 3 — Kinerja Pegawai &amp; Benefit** | All Authenticated Personnel (`pegawai` &amp; supervisors) | Performance KPIs, *SKP* &amp; leave requests, *Buku Harian*, *DUPAK*, supervisor approval, *Tunkin* &amp; meal recaps | Individual credit points (*Angka Kredit*), monthly *Tunkin* &amp; *Uang Makan* statements |

### Platform Highlights

- **Tiered Role-Based Access Control (RBAC):** Enforces module and action boundaries across `superadmin`, `admin_kepegawaian`, `kasi_operasi`, `kakansar`, and `pegawai` via session `init_level` and per-module `hak_akses`.
- **Automated TLM/PSW &amp; Tunkin Engine:** Evaluates late arrival (*TLM*), early departure (*PSW*), work-shift grace rules, holiday calendars, and leave/official-duty exemptions inside `app/services/absensi_service.py`.
- **Google Calendar Sync &amp; Official Exports:** Automatically syncs Indonesian national holidays via Google Calendar API v3 (`master_file_service.py`) and generates sanitized Excel (`openpyxl`) and PDF (`ReportLab`) reports (`export_service.py`).
- **Operational SAR Surabaya Design System:** Built around Deep Operational Navy (`#0F172A`) and SAR Safety Orange (`#EA580C`) with tabular numerals, self-hosted `app/static/vendor/` assets, and custom `403`/`404`/`500` error pages.
- **Modular MVC + Service Architecture:** Clean separation between SQLAlchemy models (`app/models/`), domain services (`app/services/`), route handlers (`app/routes/` + `app/controllers/`), and Alembic migrations (`migrations/`).

---

## Module Guide

<details>
<summary><strong>1. Public Portal &amp; Authentication</strong></summary>

- **Dynamic Portal Home (`/`):** Displays active media slides, running announcement tickers, 24-hour active login count, latest attendance closing date, and suggestion box status.
- **Internal Telephone Directory (`/api/search_pegawai`):** Searches active personnel by name, phone number, or address; phone numbers and addresses remain masked until the user logs in.
- **Operational Info Modals (Authenticated):** Quick modal views from the top navbar for *Piket Siaga* schedules, office attendance summaries, disciplinary summaries, *Dinas Luar* recaps, *SKP* resumes, and active portal logins.
- **Hardened Authentication (`/api/login`, `/api/logout`):** Verifies Werkzeug password hashes with timing-safe dummy checks, enforces IP + NIP rate limiting (`LOGIN_MAX_ATTEMPTS`), rotates CSRF tokens on login, and renders branded `403`/`404`/`500` HTML pages (or structured JSON for `/api/*`).

</details>

<details>
<summary><strong>2. Dashboard 1 — Administration, Attendance &amp; Payroll Reports</strong></summary>

- **HRIS &amp; Personnel Actions:** Full CRUD for civil/non-civil personnel (`Data Pegawai`), *Dinas Luar Umum / Operasi / Pelatihan* with *Sprin* headers and document uploads, leave (*Cuti*), sick leave (*Sakit*), unauthorized absence (*Tidak Hadir*), supporting evidence verification, and unit transfers (*Mutasi Penempatan*).
- **Disciplinary &amp; Career Reminders:** Year-filtered summaries for disciplinary projection (*Pelanggaran*), retirement (*Pensiun*), rank promotion (*Pangkat*), periodic salary raise (*KGB*), and *TRT*.
- **Fingerprint Normalization &amp; Manual Overrides:** Imports raw machine logs, calculates TLM/PSW minutes and percentage deductions, exports normalized rows to `Absensi`, locks periods via closing date, and supports non-finger corrections and attendance/allowance tracing.
- **Master Data &amp; Media Management:** Configures work units (*Unit Kerja*), job positions (*Jabatan*), work shifts &amp; fingerprint scan windows, national holiday calendar, deduction rules, *Tunkin* classes, meal allowances, *Butir Kegiatan*, VIP personnel, user accounts, and portal media slides.
- **Official Excel &amp; PDF Reports:** Generates multi-unit attendance recaps, individual attendance logs, fingerprint logs, clock exceptions, absence/DL recaps, meal allowance (*Uang Makan*), *Tunjangan Kinerja*, disciplinary recaps, and overtime lists.

</details>

<details>
<summary><strong>3. Dashboard 2 — SAR Standby Duty (<em>Piket Siaga</em>) &amp; Approval Workflow</strong></summary>

- **Standby Readiness Matrix (`/siaga/dashboard-tim-siaga`):** Monthly grid tracking shift attendance completion across Surabaya headquarters and regional SAR posts (*Pos SAR*).
- **Team &amp; Schedule Generation:** Manages functional standby teams (*Tim Siaga*), regional groupings (*Master KGR*), standby allowance rates (*Nominal UT Piket*), SMTP broadcast notification settings, and monthly shift schedule generation.
- **Daily Attendance &amp; Rescheduling:** Records per-unit, per-date, per-shift attendance (`hadir_shift_1` / `hadir_shift_2`) and handles personnel replacements, status toggles, and rollbacks (*Jadwal Ulang*).
- **Two-Tier Authorization Workflow:**
  - **Level 1 (`kasi_operasi`):** Reviews, approves, or reverts pending standby proposals at `/siaga/otorisasi/kepala-seksi-operasi`.
  - **Level 2 (`kakansar`):** Performs final leadership authorization at `/siaga/otorisasi/kepala-kantor`, with Excel and PDF authorization exports.

</details>

<details>
<summary><strong>4. Dashboard 3 — Employee Performance (<em>Kinerja</em>), SKP, Daily Logbook &amp; Benefits</strong></summary>

- **Personal Performance Hub (`/kinerja/dashboard`):** Displays monthly attendance count, annual *SKP* targets, approved *Buku Harian* count, monthly standby shifts, and a 15-day TLM/PSW trend chart.
- **Self-Service Requests:** Submit annual *SKP* targets (`/kinerja/pengajuan/skp`) and leave/attendance requests with document attachments (`/kinerja/pengajuan/absensi`).
- **Activity &amp; Credit Logging (*Aktifitasku*):** Record daily activities (*Utama*, *Tambahan*, *Penunjang*), track *DUPAK* credit totals, inspect personal standby &amp; *Dinas Luar* history, and upload supporting evidence.
- **Supervisor Approval &amp; Benefits:** Direct supervisors review pending *Buku Harian*, *SKP*, and leave requests (`/kinerja/approval/need-approval`); personnel inspect itemized monthly *Tunjangan Kinerja* deductions and *Rekap Uang Makan*.
- **Profile &amp; Feedback:** Update personal contact details, upload profile photos, change passwords securely, submit suggestions (*Kritik &amp; Saran*), and share internal forum updates.

</details>

---

## Quick Start

### Prerequisites

- **Python 3.12** (with `pip` and `venv`)
- **MariaDB 10.6+** or **MySQL 8.0+** running locally

### Setup &amp; Run Locally

1. **Clone the repository:**

   ```bash
   git clone https://github.com/GhandiZero0X/absensi-sar-surabaya.git
   cd absensi-sar-surabaya
   ```

2. **Create and activate a virtual environment:**

   ```powershell
   # Windows PowerShell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   ```bash
   # Linux / macOS
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables:**

   ```powershell
   # Windows PowerShell
   Copy-Item .env.example .env
   ```

   ```bash
   # Linux / macOS
   cp .env.example .env
   ```

   Edit `.env` and fill in your local MariaDB/MySQL credentials and a strong `SECRET_KEY`.

5. **Create the target database in MariaDB / MySQL:**

   ```sql
   CREATE DATABASE IF NOT EXISTS basarnas_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```

6. **Run official database migrations &amp; seeders:**

   ```bash
   # Fresh reset: drop existing tables, run all Alembic migrations, and run all seeders
   python -m flask --app app.py fresh-db --yes
   ```

   Or run migration and seeding separately:

   ```bash
   # Apply schema migrations only
   python -m flask --app app.py db upgrade

   # Populate idempotent initial & demo data
   python -m flask --app app.py seed
   ```

7. **Start the local application server:**

   ```bash
   python app.py
   ```

   Open `http://127.0.0.1:5000` in your browser.

---

## Demo Accounts

All demo accounts created by `app/seeds/auth_dan_pegawai.py` share the default password **`SarSby2026!`**:

| Role (`kode_role`) | NIP / Username | Name | Accessible Modules |
| :--- | :--- | :--- | :--- |
| `superadmin` | `admin` | Administrator Sistem | Full access (`ALL`): Portal, Dashboard 1, Dashboard 2 (incl. Kasiops &amp; Kakansar), Dashboard 3 |
| `admin_kepegawaian` | `198301062009122003` | RINA KUSUMAWATI, S.Psi. | Portal, Dashboard 1 (`HRIS`), Dashboard 3 (personal) |
| `kasi_operasi` | `197903072002121002` | ANDIKASARI PUTRA, S.Sos. | Portal, Dashboard 2 (`SIAGA` incl. Level 1 Kasiops approval), Dashboard 3 (personal &amp; supervisor approval) |
| `kakansar` | `197202291993031003` | NANANG SIGIT P.H., S.I.P., M.M. | Portal, Dashboard 2 (`SIAGA` incl. Level 2 Kakansar approval), Dashboard 3 (personal) |
| `pegawai` | `199205182010121001` | DIMAS PRASETYO, A.Md. | Portal, Dashboard 3 (`KINERJA`: SKP, Buku Harian, Piket, Benefits) |
| `pegawai` *(additional)* | `198905192010121001`, `199311042019022001`, `198804282009121002`, `199002162010121002`, `199106292020122004`, `198604232007121002` | Seeded SAR Surabaya &amp; Pos SAR personnel | Portal, Dashboard 3 (`KINERJA`) |

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12, Flask 3.0.3, Werkzeug 3.0.3 |
| **Database &amp; ORM** | MariaDB / MySQL, SQLAlchemy 2.0.51, Flask-SQLAlchemy 3.1.1, Flask-Migrate 4.0.7 (Alembic 1.20.1), PyMySQL 1.2.0, cryptography 44.0.1 |
| **Frontend &amp; Design System** | Jinja2, Bootstrap 5, jQuery, DataTables, Select2, DateRangePicker, ApexCharts, SweetAlert2, Bootstrap Icons / Feather / FontAwesome (`app/static/vendor/` + `app/static/css/sar-theme.css`) |
| **Reporting &amp; Data** | openpyxl 3.1.5, xlsxwriter 3.2.9, ReportLab 5.0.0, pandas 2.2.2, requests 2.32.3, tzdata 2024.1 |
| **Security &amp; Config** | Flask-WTF 1.2.2 (`CSRFProtect`), WTForms 3.3.2, python-dotenv 1.1.1 |

---

## Configuration

Copy `.env.example` to `.env` before running the server:

```env
FLASK_APP=app.py
FLASK_DEBUG=0
FLASK_HOST=127.0.0.1
FLASK_PORT=5000
SECRET_KEY=ganti_dengan_random_secret_key_minimal_32_karakter
SESSION_COOKIE_SECURE=0
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=basarnas_db
```

<details>
<summary><strong>All Environment Variables (matched to <code>config.py</code> &amp; runtime modules)</strong></summary>

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `FLASK_APP` | `app.py` | Flask CLI entry point (`flask db`, `flask seed`, `flask fresh-db`). |
| `FLASK_DEBUG` | `0` | Enables Werkzeug debugger/reloader when set to `1` (`app.py`). Keep `0` in production. |
| `FLASK_HOST` | `127.0.0.1` | Bind host for `python app.py`. |
| `FLASK_PORT` | `5000` | Bind port for `python app.py`. |
| `SECRET_KEY` | `dev-secret-change-in-production` | Flask session &amp; CSRF signing secret. **Must be set to a random 32+ byte string in production.** |
| `SESSION_COOKIE_SECURE` | `0` | Set to `1` when served behind HTTPS so session cookies require TLS. |
| `LOGIN_MAX_ATTEMPTS` | `5` | Failed login threshold per IP/NIP and session (`app/utils/security.py`). |
| `LOGIN_LOCKOUT_SECONDS` | `900` | Lockout duration in seconds after exceeding `LOGIN_MAX_ATTEMPTS`. |
| `DEFAULT_USER_PASSWORD` | *(empty)* | Optional default password for admin-created accounts; when empty, a secure random token is generated. |
| `DB_HOST` | `localhost` | MariaDB / MySQL server hostname. |
| `DB_PORT` | `3306` | MariaDB / MySQL server port. |
| `DB_USER` | `root` | Database username (URL-encoded via `quote_plus` in `config.py`). |
| `DB_PASSWORD` | *(empty)* | Database password (URL-encoded via `quote_plus` in `config.py`). |
| `DB_NAME` | `basarnas_db` | Target MariaDB / MySQL database name (`utf8mb4`). |
| `GOOGLE_CALENDAR_API_KEY` | *(empty)* | Optional Google Calendar v3 API key used to import Indonesian national holidays. |
| `SMTP_HOST` | *(empty)* | Optional SMTP server hostname for broadcast email settings. |
| `SMTP_PORT` | `587` | Optional SMTP port. |
| `SMTP_USER` | *(empty)* | Optional SMTP sender account. |
| `SMTP_PASSWORD` | *(empty)* | Optional SMTP credential (never stored in the database). |

</details>

---

## Project Structure

```text
absensi-sar-surabaya/
├── app/
│   ├── controllers/            # Request handlers for Portal, Auth, Dashboard 1, 2 & 3
│   ├── models/                 # SQLAlchemy models (organisasi, auth, master_absensi, absensi, siaga, kinerja, konten)
│   ├── routes/                 # Blueprint route definitions & RBAC decorators (routes.py)
│   ├── seeds/                  # Idempotent database seeders (organisasi, auth/pegawai, master_absensi, sampel)
│   ├── services/               # Domain logic (absensi_service, kepegawaian_service, master_file_service, export_service, datetime_service)
│   ├── static/
│   │   ├── css/                # SAR Surabaya design system (sar-theme.css)
│   │   ├── images/             # Official logos (logo-sar.png, logo_sar suarabaya.svg) & default avatar
│   │   ├── js/                 # Global CSRF/XSS helpers (security.js) & shell controller (sar-core.js)
│   │   ├── static_home/        # Public portal assets (CSS, JS, hero & profile imagery)
│   │   └── vendor/             # Self-hosted Bootstrap, DataTables, Select2, ApexCharts, SweetAlert2, icon fonts
│   ├── templates/
│   │   ├── errors/             # Branded 403, 404, and 500 error pages (base_error.html, 403.html, 404.html, 500.html)
│   │   ├── layout/             # Module base layouts (baseDashboard1.html, baseDashboard2.html, baseDashboard3.html)
│   │   ├── pages/              # Dashboard 1, 2, and 3 Jinja2 views
│   │   ├── partials/           # Shared topbar header and role-specific sidebar navigation
│   │   └── index.html          # Public operational portal & login modal
│   ├── utils/                  # RBAC decorators (decorators.py) & upload/CSRF/rate-limit helpers (security.py)
│   └── __init__.py             # App factory, CLI commands (seed, fresh-db), & error handlers
├── docs/
│   └── media/                  # Animated WebP walkthrough demos for README
├── migrations/
│   ├── versions/               # Alembic migrations (0001 through 0006)
│   ├── alembic.ini
│   └── env.py
├── testing/
│   └── test_connection.py      # Quick SQLAlchemy / MariaDB connection verification script
├── .env.example                # Complete environment configuration template
├── .gitignore
├── app.py                      # Application entry point
├── config.py                   # Environment-backed Flask & SQLAlchemy configuration
├── LICENSE                     # MIT License
├── README.md
└── requirements.txt
```

---

## Testing

Verify database connectivity against your configured `.env` and MariaDB/MySQL instance:

```bash
python -m testing.test_connection
```

Expected output when database configuration is valid:

```text
✅ Koneksi ke database berhasil!
```

To verify CLI migration status:

```bash
python -m flask --app app.py db current
```

---

## Security

Key hardening controls implemented in this codebase:

- **Password & Login Protection:** Passwords are stored using `werkzeug.security.generate_password_hash` and verified with timing-safe dummy hashing when an account is absent. Failed attempts are throttled per IP/NIP and browser session via `_LoginRateLimiter` (`app/utils/security.py`).
- **Role-Based Access Control (RBAC):** All protected routes enforce `@login_required`, `@role_required(...)`, or `@permission_required(...)` (`app/utils/decorators.py`) backed by `Role.level` (`init_level`) and `UserRole` (`hak_akses`). Unauthorized API calls return `401`/`403` JSON; unauthorized page requests redirect to `/` or render `errors/403.html`.
- **CSRF Protection:** `CSRFProtect` (`Flask-WTF`) is enabled globally (`WTF_CSRF_TIME_LIMIT = 3600`), with automatic `X-CSRFToken` header injection for `fetch` and `jQuery.ajax` inside `app/static/js/security.js` and token rotation upon login.
- **XSS & Formula Injection Mitigation:** Client-side rendering sanitizes dynamic values through `window.escapeHtml()` / `escapeAttr()`, and Excel exports sanitize string cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` via `sanitize_excel_cell()`.
- **Upload Validation:** Uploaded images (`jpg`, `jpeg`, `png`, `webp`) and documents (`pdf`) are verified by extension, MIME header, and file magic bytes (`validate_image_upload`, `validate_document_upload`) up to `MAX_CONTENT_LENGTH = 10 MB`.
- **Server-Side Audit Identity & Secure Cookies:** Actor attribution (`created_by` / `updated_by`) is resolved from server session `get_current_actor()`, never trusted from client JSON payloads. Session cookies enforce `HttpOnly=True`, `SameSite='Lax'`, and optional `Secure` via `SESSION_COOKIE_SECURE=1`.
- **Custom Error Handling:** Unhandled `403`, `404`, `500`, and `CSRFError` responses avoid leaking stack traces to clients, rolling back failed DB transactions safely and returning JSON for `/api/*` or branded SAR Surabaya HTML templates for browsers.

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| **PowerShell blocks `.venv\Scripts\Activate.ps1`** | Windows ExecutionPolicy restricts unsigned scripts. | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` or invoke `.\.venv\Scripts\python.exe` directly. |
| **`Can't connect to MySQL server on 'localhost'` (`2003`)** | MariaDB/MySQL service is stopped or wrong `DB_HOST`/`DB_PORT`. | Start the MariaDB/MySQL service, verify `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and ensure `basarnas_db` exists. |
| **`cryptography is required for sha256_password` / auth error** | Missing crypto backend for MySQL 8 caching auth. | Reinstall dependencies with `pip install -r requirements.txt` (includes `cryptography==44.0.1`). |
| **Google Calendar holiday sync adds weekends only** | `GOOGLE_CALENDAR_API_KEY` is blank or lacks Calendar API v3 quota. | Set a valid `GOOGLE_CALENDAR_API_KEY` in `.env` and re-run calendar generation in **Master Kalender**. |
| **Port `5000` is already in use** | Another local process or previous Flask instance is bound to `5000`. | Stop the existing process or set `FLASK_PORT=5050` in `.env` before running `python app.py`. |

---

## Roadmap

- [x] Normalized SQLAlchemy schema & Alembic migrations (`0001`–`0006`) replacing legacy tables
- [x] Idempotent Flask CLI seeder (`flask seed` & `flask fresh-db`) with demo accounts for all 5 roles
- [x] Modular `app/services/` layer for attendance TLM/PSW, HRIS, master files, and Excel/PDF exports
- [x] Deep Operational Navy + SAR Safety Orange UI overhaul with self-hosted `app/static/vendor/` assets
- [x] Security hardening (CSRF protection, rate-limited login, RBAC decorators, upload magic-byte validation, custom `403`/`404`/`500` pages)
- [ ] Production WSGI deployment (`gunicorn` / `waitress`) behind HTTPS reverse proxy with `FLASK_DEBUG=0` & `SESSION_COOKIE_SECURE=1`
- [ ] Automated pytest regression suite for attendance calculation & multi-level authorization flows

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for full details.
