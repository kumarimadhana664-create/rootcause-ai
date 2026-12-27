# ROOTCAUSE AI

**Autonomous Multi-Agent Incident Detection, Root-Cause Diagnosis & Human-Gated Remediation Planning Platform (READ-ONLY)**

**Live Streamlit Demo:** https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/

**Demo Video (2 min 30 s):** [docs/demo/rootcause_ai_demo_v2.mp4](docs/demo/rootcause_ai_demo_v2.mp4)

ROOTCAUSE AI observes live or simulated system telemetry, detects statistical and multivariate anomalies, coordinates a five-agent LangGraph investigation pipeline, identifies probable root causes with transparent evidence-weighted scoring, and generates Round 2 remediation approval packages — including 8-dimension risk assessment, validation criteria, and rollback planning — all under a **strictly READ-ONLY monitoring boundary** with Argon2id authentication, Role-Based Access Control (RBAC), and a **mandatory Human Approval Gate** that stops at `Pending Approval` with zero infrastructure execution.

> **Demonstration & External Integration Notice:**
> - Built-in telemetry scenarios (including `db_connection_exhaustion`) are explicitly labeled **`SIMULATED`** in the UI, API responses, and exported reports.
> - Live infrastructure metrics require a reachable **Prometheus** server (`MONITORING_MODE=prometheus`). Missing metrics are reported as `N/A` and never treated as zero.
> - Optional LLM synthesis (`openai`, `gemini`, `anthropic`) requires your own API key (`LLM_API_KEY`); local **Ollama** or the built-in **deterministic** engine require no paid API keys.
> - **No screenshots, benchmark numbers, or production deployment claims are fabricated in this README.**

---

## How to Evaluate — Live Demo Steps (for judges)

**Live demo:** https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/ · **Demo video (2 min 30 s):** [docs/demo/rootcause_ai_demo_v2.mp4](docs/demo/rootcause_ai_demo_v2.mp4) · **Source code:** https://github.com/kumarimadhana664-create/rootcause-ai

1. Open the **live link** above and wait for the app to load (Streamlit cold start may take 20–40 seconds).
2. **Create an account** on the login page, then **Sign In**.
   - The sidebar/navigation does not appear on the login page by design (`showSidebarNavigation = false` in `.streamlit/config.toml`); it appears inside the app after login.
   - Register a fresh account and run the full analysis yourself. The first account created receives the **Admin** role; subsequent accounts receive **Viewer** access.
3. After login, use the sidebar to open **Main Dashboard**.
4. Confirm the badges `READ-ONLY`, `SIMULATED DEMO` and `HUMAN APPROVAL GATE`, then select the `db_connection_exhaustion` scenario and click **Apply Scenario** (optional — sample data can also be loaded).
5. Click **Run 5-Agent Investigation**. Monitoring → Anomaly Detection → Investigation → Root Cause Diagnosis → Evidence & Confidence run in sequence, and the Level 2 approval package is assembled.
6. Open **Root Cause Analysis / Diagnosis** to see the verdict (database connection pool exhaustion, 96/100 in the demo), confirmed facts vs. unverified hypotheses, and the Evidence Explorer.
7. Open **Risk Assessment** for the 8-dimension risk and impact analysis, and **Validation & Rollback** for the metric-aware validation plan and per-recommendation rollback plan.
8. Open **Approval Centre** and confirm the package is at `Pending Approval` with `NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE` — nothing is executed.
9. Press refresh on a results page and reopen the pages — the diagnosis, risk and approval package remain available (see "How the Streamlit Database Works" below).

No production outage is needed: the built-in simulator streams healthy telemetry and an injectable incident, always labeled `SIMULATED`.

### How the Streamlit Database Works (what is stored, and where)

The live Streamlit app is **database-backed with a local SQLite database** — no external database server is required for evaluation.

