# Test Results

**Audit Date:** 2026-12-29  
**Python Version:** 3.14.4 (`.\.venv\Scripts\python.exe`)

## Automated Verification Summary

| Command / Check | Result | Status |
|---|---|---|
| `.\.venv\Scripts\python.exe -m pip check` | `No broken requirements found.` | PASS |
| `.\.venv\Scripts\python.exe -m compileall -q backend frontend tests` | Exit code `0` (no syntax errors) | PASS |
| `.\.venv\Scripts\python.exe -m pytest -q` (after BUG-001 & BUG-002 fixes + regression tests) | **`88 passed, 160 warnings in 44.46s`** (0 failed, 0 skipped; warnings are benign `sklearn.utils.parallel.delayed` UserWarnings) | PASS |
| `e2e_audit.py` (all 9 simulated scenarios, 5-agent pipeline, Approval Gate, PDF & CSV exports) | **`9/9 scenarios PASSED`** (`normal` skipped incident; all 8 abnormal created incidents, `db_connection_exhaustion` produced `incident_pdf=7882B`, `approval_pdf=9429B`, `csv=902B`, `exec=NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`) | FIXED AND RETESTED |
| Static security scan (`sec_scan.py`) | 0 hits for `subprocess`/`eval`/`exec`, secrets, SQL f-strings, pickle, unsafe YAML, bare `except`, hardcoded local paths, or tracked DB/`.env` files | PASS |
| Streamlit `AppTest` sweep (prior check, same UI code) | Auth screen: `0 exceptions, 0 errors`; 18/18 authenticated pages: `0 exceptions` | PASS |
| Live visual browser check | Browser subagent unavailable (`RESOURCE_EXHAUSTED` quota limit) | NOT TESTED |
| Live GitHub Actions CI | Not queried remotely from sandbox | NOT TESTED |
| `web/` React Command Center build (prior check) | `tsc --noEmit && vite build` succeeded in 12.51s | PASS |

## 9-Scenario E2E Audit Output (Post-Fix)
| Scenario | Agents | Severity | Confidence | Duration | Root Cause Diagnosed |
|---|---|---|---|---|---|
| `normal` | 5 | NORMAL | N/A | 328.7 ms | No anomaly (expected) |
| `cpu_spike` | 5 | CRITICAL | 94 | 232.5 ms | Application CPU saturation and worker thread contention |
| `memory_increase` | 5 | CRITICAL | 96 | 190.3 ms | Sustained memory pressure / probable heap memory leak (**FIXED**) |
| `db_connection_exhaustion` | 5 | CRITICAL | 96 | 218.7 ms | Database connection pool exhaustion |
| `api_latency_increase` | 5 | CRITICAL | 94 | 233.8 ms | Downstream external dependency latency degradation (payment-gateway) (**FIXED**) |
| `http_500_spike` | 5 | CRITICAL | 94 | 270.3 ms | Application regression following recent configuration/release rollout |
| `disk_anomaly` | 5 | CRITICAL | 94 | 254.4 ms | Storage volume capacity exhaustion / unrotated WAL or log growth |
| `network_latency_increase` | 5 | CRITICAL | 96 | 270.9 ms | Network path congestion and elevated packet RTT |
| `correlated_multi_anomaly` | 5 | CRITICAL | 96 | 258.2 ms | Unthrottled traffic surge causing cascading compute and database saturation |
