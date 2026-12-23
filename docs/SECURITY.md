# Security Architecture — ROOTCAUSE AI

## 1. Read-Only Monitoring Boundary
- `ReadOnlyPrometheusClient.validate_read_only_request` permits **only `HTTP GET`** against external Prometheus endpoints.
- Any `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, or `OPTIONS` raises `ReadOnlyViolationError` before any network call.
- Zero SSH clients, shell execution, restart hooks, or automated remediation commands exist anywhere in the codebase.

## 2. Authentication & Session Management
- Password hashing uses **Argon2id** (`argon2-cffi`: `time_cost=2, memory_cost=65536, parallelism=2`).
- Password policy enforces minimum 10 chars with uppercase, lowercase, digit, and special character.
- Opaque CSPRNG access tokens (default 30 min TTL) and refresh tokens (default 7 day TTL) are stored only as SHA-256 hashes in SQLite (`sessions`).
- Refresh token rotation with **reuse detection** revokes the entire session family if a rotated token is replayed.
- Brute-force protection tracks failed attempts in `login_attempts` and locks out after 5 failures in 15 minutes (`HTTP 429`).
- Email verification and SMTP password reset are explicitly **not configured** without external mail infrastructure.

## 3. Authorization (RBAC)
Every protected FastAPI endpoint enforces backend permission checks via `require_permission(...)`:

| Permission | Admin | Engineer | Viewer |
|---|---|---|---|
| `dashboard:read` / `metrics:read` / `incidents:read` | Yes | Yes | Yes |
| `reports:export` | Yes | Yes | Yes |
| `incidents:write` / `workflows:run` | Yes | Yes | No |
| `settings:read` | Yes | Yes | No |
| `settings:write` / `integrations:manage` | Yes | No | No |
| `users:manage` / `audit:read` | Yes | No | No |

- Self-registration never grants `admin` after the initial bootstrap user (subsequent sign-ups receive `viewer`).
- Role changes and account deactivation immediately revoke active user sessions.

## 4. OWASP Controls
- **SQL Injection**: Parameterized SQLite queries exclusively.
- **XSS**: `html.escape()` on dynamic values rendered in Streamlit HTML blocks; `xml.sax.saxutils.escape` in ReportLab PDFs.
- **CSV Formula Injection**: Leading `=`, `+`, `-`, `@`, `\t`, `\r` escaped with `'`.
- **SSRF**: `validate_external_url()` rejects non-HTTP(S) schemes, embedded credentials, cloud metadata endpoints (`169.254.169.254`, `metadata.google.internal`), and link-local/multicast/reserved IPs for both Prometheus and Ollama.
- **Prompt Injection**: Untrusted telemetry/logs are delimited inside `<telemetry_data>` and sanitized via `sanitize_payload_for_llm()`.
- **HTTP Security Headers**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`, `Content-Security-Policy`, and `Strict-Transport-Security` in production.
- **Rate Limiting**: Per-IP sliding-window limits (stricter on `/api/v1/auth/*`).
- **Audit Trail**: Redacted immutable audit entries in `audit_logs`.
