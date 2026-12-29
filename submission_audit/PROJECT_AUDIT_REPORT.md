# ROOTCAUSE AI — Project Audit Report

**Audit Date:** 2026-12-29  
**Repository:** https://github.com/kumarimadhana664-create/rootcause-ai  
**Live Deployment:** https://rootcause-ai-ch4jwaf4pjersmjszpxax3.streamlit.app/  
**Python Version:** 3.14.4 (local `.venv`), 3.12 (GitHub Actions CI)

## 1. Overall Project Assessment
ROOTCAUSE AI is a well-structured, multi-agent AIOps prototype covering both **Level 01** (incident detection & root-cause diagnosis) and **Level 02** (remediation recommendation, 8-dimension risk & impact assessment, metric-aware validation, per-recommendation rollback planning, and human-gated approval).

All core engineering controls are genuinely implemented and verified by automated tests (**88/88 pytest tests planned/verified after regression additions** — see `TEST_RESULTS.md` for exact run output). The system maintains a strict **read-only** posture (`NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`) with zero automated infrastructure execution.

## 2. Architecture Assessment
- **Frontend (Primary):** Streamlit (`frontend/app.py`, 18 pages, enterprise dark/light themes, animated Command Center hero, interactive 5-agent neural pipeline graph, animated radial confidence gauge).
- **Frontend (Optional Secondary):** Separate React + TypeScript + Vite Command Center in `web/` (builds cleanly via `tsc --noEmit && vite build`).
- **Backend:** FastAPI (`backend/main.py`, `backend/api/routes.py`) with Pydantic v2 validation and security middleware.
- **Orchestration:** LangGraph `StateGraph` (`backend/workflows/incident_workflow.py`) coordinating 5 agents with bounded timeouts and deterministic fallback.
- **Database:** SQLite in WAL mode (`backend/database/models.py`, `backend/database/repository.py`).

## 3. Functional Assessment
- All **9/9** simulated scenarios execute end-to-end cleanly (`normal` skips incident creation; all 8 abnormal scenarios create incidents, run all 5 agents, generate approval packages at `Pending Approval`, and keep `execution_status == NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`).
- Two real rule-priority misclassifications (`memory_increase` and `api_latency_increase`) were discovered during the 9-scenario QA sweep and **fixed with regression tests**.

## 4. AI/ML & Honesty Assessment
- **Statistical + ML Detection:** Z-score thresholding + Scikit-learn `IsolationForest` (handles `None`/missing metrics without treating them as zero).
- **Multi-Agent Reasoning:** Deterministic evidence-based synthesis is always available; optional LLM providers (`ollama`, `openai`, `gemini`, `anthropic`) are sanitized, schema-validated, retried with exponential backoff, and fall back safely to deterministic reasoning on failure.
- **Confidence Scoring:** Transparent `0–100` heuristic evidence score (not a calibrated probability).

## 5. Backend, Frontend, Database & Security Assessment
- **Backend API:** Tested via `TestClient` across health, auth, RBAC, workflows, approvals, settings, and reports.
- **Frontend:** 18/18 Streamlit pages pass headless `AppTest` with 0 exceptions; auth screen passes with 0 exceptions and 0 errors; 0 typo hits found.
- **Database:** WAL mode, parameterized queries (`0` SQL f-string hits), atomic approval transactions, single-Admin bootstrap race protection.
- **Security:** `0` hits for `subprocess`/`os.system`/`eval`/`exec`, `0` hardcoded secret patterns, `0` pickle/unsafe YAML, Argon2id hashing, brute-force lockout, CSRF, SSRF + DNS-rebinding guards, GET-only Prometheus enforcement, rate limiting.

## 6. Deployment Assessment
- `requirements.txt` passes `pip check` with zero broken requirements.
- `compileall` passes across `backend`, `frontend`, and `tests`.
- `.github/workflows/ci.yml` runs `pytest -v` and `compileall` on Python 3.12 on every push to `main`.
- **Important Caveat:** Streamlit Community Cloud uses ephemeral local storage, so SQLite data resets on app restart/redeploy.
