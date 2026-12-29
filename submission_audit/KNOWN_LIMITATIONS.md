# Known Limitations

1. **Streamlit Community Cloud Ephemeral Storage:** Local SQLite files (`data/*.db`) reset whenever Streamlit Community Cloud restarts or redeploys the app. Persistent cloud storage requires migrating to a managed database (e.g., PostgreSQL/Supabase).
2. **Email / SMTP Not Configured:** Email verification and self-service password reset flows are not enabled in local/demo mode.
3. **Simulated Default Telemetry:** Built-in scenarios (including `db_connection_exhaustion`) emit explicitly labeled `SIMULATED` data. Real metrics require connecting a reachable GET-only Prometheus server.
4. **Heuristic Confidence Score:** The `0–100` confidence score is a transparent, deterministic evidence-weighted heuristic, not a calibrated ML probability.
5. **Default Timeout Budget Warning:** Default `agent_timeout_seconds=90.0` emits a benign startup log warning against worst-case retry sum `91.5s` (retries are safely capped at `81.0s`).
6. **Read-Only Scope (Intentional):** Zero automated remediation is executed; every workflow intentionally stops at `Pending Approval`.
7. **Live Visual Browser Verification:** Not performed in this automated session due to browser subagent quota exhaustion (`RESOURCE_EXHAUSTED`). Perform a quick manual click-through on the live URL before presenting.
8. **Optional React Command Center (`web/`):** Built separately and verified with `tsc --noEmit && vite build`, but Streamlit Community Cloud serves `frontend/app.py` only.