- **Database file:** `data/rootcause_incidents.db` (SQLite, WAL mode). The path is configured by `database_path` in `backend/config.py` and defaults to `<repo>/data/rootcause_incidents.db`. It is created and migrated automatically on startup (`init_database` in `backend/database/models.py`); it is intentionally not committed to git (`data/*.db` is in `.gitignore`).
- **What is stored:** user accounts and roles (`users`, with Argon2id password hashes — never plain passwords), login sessions and failed-login attempts (`sessions`, `login_attempts` — this powers brute-force lockout), incidents (`incidents`), every agent run (`agent_runs`), metric snapshots (`metric_snapshots`), audit logs (`audit_logs`), performance samples (`performance_samples`), and approval packages and decisions (`approval_packages`, `approval_decisions`).
- **Streamlit session state:** while you browse, Streamlit also keeps the current page, theme and sign-in tokens in `st.session_state`. On a page refresh the app reloads the latest diagnosis, risk and approval package from SQLite, so your results persist instead of disappearing.
- **For Round 2 evaluation:** because the database starts empty on a fresh deployment, evaluators simply register their own account (first account = Admin, later accounts = Viewer) and run their own investigation. There is no pre-seeded demo account to remember, and nothing in the database can change any infrastructure — the app is read-only and stops at the human approval gate.
- **Local run:** the same file is used locally. Run the FastAPI backend and the Streamlit frontend (Section 6); the database is created at `data/rootcause_incidents.db` on first launch. To reset the demo, stop the app and delete that file (plus any `-wal`/`-shm` files), then restart.

### Demo Video — What It Shows

The 2 min 30 s walkthrough (`docs/demo/rootcause_ai_demo_v2.mp4`) covers:

- Secure sign-in, live health cards, workflow progress, and the on-screen `READ-ONLY` badge.
- The built-in simulator: healthy telemetry, then an injected `db_connection_exhaustion` incident (DB latency, API p95, DB pool usage, HTTP error rate).
- One-click **Run 5-Agent Investigation** and the clickable LangGraph pipeline (Monitoring → Anomaly Detection → Investigation → Root Cause Diagnosis → Evidence & Confidence).
- Anomaly detection (Z-score + IsolationForest), the evidence explorer with real log lines, and the verdict: **database connection pool exhaustion, 96/100 evidence score**.
- Confirmed facts separated from probable explanations, unverified alternatives, and missing evidence.
- Remediation recommendations, **8-dimension risk assessment**, baseline-derived validation thresholds, and a per-recommendation rollback plan.
- The **Approval Centre**, where everything stops at `Pending Approval` with `NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE` — nothing is executed.
- Audit trails, reports, performance tracking, role-based access with Argon2id, and **86/86 automated tests passing**.

---

## 1. Problem Statement
Modern distributed services emit high-volume metrics, logs, and infrastructure events. During latency spikes or outages, operators spend critical time manually correlating dashboards to separate downstream symptoms (e.g., high API latency) from underlying causes (e.g., database connection pool exhaustion), and then evaluating remediation risk, validation targets, and rollback readiness before acting.

## 2. Architecture & Workflows

### Level 1 Workflow — Detection & Root-Cause Diagnosis
```
[Simulated Telemetry (SIMULATED) / Prometheus GET API (REAL)]
                              |
                              v
                (1) Monitoring Agent
         [Collects metrics & behavior shifts]
                              |
                              v
              (2) Anomaly Detection Agent
         [Z-Score + IsolationForest; None-safe]
                              |
                 +------------+------------+
                 | No Anomaly              | Anomaly Detected
                 v                         v
               [END]           (3) Investigation Agent
                        [Logs, Events, Health, Dependencies]
                                           |
                                           v
                          (4) Root Cause Diagnosis Agent
                       [Causal Synthesis + Sanitized LLM /
                           Deterministic Fallback]
                                           |
                                           v
                         (5) Evidence & Confidence Agent
                     [0-100 Heuristic Score + Epistemic Tags]
```

### Level 2 Workflow — Remediation Planning & Human Approval Gate
```
[IncidentReport from Level 1]
              |
              v
  (1) Remediation Recommendation Engine
      [Unique ID, proposed action, reason, evidence refs, side effects, preconditions]
              |
              v
  (2) Risk Assessment Engine (8 Dimensions)
      [Technical, Security, Availability, Data Integrity,
       Performance, Downtime, Business Impact, Dependencies]
              |
              v
  (3) Validation Plan Engine
      [Pre-remediation baseline, expected measurements, threshold sources,
       numbered steps, success/failure criteria, observation period]
              |
              v
  (4) Rollback Plan Engine
      [Trigger conditions, responsible role, numbered steps, prerequisites,
       backups, recovery time, rollback validation, remaining risks]
              |
              v
  (5) Approval Package Assembly -> STOP AT "Pending Approval"
      [EXECUTION STATUS: NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE]
```

