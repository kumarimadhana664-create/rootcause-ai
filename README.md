# ROOTCAUSE AI

**Autonomous Multi-Agent Incident Detection, Investigation & Root-Cause Diagnosis Platform (READ-ONLY)**

ROOTCAUSE AI observes live or simulated system telemetry, detects statistical and multivariate anomalies, coordinates a five-agent LangGraph investigation pipeline, identifies probable root causes with transparent evidence-weighted scoring, and generates audit-ready PDF and CSV diagnostic reports — all under a **strictly READ-ONLY monitoring boundary** with Argon2id authentication and Role-Based Access Control (RBAC).

> **Demonstration & External Integration Notice:**
> - Built-in telemetry scenarios are explicitly labeled **`SIMULATED`** in the UI, API responses, and reports.
> - Live infrastructure metrics require a reachable **Prometheus** server (`MONITORING_MODE=prometheus`).
> - Optional LLM synthesis (`openai`, `gemini`, `anthropic`) requires your own API key (`LLM_API_KEY`); local **Ollama** or the built-in **deterministic** engine require no paid API keys.

---

## 1. Problem Statement
Modern distributed services emit high-volume metrics, logs, and infrastructure events. During latency spikes or outages, operators spend critical time manually correlating dashboards to separate downstream symptoms (e.g., high API latency) from underlying causes (e.g., database connection pool exhaustion).

## 2. Solution & Five-Agent Workflow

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
                                           |
                                           v
                  [SQLite WAL Repository + Audit & Perf Telemetry]
                                           |
                                           v
             [FastAPI REST API (RBAC) + Streamlit Console + PDF/CSV]
```

1. **Monitoring Agent** — Collects CPU, memory, disk, network traffic/latency, API p95 response time, HTTP 5xx error rate, DB latency, and DB connection pool metrics from either the built-in simulator (`SIMULATED`) or GET-only Prometheus (`REAL`, with `None` for unavailable metrics).
2. **Anomaly Detection Agent** — Evaluates incoming snapshots against historical baselines using Z-score thresholds and cached Scikit-learn `IsolationForest` (`INFO`–`CRITICAL`).
3. **Investigation Agent** — Gathers read-only logs, correlated system/deployment events, service health states, and dependency topology around the anomaly window without fabricating missing sources.
4. **Root Cause Diagnosis Agent** — Separates symptoms from root causes, optionally queries Ollama/OpenAI/Gemini/Anthropic with prompt-injection sanitization, strict Pydantic schema validation (`LLMDiagnosisOutput`), remediation-command rejection, retries, and deterministic fallback.
5. **Evidence & Confidence Agent** — Validates diagnosis against gathered evidence, flags conflicting signals and missing observability data, computes a transparent `0–100` heuristic evidence score (not a calibrated probability), and compiles the `IncidentReport`.

---

## 3. Technology Stack
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, Uvicorn
- **Multi-Agent Orchestration**: LangGraph (`StateGraph`), bounded thread-pool timeouts, configurable LLM providers
- **Anomaly Detection**: Pandas, NumPy, Scikit-learn (`IsolationForest`)
- **Monitoring**: Built-in `SIMULATED` telemetry generator + GET-only Prometheus HTTP client
- **Security & Auth**: Argon2id (`argon2-cffi`), SHA-256 hashed opaque tokens, refresh token rotation + reuse detection, CSRF double-submit middleware, SSRF + DNS-rebinding validation, Redis/local sliding-window rate limiting
- **Database**: SQLite (`WAL` mode, `schema_migrations` v3)
- **Frontend**: Streamlit, Plotly (dark & light themes, responsive layout)
- **Reporting & Testing**: ReportLab (PDF), RFC-4180 CSV export, Pytest, GitHub Actions CI

---

## 4. Key Features
- **14 Role-Aware Console Pages** (+ Login/Register): Main Dashboard, System Health, Live Metrics, Anomaly Detection, AI Root-Cause Analysis, Incident Investigation (with lifecycle status tracking), Evidence Explorer, AI Agent Activity, Reports & Exports, Performance Monitoring, User Profile & Account Settings, System Settings, Admin Dashboard, and Security & Audit Logs.
- **RBAC Enforcement**: `Admin`, `Engineer`, and `Viewer` permissions enforced on every FastAPI route. Atomic `BEGIN IMMEDIATE` first-user Admin bootstrap prevents concurrent registration races.
- **Runtime Performance Telemetry**: Tracks API Avg/P50/P95/P99 latency, DB connect vs. query latency, AI workflow & per-agent latency, RPS, error rate, and timeout counts persisted to SQLite (`performance_samples`).
- **Audit-Ready Exports**: Downloadable PDF diagnostic reports and CSV incident exports with formula-injection protection.

---

## 5. Installation & Local Setup (Windows / Linux / macOS)

```powershell
# Clone repository
git clone https://github.com/kumarimadhana664-create/rootcause-ai.git
cd rootcause-ai

