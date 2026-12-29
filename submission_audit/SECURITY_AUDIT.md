# Security Audit

**Audit Date:** 2026-12-29  
**Scope:** Static pattern scan, auth/RBAC code review, secret tracking check, and automated security regression tests.

## Static Security Scan Results
| Check | Pattern / Scope | Hits | Status |
|---|---|---|---|
| Subprocess / shell / dynamic code execution | `subprocess.`, `os.system`, `os.popen`, `eval(`, `exec(` across `backend/`, `frontend/` | 0 | PASS |
| Hardcoded API keys / cloud tokens | OpenAI/Google/GitHub/AWS regex patterns | 0 | PASS |
| SQL f-string injection risk | `execute(f"...")` across `backend/`, `frontend/` | 0 | PASS |
| Unsafe deserialization | `pickle.load`/`loads`, `yaml.load` | 0 | PASS |
| Bare `except:` clauses | `except:` | 0 | PASS |
| Hardcoded local absolute paths | `C:\Users\`, `/Users/`, `/home/` | 0 | PASS |
| Tracked secrets / DB files in Git | `git ls-files "*.db*" ".env" "*.pem" "*.key"` | 0 | PASS |

## Security Findings & Controls Table
| Vulnerability / Area | Severity | Affected File(s) | Control / Fix | Verification Status |
|---|---|---|---|---|
| Password storage | High | `backend/security/auth.py` | Argon2id hashing (`time_cost=2, memory_cost=65536, parallelism=2`) with complexity enforcement | PASS (pytest) |
| Brute-force login attacks | High | `backend/security/auth.py` | Configurable lockout (`max_failed_login_attempts=5`, `login_lockout_minutes=15`) | PASS (pytest) |
| Privilege escalation / RBAC bypass | Critical | `backend/security/auth.py`, `backend/api/routes.py`, `frontend/api_client.py` | Server-side `ROLE_PERMISSIONS`; HTTP `401/403/404/500` never trigger local fallback | PASS (pytest) |
| SSRF / DNS rebinding | High | `backend/monitoring/prometheus_client.py`, `backend/config.py` | URL validation + DNS-rebinding check + strictly GET-only HTTP client | PASS (pytest) |
| CSRF on cookie-auth requests | High | `backend/security/middleware.py` | Double-submit CSRF protection | PASS (pytest) |
| Refresh token theft / replay | High | `backend/security/auth.py` | SHA-256 hashed opaque tokens, rotation + reuse detection | PASS (pytest) |
| Rate limiting / DoS | Medium | `backend/security/middleware.py` | Sliding-window rate limiter returning HTTP `429` + `Retry-After` | PASS (pytest) |
| XSS via `unsafe_allow_html=True` | Low–Medium | `frontend/` (122 occurrences) | Dynamic strings escaped with `html.escape()` in rendered panels; static markup only | PASS (manual spot check) |
| Automated remediation execution | Critical | `backend/approval/approval_service.py` | Permanent `NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE` — zero execution code paths | PASS (pytest) |