### AI Agent Responsibilities
1. **Monitoring Agent** — Collects CPU, memory, disk, network traffic/latency, API p95 response time, HTTP 5xx error rate, DB latency, and DB connection pool metrics from either the built-in simulator (`SIMULATED`) or GET-only Prometheus (`REAL`, with `None` for unavailable metrics).
2. **Anomaly Detection Agent** — Evaluates incoming snapshots against historical baselines using Z-score thresholds and cached Scikit-learn `IsolationForest` (`INFO`–`CRITICAL`).
3. **Investigation Agent** — Gathers read-only logs, correlated system/deployment events, service health states, and dependency topology around the anomaly window without fabricating missing sources.
4. **Root Cause Diagnosis Agent** — Separates symptoms from root causes, optionally queries Ollama/OpenAI/Gemini/Anthropic with prompt-injection sanitization, strict Pydantic schema validation (`LLMDiagnosisOutput`), remediation-command rejection, retries, and deterministic fallback.
5. **Evidence & Confidence Agent** — Validates diagnosis against gathered evidence, separates confirmed facts from unverified hypotheses and alternative causes, flags conflicting/missing signals, and computes a transparent `0–100` heuristic evidence score (not a calibrated probability).

---

## 3. Technology Stack
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, Uvicorn
- **Multi-Agent Orchestration**: LangGraph (`StateGraph`), bounded thread-pool timeouts, configurable LLM providers
- **Anomaly Detection**: Pandas, NumPy, Scikit-learn (`IsolationForest`)
- **Monitoring**: Built-in `SIMULATED` telemetry generator + GET-only Prometheus HTTP client
- **Security & Auth**: Argon2id (`argon2-cffi`), SHA-256 hashed opaque tokens, refresh token rotation + reuse detection, CSRF double-submit middleware, SSRF + DNS-rebinding validation, sliding-window rate limiting
- **Database**: SQLite (`WAL` mode)
- **Primary Frontend (Streamlit Cloud)**: Streamlit, Plotly, native animated Command Center hero (particle canvas, dual-ring AI Core orb, real count-up KPIs), interactive clickable 5-agent neural pipeline graph, animated radial confidence gauge, enterprise dark/light themes, `prefers-reduced-motion` support
- **Optional React Command Center (`web/`)**: React, TypeScript, Vite, Tailwind CSS, Framer Motion, React Flow, Recharts (separate frontend wired to the same FastAPI backend)
- **Resilience & Timeouts**: Configurable `LLM_TIMEOUT_SECONDS=30.0`, `AGENT_TIMEOUT_SECONDS=90.0`, bounded execution deadline, exponential backoff for transient errors (`timeout`, `429`, `5xx`), no retry on permanent errors (`400`, `401`, `403`, `404`, `422`), secret-safe structured logging, partial evidence preservation
- **Reporting & Testing**: ReportLab (PDF), RFC-4180 CSV export, Pytest (**86 passing tests**), GitHub Actions CI

---

## 4. Risk Assessment, Validation, Rollback & Human Approval Gate

- **8-Dimension Risk Assessment**: Evaluates Technical Risk, Security Risk, Availability Risk, Data Integrity Risk, Performance Impact, Downtime Possibility, Business Impact, and Dependencies & Prerequisites per recommendation and in aggregate, with blast radius and mitigation guidance. Uncertain assessments are flagged for manual review rather than inventing scores.
- **Validation Strategy**: Captures pre-remediation baseline, expected post-remediation measurements, threshold provenance (`derived_from_incident_baseline` vs. estimated), numbered validation steps, required metrics, success/failure criteria, and observation period.
- **Rollback Plan**: Documents trigger conditions, artifact/config to restore, responsible role, numbered rollback steps, prerequisites, backup requirements, estimated recovery time, rollback validation steps, and remaining risks (with an explicit disclaimer that rollback is not guaranteed).
- **Mandatory Human Approval Gate**: Every package starts at **`Pending Approval`** with **`EXECUTION STATUS: NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`**. Even when an Engineer or Admin records **`Approved – Not Executed`**, zero infrastructure changes are performed.

---

## 5. Read-Only Security & RBAC Design
- **Strictly GET-Only External Monitoring**: `ReadOnlyPrometheusClient` rejects `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, and `OPTIONS` before any network call.
- **Backend-Enforced RBAC**:
  - **Admin**: Full read/write including user management (`users:manage`), settings (`settings:write`), and Prometheus test (`integrations:manage`).
  - **Engineer**: Run workflows, switch simulator scenarios, generate approval packages, record approval decisions, update incident lifecycle, and read audit trail; cannot modify system settings or manage users.
  - **Viewer**: Strictly read-only access to dashboards, metrics, incidents, evidence, and approval packages; restricted buttons are disabled in the UI and rejected with HTTP `403` by FastAPI.
- **No Security-Bypass Fallback**: When FastAPI is reachable and returns any HTTP error (`401`, `403`, `404`, `409`, `422`, `500`), `frontend/api_client.py` **never** silently falls back to local in-process execution. Offline fallback runs only on genuine transport errors and still verifies session tokens and `ROLE_PERMISSIONS`.

---

## 6. Installation & Startup Instructions

```powershell
# Clone repository
git clone https://github.com/kumarimadhana664-create/rootcause-ai.git
cd rootcause-ai

