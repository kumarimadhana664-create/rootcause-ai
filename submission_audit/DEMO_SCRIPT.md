# 5-Minute Live Demonstration Script

> **Before starting:** Open your live app 2–3 minutes early so Streamlit Cloud is awake, sign in as Admin, and run `db_connection_exhaustion` once so charts are populated.

## Step-by-Step Demo Flow

1. **[0:00 – 0:40] Introduction & Login Page**
   - Show: Dark split-screen login page with `READ-ONLY MONITORING`, `HUMAN APPROVAL GATE`, and the Level 01 + Level 02 Evaluator Guide.
   - Say: *"ROOTCAUSE AI detects production incidents, diagnoses probable root causes using five LangGraph agents, and prepares complete approval packages — without ever modifying infrastructure automatically."*
2. **[0:40 – 1:30] Main Dashboard & Scenario Run**
   - Click: Sign in as **Admin** or **Engineer**.
   - Show: Animated Command Center hero (`READ-ONLY`, `SIMULATED DEMO DATA`, real KPI cards).
   - Click: Select **`db_connection_exhaustion`** → **Apply Scenario** → **Run 5-Agent Investigation**.
   - Expected: Incident created (`CRITICAL`), high DB connection pool usage + latency, normal CPU/memory.
3. **[1:30 – 2:15] Interactive 5-Agent Pipeline**
   - Click: Open **AI Agent Activity** (or click nodes directly on Overview).
   - Click 2–3 nodes (Monitoring, Root Cause Diagnosis, Evidence & Confidence).
   - Say: *"Each node shows real backend latency, data source, model, retry count, and findings — zero black-box guessing."*
4. **[2:15 – 3:00] Root Cause Analysis**
   - Click: **AI Root-Cause Analysis**.
   - Show: Animated radial confidence gauge, causal chain (`Anomaly -> Investigation -> Evidence -> Root Cause`), confirmed facts separated from unverified hypotheses.
5. **[3:00 – 4:10] Level 2: Remediation, Risk, Impact, Validation, Rollback & Approval Centre**
   - Briefly click **Remediation Recommendations**, **Risk Assessment** (8 dimensions), **Validation & Rollback**.
   - Land on **Approval Centre**.
   - Show: Sections A–K, explicit **Technical & Business Impact**, safety banner (`NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE`), and leave the package at **`Pending Approval`**.
6. **[4:10 – 4:40] Reports & Persistence**
   - Click: **Download Approval PDF** (and show CSV export on **Reports & Exports**).
   - Press **F5** to refresh and show data persists from SQLite.
7. **[4:40 – 5:00] RBAC & Logout**
   - Optionally sign in as **Viewer** to show restricted buttons are disabled (and backend rejects unauthorized calls with HTTP `403`).
   - Log out cleanly.

## Backup Demo Procedure (If Live Cloud Sleeps or Wi-Fi Fails)
1. Run locally:
   - Terminal 1: `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`
   - Terminal 2: `.\.venv\Scripts\python.exe -m streamlit run frontend/app.py`
2. Open `http://localhost:8501` and follow the exact steps above.
3. Keep your 2–3 minute recorded backup video ready on YouTube (Unlisted) or Google Drive.
