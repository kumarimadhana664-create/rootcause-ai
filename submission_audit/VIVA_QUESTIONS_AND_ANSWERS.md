# Viva Questions and Answers (32 Core Questions)

1. **What is the main objective of ROOTCAUSE AI?**  
   To detect infrastructure/application anomalies, diagnose probable root causes using a 5-agent LangGraph pipeline, and generate complete human-gated remediation approval packages without automatically executing production changes.
2. **What problem does it solve?**  
   During outages, engineers lose minutes correlating metrics, logs, and dependencies manually. ROOTCAUSE AI automates read-only correlation and prepares structured risk, impact, validation, and rollback plans.
3. **Why is it strictly READ-ONLY?**  
   Unchecked autonomous execution in production is dangerous. Our system stops at `Pending Approval` (`NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`) so a human engineer retains final authority.
4. **What are the five AI agents?**  
   Monitoring Agent, Anomaly Detection Agent, Investigation Agent, Root Cause Diagnosis Agent, and Evidence & Confidence Agent.
5. **Why did you use LangGraph?**  
   LangGraph lets us model the multi-agent workflow as a typed `StateGraph` with explicit conditional branching (skipping incident creation when metrics are normal), state sharing, and deterministic execution order.
6. **What happens during the `normal` scenario?**  
   Metrics are collected, no anomaly crosses threshold, and no incident or approval package is created.
7. **Explain the `db_connection_exhaustion` demo scenario.**  
   CPU and memory stay normal while database connection pool usage, DB latency, API p95 latency, and timeout logs spike. The agents separate downstream API latency (symptom) from connection pool exhaustion (root cause).
8. **Is the demo telemetry real or simulated?**  
   Built-in scenarios are explicitly labeled **`SIMULATED`**. Real infrastructure monitoring is supported via GET-only Prometheus integration (`MONITORING_MODE=prometheus`).
9. **How do you handle missing Prometheus metrics?**  
   Missing metrics stay `None` and display as `N/A`. They are never replaced with `0`, preventing false anomalies or misleading dashboards.
10. **What anomaly detection algorithms are used?**  
    Statistical **Z-score** thresholding and Scikit-learn **Isolation Forest** (multivariate anomaly detection).
11. **What is Z-score?**  
    It measures how many standard deviations a current metric is away from its historical baseline mean. Zero standard deviation is handled safely to avoid division by zero.
12. **What is Isolation Forest?**  
    An unsupervised ML algorithm that isolates outliers by randomly partitioning feature space; anomalies require fewer splits to isolate.
13. **Is Root Cause Analysis purely LLM-based?**  
    No. Deterministic evidence-based synthesis is the reliable core. Optional LLM providers (`ollama`, `openai`, `gemini`, `anthropic`) are sanitized, schema-validated, retried with exponential backoff, and fall back safely to deterministic mode.
14. **What is the confidence score (0–100)?**  
    A transparent heuristic evidence score reflecting metric corroboration, log confirmation, and missing/contradictory signals — not a calibrated statistical probability.
15. **How does the system handle contradictory evidence?**  
    It flags conflicting signals, blocks unsafe actionable recommendations, marks the package for manual investigation, and rejects approval on the backend (`HTTP 409`).
16. **What are the 8 risk dimensions in Level 2?**  
    Technical, Security, Availability, Data Integrity, Performance Impact, Downtime Possibility, Business Impact, and Dependencies & Prerequisites.
17. **Can a CRITICAL security risk be hidden by LOW scores in other dimensions?**  
    No. The deterministic risk aggregator preserves critical individual risks so they cannot be averaged away.
18. **What metric directions does the Validation Engine support?**  
    `lower_is_better`, `higher_is_better`, `target_range`, `boolean_success`, and `unknown` (never defaulting unknown metrics to `lower_is_better`).
19. **Does every recommendation get its own rollback plan?**  
    Yes. Rollback assessments are generated per recommendation and matched by `recommendation_id` in the backend and UI.
20. **Why Streamlit for the frontend?**  
    Fast Python integration with Plotly charts, interactive embedded visual widgets (`components.v1.html`), and easy deployment on Streamlit Community Cloud.
21. **Why FastAPI for the backend?**  
    High performance, automatic OpenAPI/Swagger documentation, strict Pydantic v2 validation, and clean dependency-injected RBAC middleware.
22. **Why SQLite in WAL mode?**  
    Zero-config embedded persistence for single-node evaluation/demo deployments, with Write-Ahead Logging (WAL) improving concurrent read/write safety.
23. **What is the limitation of SQLite on Streamlit Community Cloud?**  
    Streamlit Cloud uses an ephemeral filesystem, so local SQLite files reset on restart/redeploy. Multi-node production requires PostgreSQL.
24. **How are passwords stored?**  
    Using **Argon2id** (`argon2-cffi`), a modern memory-hard password hashing algorithm — never plaintext or MD5/SHA1.
25. **How is brute-force login prevented?**  
    After 5 failed attempts, the account is locked for 15 minutes (configurable via environment variables).
26. **Explain your Role-Based Access Control (RBAC).**  
    Three roles: **Admin** (full access including users & settings), **Engineer** (run workflows, manage incidents, record approval decisions), and **Viewer** (strictly read-only).
27. **Can a Viewer bypass UI restrictions?**  
    No. Permissions are enforced server-side on FastAPI endpoints (`HTTP 403`), and `frontend/api_client.py` never falls back to local execution on HTTP `401/403/404/500`.
28. **How do you prevent SSRF on Prometheus URLs?**  
    URL validation, DNS-rebinding checks, optional host allowlists, and strictly rejecting non-`GET` HTTP methods before any network call.
29. **What reports can be exported?**  
    ReportLab-generated **PDF** reports (Incident Diagnostic Report & Approval Package PDF) and RFC-4180 **CSV** incident exports.
30. **What bugs did your QA audit find and fix?**  
    Two deterministic diagnosis shadowing bugs in `root_cause_agent.py`: `memory_increase` shadowed by mild CPU shifts, and `api_latency_increase` shadowed by mild network RTT. Both were fixed and covered by regression tests.
31. **How is the project tested?**  
    Automated `pytest` suite covering unit, integration, API, RBAC, security, resilience, and Level 2 approval safety tests, plus headless Streamlit `AppTest`, `compileall`, and GitHub Actions CI.
32. **What are future enhancements?**  
    Managed PostgreSQL for durable cloud persistence, real OpenTelemetry trace ingestion, SMTP/SSO authentication, and human-approved webhook/GitOps ticket integration (still keeping execution gated).