# Install dependencies (virtual environment recommended)
pip install -r requirements.txt

# Copy environment template (optional)
Copy-Item .env.example .env
```

### Start the Application
**Terminal 1 — FastAPI Backend**
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Streamlit Frontend (Primary Live UI)**
```powershell
python -m streamlit run frontend/app.py
```

**Optional Terminal 3 — React Command Center (`web/`)**
```powershell
cd web
npm install
npm run dev
```
Open `http://localhost:8501` (Streamlit) or `http://localhost:5173` (React Command Center). On first launch, register the initial account (assigned **Admin**); subsequent self-registrations receive **Viewer** (or disable public registration via `ALLOW_PUBLIC_REGISTRATION=false`).

---

## 7. Round 2 Live Demonstration Script (`db_connection_exhaustion` — SIMULATED)

> **Data Source Notice:** This demonstration scenario uses explicitly labeled **`SIMULATED`** telemetry.

1. **Login**: Open `http://localhost:8501` and sign in as an **Admin** or **Engineer**.
2. **Dashboard**: Confirm top bar displays `READ-ONLY`, `SIMULATED DEMO`, and `FastAPI Connected`.
3. **Select Scenario**: Choose `db_connection_exhaustion` in the Telemetry Scenario selector and click **Apply Scenario**.
4. **Run Workflow**: Click **Run 5-Agent Investigation** (LangGraph executes Monitoring → Anomaly → Investigation → Root Cause → Evidence and assembles the Level 2 Approval Package).
5. **Expected Output**:
   - Normal CPU/memory alongside elevated DB connection pool usage, DB latency, API p95 latency, and HikariPool timeout logs.
   - Incident created with probable root cause pointing to database connection pool exhaustion and a heuristic `0–100` confidence score.
6. **Root Cause Analysis**: Open **AI Root-Cause Analysis** to walk evaluators through the causal chain (`Anomaly → Investigation → Evidence → Root Cause`), confirmed observations vs. AI hypotheses vs. alternative causes, and incident timeline.
7. **Remediation Recommendations**: Open **Remediation Recommendations** to show unique recommendation IDs, evidence refs, technical/business impact, side effects, dependencies, preconditions, and `NOT EXECUTED` status.
8. **Risk Assessment**: Open **Risk Assessment** to inspect all 8 risk dimensions, blast radius, and mitigations.
9. **Validation & Rollback**: Open **Validation & Rollback** to show the baseline, expected targets, threshold sources, numbered validation steps, and numbered rollback procedure.
10. **Approval Centre**: Open **Approval Centre** to present sections **A–K** together, confirm the safety banner (`HUMAN APPROVAL REQUIRED` / `NO INFRASTRUCTURE CHANGES HAVE BEEN APPLIED` / `EXECUTION STATUS: NOT EXECUTED`), and **leave the package at `Pending Approval`**.
11. **Prove RBAC (Optional)**: Sign in as a **Viewer** to verify restricted buttons are disabled and backend endpoints return HTTP `403`.

---

## 8. Testing

```powershell
python -m pytest -v
python -m compileall -q backend frontend tests
```

Latest verified result: **86/86 tests passing** (`compileall` exit code `0`).

Tests cover:
- HTTP `401`/`403`/`404`/`500` errors never triggering local fallback in `frontend/api_client.py`
- Offline fallback still enforcing Viewer/RBAC restrictions
- Admin vs. Engineer vs. Viewer permission enforcement on FastAPI routes
- Sidebar navigation synchronization (`sync_navigation_state`)
- Full Level 1 & Level 2 `db_connection_exhaustion` workflow
- Recommendation-to-evidence traceability, all 8 risk dimensions, validation criteria, and rollback completeness
- Mandatory `Pending Approval` state, zero infrastructure execution, and no unauthorized approval decisions
- GET-only Prometheus enforcement, missing metrics as `None` (never `0`), SSRF/DNS-rebinding, CSRF, rate limiting, and SQLite persistence

---

## 9. Limitations
- **Email Infrastructure**: Email verification and SMTP password reset are not configured.
- **Single-Node SQLite**: Suitable for single-node evaluation/demo deployments; multi-node scale requires migrating to PostgreSQL.
- **Read-Only Scope**: ROOTCAUSE AI intentionally performs **zero automated remediation**; all findings stop at the human approval gate.
