# ROOTCAUSE AI

**Autonomous Multi-Agent Incident Detection, Root-Cause Diagnosis & Human-Gated Remediation Planning Platform (READ-ONLY)**

**Live Streamlit Demo:** https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/

**Demo Video (2 min 30 s):** [Watch/download the demo video on GitHub](https://github.com/kumarimadhana664-create/rootcause-ai/blob/main/docs/demo/rootcause_ai_demo_v2.mp4) · [Direct MP4 link](https://github.com/kumarimadhana664-create/rootcause-ai/raw/refs/heads/main/docs/demo/rootcause_ai_demo_v2.mp4)

ROOTCAUSE AI observes live or simulated system telemetry, detects statistical and multivariate anomalies, coordinates a five-agent LangGraph investigation pipeline, identifies probable root causes with transparent evidence-weighted scoring, and generates Round 2 remediation approval packages — including 8-dimension risk assessment, validation criteria, and rollback planning — all under a **strictly READ-ONLY monitoring boundary** with Argon2id authentication, Role-Based Access Control (RBAC), and a **mandatory Human Approval Gate** that stops at `Pending Approval` with zero infrastructure execution.

> **Demonstration & External Integration Notice:**
> - Built-in telemetry scenarios (including `db_connection_exhaustion`) are explicitly labeled **`SIMULATED`** in the UI, API responses, and exported reports.
> - Live infrastructure metrics require a reachable **Prometheus** server (`MONITORING_MODE=prometheus`). Missing metrics are reported as `N/A` and never treated as zero.
> - Optional LLM synthesis (`openai`, `gemini`, `anthropic`) requires your own API key (`LLM_API_KEY`); local **Ollama** or the built-in **deterministic** engine require no paid API keys.
> - **No screenshots, benchmark numbers, or production deployment claims are fabricated in this README.**

---

## How to Evaluate — Live Demo Steps (for judges)

**Live demo:** https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/ · **Demo video:** https://github.com/kumarimadhana664-create/rootcause-ai/blob/main/docs/demo/rootcause_ai_demo_v2.mp4 · **Source code:** https://github.com/kumarimadhana664-create/rootcause-ai

### Recommended 5-minute judging path

1. Open the **live link** above and wait for the app to load. Streamlit cold starts may take 20–40 seconds.
2. On the login page, register a fresh account and **Sign In**. The first account created receives the **Admin** role; subsequent self-registrations receive **Viewer** access. The sidebar intentionally appears only after authentication.
3. Open **Main Dashboard** from the sidebar and confirm the `READ-ONLY`, `SIMULATED DEMO`, and `HUMAN APPROVAL GATE` badges.
4. In the telemetry scenario selector, choose `db_connection_exhaustion` and click **Apply Scenario**. This uses built-in simulated telemetry; no production infrastructure or credentials are needed.
5. Click **Run 5-Agent Investigation** and watch Monitoring → Anomaly Detection → Investigation → Root Cause Diagnosis → Evidence & Confidence complete in sequence.
6. Open **AI Root-Cause Analysis** and **Evidence Explorer** to inspect the causal chain, correlated simulated logs, confirmed observations, unverified alternatives, evidence gaps, and the heuristic confidence score.
7. Open **Remediation Recommendations**, **Risk Assessment**, and **Validation & Rollback** to review evidence references, all 8 risk dimensions, baseline-derived thresholds, validation steps, and rollback steps.
8. Open **Approval Centre** and leave the package at `Pending Approval`. Confirm the safety banner shows `HUMAN APPROVAL REQUIRED`, `NO INFRASTRUCTURE CHANGES HAVE BEEN APPLIED`, and `EXECUTION STATUS: NOT EXECUTED`.
9. Optionally open **Reports**, **Performance Monitoring**, and **Audit Trail** (Engineer/Admin) to inspect exports, runtime metrics, and audit events.

No production outage is needed: the built-in simulator streams healthy telemetry and an injectable incident, always labeled `SIMULATED`.

### What the demo video shows

The 2 min 30 s walkthrough (`docs/demo/rootcause_ai_demo_v2.mp4`) covers:

- Secure sign-in, live health cards, workflow progress, and the on-screen `READ-ONLY` badge.
- The built-in simulator: healthy telemetry, then an injected `db_connection_exhaustion` incident with DB latency, API p95 latency, DB pool usage, and HTTP error-rate changes.
- One-click **Run 5-Agent Investigation** and the clickable LangGraph pipeline.
- Anomaly detection using Z-score and IsolationForest, plus the searchable Evidence Explorer.
- The causal diagnosis view separating confirmed facts, probable explanations, unverified alternatives, and missing evidence.
- Remediation recommendations, **8-dimension risk assessment**, baseline-derived validation thresholds, and per-recommendation rollback planning.
- The **Approval Centre**, where the workflow stops at `Pending Approval` with `NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`.
- Audit trails, PDF/CSV reports, performance tracking, RBAC, and the repository’s automated test result.

### Important evaluation boundaries

- The default demo uses **simulated** telemetry. Prometheus is optional and is queried through a GET-only client when explicitly configured.
- ROOTCAUSE AI plans remediation but does not execute infrastructure changes. Keep the package at `Pending Approval` during judging.
- The `0–100` confidence value is a transparent heuristic evidence score, not a calibrated probability.
- Do not enter production passwords, API tokens, or sensitive infrastructure details into the public demo.

### How the Streamlit Database Works (what is stored, and where)

The live Streamlit app is **database-backed with a local SQLite database** — no external database server is required for evaluation.

- **Database file:** `data/rootcause_incidents.db` (SQLite, WAL mode). The path is configured by `database_path` in `backend/config.py` and defaults to `<repo>/data/rootcause_incidents.db`. It is created and migrated automatically on startup; it is intentionally not committed to git (`data/*.db` is in `.gitignore`).
- **What is stored:** user accounts and roles, Argon2id password hashes, login sessions and failed-login attempts, incidents, agent runs, metric snapshots, audit logs, performance samples, approval packages, and approval decisions.
- **Streamlit session state:** while you browse, Streamlit keeps the current page, theme, and sign-in tokens in `st.session_state`. On refresh, the app reloads the latest diagnosis, risk, and approval package from SQLite.
- **For Round 2 evaluation:** a fresh deployment starts with an empty database. Register an account and run the investigation yourself; there is no pre-seeded demo password.
- **Local reset:** stop the app and delete `data/rootcause_incidents.db` plus any `-wal`/`-shm` files, then restart.

---

## 1. Problem Statement
Modern distributed services emit high-volume metrics, logs, and infrastructure events. During latency spikes or outages, operators spend critical time manually correlating dashboards to separate downstream symptoms (e.g., high API latency) from underlying causes (e.g., database connection pool exhaustion), and then evaluating remediation risk, validation targets, and rollback readiness before acting.

## 2. Architecture & Workflows
### Level 1 Workflow — Detection & Root-Cause Diagnosis
```text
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
```text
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
4. **Root Cause Diagnosis Agent** — Separates symptoms from root causes, optionally queries Ollama/OpenAI/Gemini/Anthropic with prompt-injection sanitization, strict Pydantic schema validation, retries, and deterministic fallback.
5. **Evidence & Confidence Agent** — Validates diagnosis against gathered evidence, separates confirmed facts from unverified hypotheses and alternative causes, flags conflicting/missing signals, and computes a transparent `0–100` heuristic evidence score.

---

## 3. Technology Stack
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, Uvicorn
- **Multi-Agent Orchestration**: LangGraph (`StateGraph`), bounded thread-pool timeouts, configurable LLM providers
- **Anomaly Detection**: Pandas, NumPy, Scikit-learn (`IsolationForest`)
- **Monitoring**: Built-in `SIMULATED` telemetry generator + GET-only Prometheus HTTP client
- **Security & Auth**: Argon2id (`argon2-cffi`), SHA-256 hashed opaque tokens, refresh token rotation + reuse detection, CSRF double-submit middleware, SSRF + DNS-rebinding validation, sliding-window rate limiting
- **Database**: SQLite (`WAL` mode)
- **Primary Frontend (Streamlit Cloud)**: Streamlit, Plotly, native animated Command Center hero, interactive clickable 5-agent neural pipeline graph, confidence gauge, themes, and reduced-motion support
- **Optional React Command Center (`web/`)**: React, TypeScript, Vite, Tailwind CSS, Framer Motion, React Flow, Recharts
- **Resilience & Timeouts**: Configurable LLM/agent timeouts, exponential backoff for transient errors, no retry on permanent errors, secret-safe structured logging, partial evidence preservation
- **Reporting & Testing**: ReportLab (PDF), RFC-4180 CSV export, Pytest, GitHub Actions CI

---

## 4. Risk Assessment, Validation, Rollback & Human Approval Gate
- **8-Dimension Risk Assessment**: Evaluates Technical Risk, Security Risk, Availability Risk, Data Integrity Risk, Performance Impact, Downtime Possibility, Business Impact, and Dependencies & Prerequisites per recommendation and in aggregate, with blast radius and mitigation guidance.
- **Validation Strategy**: Captures pre-remediation baseline, expected post-remediation measurements, threshold provenance, numbered validation steps, required metrics, success/failure criteria, and observation period.
- **Rollback Plan**: Documents trigger conditions, artifact/config to restore, responsible role, numbered rollback steps, prerequisites, backup requirements, estimated recovery time, rollback validation steps, and remaining risks.
- **Mandatory Human Approval Gate**: Every package starts at **`Pending Approval`** with **`EXECUTION STATUS: NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`**. Even when an Engineer or Admin records **`Approved – Not Executed`**, zero infrastructure changes are performed.

---

## 5. Read-Only Security & RBAC Design
- **Strictly GET-Only External Monitoring**: `ReadOnlyPrometheusClient` rejects `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, and `OPTIONS` before any network call.
- **Backend-Enforced RBAC**:
  - **Admin**: Full read/write including user management, settings, and Prometheus test.
  - **Engineer**: Run workflows, switch simulator scenarios, generate approval packages, record approval decisions, update incident lifecycle, and read audit trail; cannot modify settings or manage users.
  - **Viewer**: Strictly read-only access to dashboards, metrics, incidents, evidence, and approval packages; restricted buttons are disabled in the UI and rejected with HTTP `403` by FastAPI.
- **No Security-Bypass Fallback**: HTTP errors from FastAPI never silently trigger local execution. Offline fallback runs only on genuine transport errors and still verifies session tokens and permissions.

---

## 6. Installation & Startup Instructions

```bash
# Clone repository
git clone https://github.com/kumarimadhana664-create/rootcause-ai.git
cd rootcause-ai

# Optional: create and activate a virtual environment
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1

# Install dependencies
python -m pip install -r requirements.txt

# Optional configuration; the defaults use simulated telemetry and deterministic diagnosis
# macOS/Linux: cp .env.example .env
# Windows PowerShell: Copy-Item .env.example .env
```

### Start the Application

**Terminal 1 — FastAPI Backend**
```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Streamlit Frontend (Primary Live UI)**
```bash
python -m streamlit run frontend/app.py
```

Open `http://localhost:8501`. On first launch, register the initial account (assigned **Admin**); subsequent self-registrations receive **Viewer**. The optional React Command Center can be started separately:

```bash
cd web
npm install
npm run dev
```

Open `http://localhost:5173` for the React frontend. The Streamlit UI at `http://localhost:8501` is the primary judging path documented above.

---

## 7. Round 2 Live Demonstration Script (`db_connection_exhaustion` — SIMULATED)

> **Data Source Notice:** This demonstration scenario uses explicitly labeled **`SIMULATED`** telemetry.

1. **Login**: Open `http://localhost:8501` and sign in as an **Admin** or **Engineer**.
2. **Dashboard**: Confirm top bar displays `READ-ONLY`, `SIMULATED DEMO`, and `FastAPI Connected`.
3. **Select Scenario**: Choose `db_connection_exhaustion` in the Telemetry Scenario selector and click **Apply Scenario**.
4. **Run Workflow**: Click **Run 5-Agent Investigation** to assemble the Level 2 Approval Package.
5. **Expected Output**: Normal CPU/memory alongside elevated DB connection pool usage, DB latency, API p95 latency, and HikariPool timeout logs; the probable root cause points to database connection pool exhaustion with a heuristic `0–100` confidence score.
6. **Root Cause Analysis**: Open **AI Root-Cause Analysis** to walk through the causal chain, confirmed observations, AI hypotheses, alternative causes, and the incident timeline.
7. **Remediation Recommendations**: Inspect unique recommendation IDs, evidence references, technical/business impact, side effects, dependencies, preconditions, and `NOT EXECUTED` status.
8. **Risk Assessment**: Inspect all 8 risk dimensions, blast radius, and mitigations.
9. **Validation & Rollback**: Review the baseline, expected targets, threshold sources, numbered validation steps, and numbered rollback procedure.
10. **Approval Centre**: Confirm `HUMAN APPROVAL REQUIRED`, `NO INFRASTRUCTURE CHANGES HAVE BEEN APPLIED`, and `EXECUTION STATUS: NOT EXECUTED`; leave the package at `Pending Approval`.
11. **Prove RBAC (Optional)**: Sign in as a **Viewer** to verify restricted buttons are disabled and backend endpoints return HTTP `403`.

---

## 8. Testing

```bash
python -m pytest -v
python -m compileall -q backend frontend tests
```

The repository includes GitHub Actions CI that runs the Pytest suite and Python compile check on pushes and pull requests to `main`. Tests cover:

- HTTP `401`/`403`/`404`/`500` errors never triggering local fallback in `frontend/api_client.py`
- Offline fallback still enforcing Viewer/RBAC restrictions
- Admin vs. Engineer vs. Viewer permission enforcement on FastAPI routes
- Sidebar navigation synchronization
- Full Level 1 & Level 2 `db_connection_exhaustion` workflow
- Recommendation-to-evidence traceability, all 8 risk dimensions, validation criteria, and rollback completeness
- Mandatory `Pending Approval` state, zero infrastructure execution, and no unauthorized approval decisions
- GET-only Prometheus enforcement, missing metrics as `None` (never `0`), SSRF/DNS-rebinding, CSRF, rate limiting, and SQLite persistence

---

## 9. Limitations
- **Email Infrastructure**: Email verification and SMTP password reset are not configured.
- **Single-Node SQLite**: Suitable for single-node evaluation/demo deployments; multi-node scale requires migrating to PostgreSQL.
- **Read-Only Scope**: ROOTCAUSE AI intentionally performs zero automated remediation; all findings stop at the human approval gate.
