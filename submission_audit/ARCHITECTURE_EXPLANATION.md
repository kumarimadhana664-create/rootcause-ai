# Architecture Explanation (Student-Friendly)

ROOTCAUSE AI is a **read-only multi-agent AIOps platform**. It watches system metrics (CPU, memory, disk, network, API latency, error rate, and database connection pool usage), finds abnormal behavior, investigates like a senior SRE, explains the probable root cause, and prepares a safe human-approval plan **without ever making automatic changes to production**.

## High-Level System Architecture

```mermaid
flowchart LR
    U[User / Judge] --> ST[Streamlit Frontend<br/>frontend/app.py]
    U -. Optional .-> RW[React Command Center<br/>web/]
    ST --> AC[API Client + RBAC Guard<br/>frontend/api_client.py]
    RW --> API[FastAPI Backend<br/>backend/api/routes.py]
    AC --> API
    API --> SEC[Security Middleware<br/>Argon2id + RBAC + CSRF + Rate Limit]
    API --> WF[LangGraph 5-Agent Workflow<br/>backend/workflows/incident_workflow.py]
    WF --> SIM[Telemetry Simulator<br/>SIMULATED]
    WF --> PROM[Prometheus Client<br/>REAL, GET-only]
    WF --> L2[Level 2 Engines<br/>Recommendation / Risk / Validation / Rollback]
    L2 --> GATE[Human Approval Gate<br/>Stops at Pending Approval]
    WF --> DB[(SQLite WAL DB)]
    GATE --> DB
    DB --> RPT[ReportLab PDF & CSV Exporter]
```

## Five-Agent LangGraph Pipeline

1. **Monitoring Agent (`monitoring_agent.py`)** — Collects current metrics and historical baseline (`SIMULATED` or GET-only `REAL` Prometheus). Missing metrics remain `None`, never `0`.
2. **Anomaly Detection Agent (`anomaly_agent.py` + `anomaly_detector.py`)** — Uses statistical **Z-score** and ML **Isolation Forest** to detect unusual signals across metrics.
3. **Investigation Agent (`investigation_agent.py`)** — Gathers correlated logs, system/deployment events, service health, and dependency topology.
4. **Root Cause Diagnosis Agent (`root_cause_agent.py`)** — Separates downstream symptoms from root causes using evidence-based deterministic reasoning (plus optional sanitized LLM synthesis with timeout/retry/fallback).
5. **Evidence & Confidence Agent (`evidence_agent.py` + `confidence_engine.py`)** — Distinguishes confirmed facts from hypotheses, flags missing or contradictory evidence, and computes a transparent `0–100` heuristic confidence score.

## Level 2 Human-Gated Remediation
- **Recommendation Engine:** Evidence-backed remediation options linked by ID.
- **Risk Engine (8 Dimensions):** Technical, Security, Availability, Data Integrity, Performance, Downtime, Business Impact, and Dependencies & Prerequisites.
- **Validation Engine:** Metric-aware directions (`lower_is_better`, `higher_is_better`, `target_range`, `boolean_success`, `unknown`).
- **Rollback Engine:** Individual rollback plan per recommendation.
- **Approval Gate:** Stops at `Pending Approval` with `EXECUTION STATUS: NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`.
