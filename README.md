# ROOTCAUSE AI

**Multi-agent incident detection, evidence-backed root-cause diagnosis, and human-gated remediation planning.**

A read-only incident investigation command center for correlating telemetry, logs, events, and service dependencies into explainable findings and risk-aware remediation plans.

[Live Streamlit Demo](https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/) · [Demo Video](https://github.com/kumarimadhana664-create/rootcause-ai/blob/main/docs/demo/rootcause_ai_demo_v2.mp4) · [Source Code](https://github.com/kumarimadhana664-create/rootcause-ai)

## Problem

During production incidents, engineers must correlate metrics, logs, events, and dependencies under time pressure. ROOTCAUSE AI supports that investigation by identifying anomalies, correlating evidence, proposing probable causes, and preparing remediation plans for human review.

## Architecture

```mermaid
flowchart TD
    A[Simulated telemetry or read-only Prometheus] --> B[Monitoring Agent]
    B --> C[Anomaly Detection Agent]
    C --> D[Investigation Agent]
    D --> E[Root Cause Diagnosis Agent]
    E --> F[Evidence and Confidence Agent]
    F --> G[Remediation Recommendations]
    G --> H[Risk Assessment]
    H --> I[Validation and Rollback Plan]
    I --> J[Pending Human Approval]
    J --> K[No automated infrastructure execution]
```

### Investigation agents

| Agent | Responsibility |
| --- | --- |
| Monitoring | Collect system and application telemetry |
| Anomaly Detection | Identify statistical and multivariate anomalies |
| Investigation | Correlate logs, events, health and dependencies |
| Root Cause Diagnosis | Separate symptoms from probable causes |
| Evidence & Confidence | Validate supporting evidence and calculate a heuristic confidence score |

## Quick evaluation

1. Open the [live demo](https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/).
2. Register and sign in. The first account receives Admin access; later accounts receive Viewer access.
3. Open **Main Dashboard** and select `db_connection_exhaustion`.
4. Click **Apply Scenario**, then **Run 5-Agent Investigation**.
5. Review root-cause analysis, evidence, remediation recommendations, risk assessment, and validation and rollback plans.
6. Open **Approval Centre** and check for **Pending Approval** and **Execution Status: NOT EXECUTED**.

The default demonstration uses simulated telemetry; production credentials are not required.

## Key capabilities

- Read-only monitoring and GET-only Prometheus integration
- LangGraph-based multi-agent investigation
- Z-score and Isolation Forest anomaly detection
- Evidence explorer and causal diagnosis
- Optional LLM-assisted analysis alongside deterministic diagnosis
- Evidence-linked remediation recommendations
- Eight-dimension risk assessment and rollback planning
- Argon2id authentication and Admin/Engineer/Viewer RBAC
- SQLite persistence, audit trail, and PDF/CSV reports
- Mandatory human approval gate without automated infrastructure execution

## Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | Streamlit; optional React frontend |
| Backend | Python, FastAPI |
| Agent workflow | LangGraph |
| Anomaly detection | Z-score, Isolation Forest |
| Persistence | SQLite |
| Authentication | Argon2id |
| Validation | pytest, GitHub Actions |

## Local setup

Requirements: Python 3.11+; Node.js only for the optional React frontend.

```bash
git clone https://github.com/kumarimadhana664-create/rootcause-ai.git
cd rootcause-ai
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS/Linux
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

Start the FastAPI backend in terminal 1:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Start the Streamlit frontend in terminal 2, using the same virtual environment:

```bash
python -m streamlit run frontend/app.py
```

Open http://localhost:8501. The optional React frontend is available in `web/`.

## Validation

```bash
python -m pytest -v
python -m compileall -q backend frontend tests
```

The submission audit reports **88 passing tests** and **9 simulated scenarios**. GitHub Actions runs tests and compilation checks on pushes and pull requests to main. These results describe the recorded validation run; live deployment availability is separate and was not independently verified during that audit.

## Safety and limitations

- Built-in scenarios are labeled **SIMULATED**.
- Prometheus access is GET-only.
- Findings stop at **Pending Approval**.
- No automated infrastructure changes are executed.
- Confidence is a heuristic evidence score, not a calibrated probability.
- A probable cause is a diagnostic hypothesis, not proof of causation.
- Human review remains necessary before any operational action.

## License

[MIT License](LICENSE)
