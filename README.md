# ROOTCAUSE AI

**Autonomous multi-agent incident detection, root-cause diagnosis, and human-gated remediation planning.**

> A read-only incident command center that turns telemetry, logs, and service context into evidence-backed diagnosis and safe remediation plans.

## Demo

- **Live Streamlit Demo:** [Open the application](https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/)
- **Demo Video:** [Watch on GitHub](https://github.com/kumarimadhana664-create/rootcause-ai/blob/main/docs/demo/rootcause_ai_demo_v2.mp4) · [Direct MP4 download](https://github.com/kumarimadhana664-create/rootcause-ai/raw/refs/heads/main/docs/demo/rootcause_ai_demo_v2.mp4)
- **Source Code:** [GitHub Repository](https://github.com/kumarimadhana664-create/rootcause-ai)

## Problem Statement

During production incidents, engineers must correlate metrics, logs, events, and dependencies under time pressure. ROOTCAUSE AI automates that investigation, explains the likely cause with supporting evidence, and prepares a risk-aware remediation package—while keeping all infrastructure changes behind a mandatory human approval gate.

## How It Works

```text
Telemetry (simulated or GET-only Prometheus)
                    |
                    v
Monitoring -> Anomaly Detection -> Investigation
                    |
                    v
Root Cause Diagnosis -> Evidence & Confidence
                    |
                    v
Recommendations -> Risk -> Validation -> Rollback
                    |
                    v
             Pending Approval
```

### Five-agent investigation pipeline

1. **Monitoring Agent** — collects system and application telemetry.
2. **Anomaly Detection Agent** — detects statistical and multivariate anomalies using Z-score and Isolation Forest analysis.
3. **Investigation Agent** — correlates logs, events, service health, and dependencies.
4. **Root Cause Diagnosis Agent** — separates symptoms from probable causes using deterministic or optional LLM-assisted analysis.
5. **Evidence & Confidence Agent** — validates the diagnosis and produces a transparent heuristic confidence score.

## Quick Evaluation Guide

1. Open the [live demo](https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/) and wait for the Streamlit app to load.
2. Register an account and sign in. The first account receives the **Admin** role; later accounts receive **Viewer** access.
3. Open **Main Dashboard** and select the simulated scenario `db_connection_exhaustion`.
4. Click **Apply Scenario**, then **Run 5-Agent Investigation**.
5. Review **AI Root-Cause Analysis**, **Evidence Explorer**, **Remediation Recommendations**, **Risk Assessment**, and **Validation & Rollback**.
6. Open **Approval Centre** and confirm the package remains at **Pending Approval** with **Execution Status: NOT EXECUTED**.

The demo uses simulated telemetry by default, so no production credentials or infrastructure are required.

## Key Features

- Read-only monitoring with simulated telemetry or GET-only Prometheus integration
- LangGraph-based multi-agent investigation workflow
- Z-score and Isolation Forest anomaly detection
- Evidence explorer with causal diagnosis and confidence scoring
- Remediation recommendations with evidence references
- Eight-dimension risk assessment
- Validation and rollback planning
- Argon2id authentication and Admin/Engineer/Viewer RBAC
- PDF and CSV incident reports
- SQLite persistence and audit trail
- Mandatory human approval gate with zero automated infrastructure execution

## Local Setup

### Requirements

- Python 3.11+
- Node.js (only for the optional React frontend)

### Install

```bash
git clone https://github.com/kumarimadhana664-create/rootcause-ai.git
cd rootcause-ai
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
```

### Run the application

Terminal 1 — FastAPI backend:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Terminal 2 — Streamlit frontend:

```bash
python -m streamlit run frontend/app.py
```

Open <http://localhost:8501>. The optional React frontend is available from `web/` with `npm install && npm run dev`.

## Safety Boundary

ROOTCAUSE AI is a planning and diagnosis system, not an automated remediation system:

- Built-in scenarios are labeled **SIMULATED**.
- Prometheus access is GET-only.
- Findings stop at **Pending Approval**.
- No infrastructure changes are executed automatically.
- The `0–100` confidence value is a heuristic evidence score, not a calibrated probability.

## Testing

```bash
python -m pytest -v
python -m compileall -q backend frontend tests
```

GitHub Actions runs the test suite and Python compile check on pushes and pull requests to `main`.

## License

This project is licensed under the [MIT License](LICENSE).
