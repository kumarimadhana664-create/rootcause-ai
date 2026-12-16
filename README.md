# ROOTCAUSE AI

**Autonomous Multi-Agent Incident Detection and Root Cause Diagnosis System**

Developed for the Unstop Level 01 Challenge: *"Detection and Root Cause Diagnosis"*.

ROOTCAUSE AI continuously observes live or simulated system telemetry, detects statistical and multivariate anomalies, coordinates a five-agent LangGraph investigation pipeline, identifies probable root causes with explainable confidence scores, and generates audit-ready PDF and CSV diagnostic reports — all under a **strictly READ-ONLY security boundary**.

---

## 1. Problem Statement

Modern distributed services emit high-volume metrics, logs, and infrastructure events. During latency spikes or outages, operators spend critical time manually correlating dashboards to separate downstream symptoms (e.g., high API latency) from underlying causes (e.g., database connection pool exhaustion).

## 2. Proposed Solution

ROOTCAUSE AI automates detection and diagnosis using five specialized agents orchestrated via LangGraph:

1. **Monitoring Agent** — Collects CPU, memory, disk, network traffic/latency, API response time, HTTP 5xx error rate, DB latency, and DB connection pool metrics from either the built-in live simulator (`SIMULATED`) or a read-only Prometheus HTTP API (`REAL`).
2. **Anomaly Detection Agent** — Compares incoming telemetry against historical baselines using statistical Z-score thresholds and Scikit-learn `IsolationForest`, assigning `INFO`, `LOW`, `MEDIUM`, `HIGH`, or `CRITICAL` severity.
3. **Investigation Agent** — Retrieves read-only logs, correlated system/deployment events, service health states, and dependency topology around the anomaly window without fabricating missing sources.
4. **Root Cause Diagnosis Agent** — Separates symptoms from root causes, identifies the affected component, and explains *why* the incident happened (supporting deterministic evidence reasoning plus optional Ollama/OpenAI/Gemini/Anthropic synthesis).
5. **Evidence and Confidence Agent** — Validates the diagnosis against gathered evidence, flags conflicting signals and missing observability data, computes an explainable `0–100` confidence score, and compiles a structured incident report separating **Confirmed Observations**, **Probable Explanations**, and **Unverified Hypotheses**.

---

## 3. Technology Stack

- **Backend:** Python 3.11+, FastAPI, Pydantic v2, Uvicorn
- **Multi-Agent Orchestration:** LangGraph (`StateGraph`), configurable LLM provider (Ollama, OpenAI, Gemini, Anthropic) with deterministic fallback
- **Anomaly Detection:** Pandas, NumPy, Scikit-learn (`IsolationForest`)
- **Monitoring:** Built-in telemetry simulator + GET-only Prometheus HTTP API client
- **Database:** SQLite (local application history only)
- **Frontend:** Streamlit, Plotly, Enterprise CSS
- **Reporting & Testing:** ReportLab (PDF), CSV export, Pytest

---

## 4. Installation (Windows)

```powershell
cd D:\Projects\rootcause-ai

# Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

## 5. Environment Configuration

Copy `.env.example` to `.env` if you wish to customize defaults (no paid API keys are required):

```powershell
Copy-Item .env.example .env
```

Key settings:
- `MONITORING_MODE=simulated` (`simulated` or `prometheus`)
- `LLM_PROVIDER=deterministic` (`deterministic`, `ollama`, `openai`, `gemini`, `anthropic`)
- `READ_ONLY_MODE=true` (enforced; cannot be disabled)

---

## 6. Running the Project (Windows)

### Terminal 1 — Start FastAPI Backend
```powershell
cd D:\Projects\rootcause-ai
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Terminal 2 — Start Streamlit Dashboard
```powershell
cd D:\Projects\rootcause-ai
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py
```

Open `http://localhost:8501` in your browser.

*(Note: If you launch Streamlit standalone, the dashboard cleanly indicates `In-Process Engine` and still executes the real LangGraph workflow.)*

---

## 7. Demonstration Scenarios

Available in **Overview** and **Live Monitoring**:

1. `normal` — Nominal baseline across all services (no incident created)
2. `cpu_spike` — Compute worker CPU saturation
3. `memory_increase` — Gradual heap/memory leak growth
4. `db_connection_exhaustion` — **Flagship Demo:** Normal CPU & memory, rising DB connections (`~97%`), rising DB latency, elevated API p95 response time, and DB pool timeout logs -> diagnosed as **Database connection pool exhaustion**
5. `api_latency_increase` — Downstream payment gateway slowness
6. `http_500_spike` — Application regression after deployment rollout
7. `disk_anomaly` — Storage volume utilization surge on `orders-db`
8. `network_latency_increase` — Cross-AZ RTT congestion
9. `correlated_multi_anomaly` — Traffic surge triggering cascading multi-tier saturation

---

## 8. API Documentation

Once FastAPI is running, interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Service health & read-only verification status |
| `GET` | `/api/v1/overview` | System health summary, active incidents, recent metrics |
| `GET` | `/api/v1/metrics/live` | Collect latest live/simulated telemetry & logs |
| `GET` | `/api/v1/scenarios` | List simulator scenarios |
| `POST` | `/api/v1/simulator/scenario` | Switch internal simulator scenario |
| `POST` | `/api/v1/workflows/run` | Execute the 5-agent LangGraph investigation pipeline |
| `GET` | `/api/v1/incidents` | List persisted incidents |
| `GET` | `/api/v1/incidents/{incident_id}` | Full structured incident report |
| `GET` | `/api/v1/incidents/{incident_id}/report.pdf` | Download PDF diagnostic report |
| `GET` | `/api/v1/incidents/export.csv` | Export incident history as CSV |
| `GET` | `/api/v1/agents/runs` | View persisted 5-agent execution history |
| `GET` / `PUT` | `/api/v1/settings` | Read/update masked configuration |
| `GET` | `/api/v1/prometheus/test` | Verify GET-only Prometheus connectivity |

---

## 9. Read-Only Security Design

- All external Prometheus queries pass through `ReadOnlyPrometheusClient.validate_read_only_request`, rejecting any method other than `GET` with `ReadOnlyViolationError`.
- No infrastructure mutation tools, SSH clients, restart hooks, or automated remediation commands exist.
- API keys are masked as `********` before leaving the backend.
- Local SQLite storage (`data/rootcause_incidents.db`) is strictly isolated from monitored systems.

---

## 10. Running Tests

```powershell
cd D:\Projects\rootcause-ai
.\.venv\Scripts\python.exe -m pytest -v
```
