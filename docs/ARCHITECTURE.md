# ROOTCAUSE AI — System Architecture

## 1. Overview

ROOTCAUSE AI is a strictly **READ-ONLY** autonomous multi-agent AIOps platform built with FastAPI, LangGraph, Scikit-learn, SQLite, and Streamlit.

```
[Simulated Telemetry / Prometheus GET API]
                  |
                  v
    (1) Monitoring Agent (Agent 1)
                  |
                  v
    (2) Anomaly Detection Agent (Agent 2)
        [Statistical Z-Score + Isolation Forest]
                  |
        +---------+---------+
        | No Anomaly        | Anomaly Detected
        v                   v
      [END]     (3) Investigation Agent (Agent 3)
                    [Logs, Metrics, Events, Dependencies]
                            |
                            v
                (4) Root Cause Diagnosis Agent (Agent 4)
                    [Causal Synthesis / Optional LLM]
                            |
                            v
                (5) Evidence & Confidence Agent (Agent 5)
                    [0-100 Heuristic Score + Epistemic Tags]
                            |
                            v
                [Level 02: Remediation, Risk (8-dim),
                 Validation & Rollback Planning Engines]
                            |
                            v
                [Approval Package Generator + PDF]
                            |
                            v
                === MANDATORY HUMAN APPROVAL GATE ===
                    (STOP — Zero Execution)
                            |
                            v
                [Local SQLite WAL Repository (Schema v4)]
                            |
                            v
            [FastAPI REST API (RBAC) + Streamlit Console + PDF/CSV]
```

## 2. Read-Only Security Boundary

- **External HTTP Enforcement**: `ReadOnlyPrometheusClient.validate_read_only_request` permits **only `HTTP GET`**. Any `POST`, `PUT`, `PATCH`, or `DELETE` raises `ReadOnlyViolationError` before any network call.
- **Zero Infrastructure Execution**: No SSH, shell execution, service restart, config edit, or remediation commands exist anywhere in the agent pipeline.
- **LLM Guardrails**: Optional LLM prompts explicitly forbid remediation commands and restrict output to analytical JSON.
- **Storage Isolation**: Local incident reports, metric snapshots, and agent run logs are stored exclusively in ROOTCAUSE AI's local SQLite file (`data/rootcause_incidents.db`), isolated from monitored databases.

## 3. Evidence & Confidence Model

Confidence scores (`0–100`) are deterministic and transparent across five weighted dimensions:

| Dimension | Max Weight | What It Measures |
|---|---|---|
| Metric Corroboration | 30 | Number and consistency of abnormal metric signals |
| Log Confirmation | 25 | Presence of WARN/ERROR/CRITICAL entries in failure window |
| Event Correlation | 20 | Temporal alignment with system/deployment events |
| Topology Alignment | 15 | Consistency with service dependency graph & health states |
| Signal Consistency | 10 | Absence of conflicting signals; discriminative negative checks |

Missing sources and conflicting signals deduct points explicitly and appear in the final report under `missing_evidence` and `conflicting_signals`.