# Install dependencies
pip install -r requirements.txt

# Copy environment template (optional)
Copy-Item .env.example .env
```

### Run Locally
**Terminal 1 — FastAPI Backend**
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Streamlit Frontend**
```powershell
python -m streamlit run frontend/app.py
```

Open `http://localhost:8501`. On first launch, register the initial account (assigned **Admin**); subsequent self-registrations receive **Viewer** (or disable public registration via `ALLOW_PUBLIC_REGISTRATION=false`).

### Flagship Demo Flow
1. Sign in and open **Main Dashboard**.
2. Select **`db_connection_exhaustion`** (`SIMULATED`) and click **Run 5-Agent Investigation**.
3. Observe normal CPU/memory alongside `~97%` DB connection pool saturation, DB latency, API p95 latency, and HikariPool timeout logs.
4. Open **AI Root-Cause Analysis** to inspect the causal chain, epistemic evidence breakdown, recommendations, and download the PDF report.

---

## 6. API Documentation
Interactive OpenAPI docs are enabled in non-production environments at `http://127.0.0.1:8000/docs` (disabled when `ENVIRONMENT=production`).

| Method | Endpoint | Auth / Role | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/health` | Public | Liveness & read-only status |
| `GET` | `/api/v1/ready` | Public | Readiness probe (`200` / `503` on DB failure) |
| `POST` | `/api/v1/auth/register` | Public (toggleable) | Register user (atomic first-user Admin) |
| `POST` | `/api/v1/auth/login` | Public | Authenticate & issue rotated tokens + cookies |
| `POST` | `/api/v1/auth/refresh` | Refresh token | Rotate refresh token with reuse detection |
| `POST` | `/api/v1/auth/logout` | Authenticated | Revoke session & clear cookies |
| `GET` | `/api/v1/overview` | `dashboard:read` | System health, KPIs, and recent incidents |
| `GET` | `/api/v1/metrics/live` | `metrics:read` | Live Prometheus or simulated telemetry |
| `POST` | `/api/v1/workflows/run` | `workflows:run` | Run the 5-agent LangGraph investigation |
| `GET` | `/api/v1/incidents` | `incidents:read` | List persisted incident reports |
| `PATCH` | `/api/v1/incidents/{id}/lifecycle` | `incidents:write` | Update `active` / `investigating` / `resolved` |
| `GET` | `/api/v1/incidents/{id}/report.pdf` | `reports:export` | Download PDF diagnostic report |
| `GET` | `/api/v1/incidents/export.csv` | `reports:export` | Export incident history as CSV |
| `GET` | `/api/v1/performance` | `metrics:read` | Runtime API, DB, and AI latency percentiles |
| `GET` / `PUT` | `/api/v1/settings` | `settings:read` / `write` | Read/update masked configuration |
| `GET` / `PUT` | `/api/v1/admin/users` | `users:manage` (Admin) | Manage user roles and active status |
| `GET` | `/api/v1/audit/logs` | `audit:read` (Admin) | View redacted security audit logs |

---

## 7. Testing

```powershell
python -m pytest -v
python -m compileall -q backend frontend
```

Tests cover anomaly detection, missing-data `None` handling, LLM schema/guardrail fallback, GET-only Prometheus enforcement, Argon2id hashing, atomic concurrent first-user registration, RBAC, refresh-token reuse revocation, brute-force lockout, CSRF, SSRF + DNS-rebinding protection, rate limiting, SQLite readiness failure (`503`), concurrent workflows, and PDF/CSV exports.

---

## 8. Deployment & Security
- **Docker**: See [Dockerfile](Dockerfile) and [docker-compose.yml](docker-compose.yml).
- **Production & Recovery Guide**: See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for TLS termination, `COOKIE_SECURE=true`, `ALLOW_PRIVATE_INTEGRATIONS=false`, Redis rate limiting, and SQLite hot backup/restore commands.
- **Security Architecture**: See [docs/SECURITY.md](docs/SECURITY.md).

---

## 9. Limitations & Future Improvements
- **Email Infrastructure**: Email verification and SMTP password reset are not included because no mail server is configured.
- **Single-Node SQLite**: SQLite (`WAL` mode) works well for single-node deployments; high-scale multi-node deployments should migrate to PostgreSQL.
- **Read-Only Scope**: RootCause AI intentionally performs **zero automated remediation**; all findings are diagnostic and require human operator review.
