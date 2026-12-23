# Deployment, Operations & Recovery — ROOTCAUSE AI

## 1. Local Development Run (Windows / PowerShell)

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment (optional)
Copy-Item .env.example .env

# 3. Terminal 1 — Start FastAPI backend
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 4. Terminal 2 — Start Streamlit frontend
python -m streamlit run frontend/app.py
```

Open `http://localhost:8501`. On first run, register the first account — it receives the **Admin** role.

## 2. Docker Deployment

```bash
cp .env.example .env
# Edit .env and set ENVIRONMENT=production, COOKIE_SECURE=true behind HTTPS reverse proxy
docker compose up --build -d
```

- Health probe: `GET http://localhost:8000/api/v1/health`
- Readiness probe (checks SQLite): `GET http://localhost:8000/api/v1/ready`

## 3. Production HTTPS
Terminate TLS at a reverse proxy (Caddy, Nginx, or Traefik) forwarding to `backend:8000` and `frontend:8501`. Set:
- `ENVIRONMENT=production` (enables HSTS and disables `/docs` & `/redoc`)
- `COOKIE_SECURE=true`
- `CORS_ORIGINS=["https://your-domain.example"]`

## 4. Database Backup & Recovery
SQLite runs in WAL mode (`PRAGMA journal_mode=WAL`). Take consistent hot backups with Python's SQLite backup API:

```bash
python -c "import sqlite3; src=sqlite3.connect('data/rootcause_incidents.db'); dst=sqlite3.connect('backup_rootcause.db'); src.backup(dst); dst.close(); src.close()"
```

To restore, stop the backend container/process, replace `data/rootcause_incidents.db`, remove stale `-wal`/`-shm` files if present, and restart.

## 5. Rollback Procedure
1. Revert to the previous tagged container image or git commit.
2. Restore the pre-deploy SQLite backup if a schema change occurred.
3. Verify `/api/v1/ready` returns `200 OK`.
