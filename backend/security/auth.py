"""Authentication (Argon2id + opaque rotated sessions) and RBAC enforcement."""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Callable

from fastapi import Depends, HTTPException, Request, status

from backend.config import settings_manager
from backend.database.models import get_connection, get_immediate_connection, init_database
from backend.security.audit import audit_logger


class UserRole(str, Enum):
    ADMIN = "admin"
    ENGINEER = "engineer"
    VIEWER = "viewer"


ROLE_PERMISSIONS: dict[UserRole, frozenset[str]] = {
    UserRole.ADMIN: frozenset(
        {
            "dashboard:read",
            "metrics:read",
            "incidents:read",
            "incidents:write",
            "workflows:run",
            "approvals:read",
            "approvals:decide",
            "reports:export",
            "settings:read",
            "settings:write",
            "users:manage",
            "audit:read",
            "integrations:manage",
        }
    ),
    UserRole.ENGINEER: frozenset(
        {
            "dashboard:read",
            "metrics:read",
            "incidents:read",
            "incidents:write",
            "workflows:run",
            "approvals:read",
            "approvals:decide",
            "reports:export",
            "settings:read",
            "audit:read",
        }
    ),
    UserRole.VIEWER: frozenset(
        {
            "dashboard:read",
            "metrics:read",
            "incidents:read",
            "approvals:read",
            "reports:export",
        }
    ),
}


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: str
    last_login_at: str | None = None
    session_id: str | None = None

    def public_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role.value,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "last_login_at": self.last_login_at,
            "permissions": sorted(ROLE_PERMISSIONS[self.role]),
        }


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _create_password_hasher():
    try:
        from argon2 import PasswordHasher, Type

        return PasswordHasher(
            time_cost=2,
            memory_cost=65536,
            parallelism=2,
            type=Type.ID,
        ), "argon2id"
    except ImportError:
        return None, "scrypt"


_ARGON_HASHER, HASH_ALGORITHM = _create_password_hasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id (or stdlib scrypt if argon2-cffi is missing)."""
    if _ARGON_HASHER is not None:
        return _ARGON_HASHER.hash(password)
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against its stored Argon2id (or scrypt) hash in constant time."""
    if not stored_hash or not password:
        return False
    if stored_hash.startswith("$argon2"):
        if _ARGON_HASHER is None:
            return False
        try:
            from argon2.exceptions import VerifyMismatchError, InvalidHashError

            return _ARGON_HASHER.verify(stored_hash, password)
        except (VerifyMismatchError, InvalidHashError, Exception):
            return False
    if stored_hash.startswith("scrypt$"):
        try:
            _, salt_hex, dk_hex = stored_hash.split("$", 2)
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(dk_hex)
            actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
            return secrets.compare_digest(actual, expected)
        except Exception:
            return False
    return False


def validate_password_strength(password: str) -> None:
    """Enforce OWASP-aligned password complexity."""
    if not password or len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(password) > 128:
        raise ValueError("Password must be at most 128 characters long.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must include at least one digit.")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("Password must include at least one special character.")


def validate_email(email: str) -> str:
    cleaned = (email or "").strip().lower()
    if not re.match(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$", cleaned):
        raise ValueError("Please provide a valid email address.")
    return cleaned


class AuthService:
    """Manages users, Argon2id credentials, brute-force lockouts, and rotated sessions."""

    @staticmethod
    def _db_path(explicit: str | None = None) -> str:
        return explicit or settings_manager.get().database_path

    def count_users(self, db_path: str | None = None) -> int:
        target = self._db_path(db_path)
        init_database(target)
        with get_connection(target) as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        return int(row["cnt"]) if row else 0

    def register_user(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        role: UserRole | None = None,
        ip_address: str = "",
        allow_admin_role: bool = False,
        bypass_public_flag: bool = False,
        db_path: str | None = None,
    ) -> AuthenticatedUser:
        clean_email = validate_email(email)
        validate_password_strength(password)
        clean_name = (full_name or "").strip()
        if len(clean_name) < 2 or len(clean_name) > 100:
            raise ValueError("Full name must be between 2 and 100 characters.")

        target = self._db_path(db_path)
        init_database(target)
        pw_hash = hash_password(password)
        now_iso = _now_utc().isoformat()
        user_id = f"usr-{uuid.uuid4().hex[:10]}"
        cfg = settings_manager.get()

        # Atomic BEGIN IMMEDIATE transaction prevents concurrent first-user Admin race
        with get_immediate_connection(target) as conn:
            row_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
            existing_count = int(row_cnt["cnt"]) if row_cnt else 0

            if existing_count > 0 and not cfg.allow_public_registration and not bypass_public_flag:
                raise PermissionError("Public registration is disabled by administrator policy.")

            if existing_count == 0:
                assigned_role = UserRole.ADMIN
            elif role is not None and allow_admin_role:
                assigned_role = role
            else:
                assigned_role = UserRole.VIEWER if role in (None, UserRole.ADMIN) else role

            existing = conn.execute("SELECT user_id FROM users WHERE email = ?", (clean_email,)).fetchone()
            if existing:
                raise ValueError("An account with this email already exists.")
            conn.execute(
                """
                INSERT INTO users (user_id, email, full_name, password_hash, role, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (user_id, clean_email, clean_name, pw_hash, assigned_role.value, now_iso),
            )

        audit_logger.log(
            event_type="auth.register",
            action="register_user",
            actor_id=user_id,
            actor_email=clean_email,
            actor_role=assigned_role.value,
            resource=f"user:{user_id}",
            ip_address=ip_address,
            details={"hash_algorithm": HASH_ALGORITHM, "first_user_bootstrap": existing_count == 0},
            db_path=target,
        )
        return AuthenticatedUser(
            user_id=user_id,
            email=clean_email,
            full_name=clean_name,
            role=assigned_role,
            is_active=True,
            created_at=now_iso,
        )

    def _is_locked_out(self, email: str, ip_address: str, target_db: str) -> tuple[bool, int]:
        cfg = settings_manager.get()
        cutoff = (_now_utc() - timedelta(minutes=cfg.login_lockout_minutes)).isoformat()
        with get_connection(target_db) as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS fails FROM login_attempts
                WHERE (email = ? OR ip_address = ?) AND success = 0 AND attempted_at >= ?
                """,
                (email, ip_address, cutoff),
            ).fetchone()
        fails = int(row["fails"]) if row else 0
        return fails >= cfg.max_failed_login_attempts, fails

    def _record_login_attempt(
        self, email: str, ip_address: str, success: bool, reason: str, target_db: str
    ) -> None:
        with get_connection(target_db) as conn:
            conn.execute(
                """
                INSERT INTO login_attempts (email, ip_address, success, reason, attempted_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (email, ip_address, 1 if success else 0, reason, _now_utc().isoformat()),
            )

    def authenticate(
        self,
        *,
        email: str,
        password: str,
        ip_address: str = "",
        user_agent: str = "",
        db_path: str | None = None,
    ) -> tuple[AuthenticatedUser, dict[str, Any]]:
        clean_email = (email or "").strip().lower()
        target = self._db_path(db_path)
        init_database(target)

        locked, fail_count = self._is_locked_out(clean_email, ip_address, target)
        if locked:
            audit_logger.log(
                event_type="auth.lockout",
                action="login_blocked",
                status="denied",
                actor_email=clean_email,
                ip_address=ip_address,
                details={"recent_failures": fail_count},
                db_path=target,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Account temporarily locked.",
                headers={"Retry-After": str(settings_manager.get().login_lockout_minutes * 60)},
            )

        with get_connection(target) as conn:
            row = conn.execute(
                """
                SELECT user_id, email, full_name, password_hash, role, is_active, created_at, last_login_at
                FROM users WHERE email = ?
                """,
                (clean_email,),
            ).fetchone()

        if not row or not verify_password(password, row["password_hash"]):
            self._record_login_attempt(clean_email, ip_address, False, "invalid_credentials", target)
            audit_logger.log(
                event_type="auth.login_failed",
                action="login",
                status="denied",
                actor_email=clean_email,
                ip_address=ip_address,
                details={"reason": "invalid_credentials"},
                db_path=target,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if not bool(row["is_active"]):
            self._record_login_attempt(clean_email, ip_address, False, "account_disabled", target)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account has been deactivated by an administrator.",
            )

        now_iso = _now_utc().isoformat()
        with get_connection(target) as conn:
            conn.execute("UPDATE users SET last_login_at = ? WHERE user_id = ?", (now_iso, row["user_id"]))
        self._record_login_attempt(clean_email, ip_address, True, "ok", target)

        user = AuthenticatedUser(
            user_id=row["user_id"],
            email=row["email"],
            full_name=row["full_name"],
            role=UserRole(row["role"]),
            is_active=True,
            created_at=row["created_at"],
            last_login_at=now_iso,
        )
        tokens = self.create_session(user, ip_address=ip_address, user_agent=user_agent, db_path=target)
        audit_logger.log(
            event_type="auth.login",
            action="login",
            actor_id=user.user_id,
            actor_email=user.email,
            actor_role=user.role.value,
            resource=f"session:{tokens['session_id']}",
            ip_address=ip_address,
            db_path=target,
        )
        return user, tokens

    def create_session(
        self,
        user: AuthenticatedUser,
        *,
        ip_address: str = "",
        user_agent: str = "",
        family_id: str | None = None,
        db_path: str | None = None,
    ) -> dict[str, Any]:
        cfg = settings_manager.get()
        target = self._db_path(db_path)
        init_database(target)
        now = _now_utc()
        access_token = secrets.token_urlsafe(32)
        refresh_token = secrets.token_urlsafe(40)
        session_id = f"ses-{uuid.uuid4().hex[:12]}"
        fam_id = family_id or f"fam-{uuid.uuid4().hex[:12]}"
        access_exp = (now + timedelta(minutes=cfg.session_access_ttl_minutes)).isoformat()
        refresh_exp = (now + timedelta(days=cfg.session_refresh_ttl_days)).isoformat()

        with get_connection(target) as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, family_id, user_id, access_token_hash, refresh_token_hash,
                    access_expires_at, refresh_expires_at, revoked, ip_address, user_agent, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    session_id,
                    fam_id,
                    user.user_id,
                    _hash_token(access_token),
                    _hash_token(refresh_token),
                    access_exp,
                    refresh_exp,
                    ip_address,
                    (user_agent or "")[:200],
                    now.isoformat(),
                ),
            )

        return {
            "session_id": session_id,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": cfg.session_access_ttl_minutes * 60,
            "access_expires_at": access_exp,
            "refresh_expires_at": refresh_exp,
        }

    def verify_access_token(self, raw_token: str, db_path: str | None = None) -> AuthenticatedUser | None:
        if not raw_token:
            return None
        target = self._db_path(db_path)
        init_database(target)
        token_hash = _hash_token(raw_token)
        now_iso = _now_utc().isoformat()

        with get_connection(target) as conn:
            row = conn.execute(
                """
                SELECT s.session_id, s.revoked, s.access_expires_at,
                       u.user_id, u.email, u.full_name, u.role, u.is_active, u.created_at, u.last_login_at
                FROM sessions s
                JOIN users u ON u.user_id = s.user_id
                WHERE s.access_token_hash = ?
                """,
                (token_hash,),
            ).fetchone()

        if not row or bool(row["revoked"]) or not bool(row["is_active"]):
            return None
        if row["access_expires_at"] < now_iso:
            return None
        return AuthenticatedUser(
            user_id=row["user_id"],
            email=row["email"],
            full_name=row["full_name"],
            role=UserRole(row["role"]),
            is_active=True,
            created_at=row["created_at"],
            last_login_at=row["last_login_at"],
            session_id=row["session_id"],
        )

    def rotate_refresh_token(
        self,
        raw_refresh_token: str,
        *,
        ip_address: str = "",
        user_agent: str = "",
        db_path: str | None = None,
    ) -> tuple[AuthenticatedUser, dict[str, Any]]:
        if not raw_refresh_token:
            raise HTTPException(status_code=401, detail="Refresh token required.")
        target = self._db_path(db_path)
        init_database(target)
        token_hash = _hash_token(raw_refresh_token)
        now_iso = _now_utc().isoformat()

        revoke_family: str | None = None
        revoke_session_id: str | None = None

        with get_connection(target) as conn:
            row = conn.execute(
                """
                SELECT s.session_id, s.family_id, s.revoked, s.refresh_expires_at,
                       u.user_id, u.email, u.full_name, u.role, u.is_active, u.created_at, u.last_login_at
                FROM sessions s
                JOIN users u ON u.user_id = s.user_id
                WHERE s.refresh_token_hash = ?
                """,
                (token_hash,),
            ).fetchone()

            if not row:
                raise HTTPException(status_code=401, detail="Invalid refresh token.")

            # Reuse detection: if a revoked refresh token is presented, revoke the entire family!
            if bool(row["revoked"]):
                conn.execute("UPDATE sessions SET revoked = 1 WHERE family_id = ?", (row["family_id"],))
                revoke_family = row["family_id"]
            elif row["refresh_expires_at"] < now_iso or not bool(row["is_active"]):
                conn.execute("UPDATE sessions SET revoked = 1 WHERE session_id = ?", (row["session_id"],))
                revoke_session_id = row["session_id"]
            else:
                conn.execute("UPDATE sessions SET revoked = 1 WHERE session_id = ?", (row["session_id"],))

        if revoke_family is not None:
            audit_logger.log(
                event_type="auth.refresh_reuse",
                action="revoke_session_family",
                status="denied",
                actor_id=row["user_id"],
                actor_email=row["email"],
                resource=f"family:{revoke_family}",
                ip_address=ip_address,
                db_path=target,
            )
            raise HTTPException(status_code=401, detail="Refresh token reused; session family revoked.")

        if revoke_session_id is not None:
            raise HTTPException(status_code=401, detail="Refresh token expired.")

        user = AuthenticatedUser(
            user_id=row["user_id"],
            email=row["email"],
            full_name=row["full_name"],
            role=UserRole(row["role"]),
            is_active=True,
            created_at=row["created_at"],
            last_login_at=row["last_login_at"],
        )
        new_tokens = self.create_session(
            user,
            ip_address=ip_address,
            user_agent=user_agent,
            family_id=row["family_id"],
            db_path=target,
        )
        return user, new_tokens

    def revoke_session(self, session_id: str, db_path: str | None = None) -> None:
        target = self._db_path(db_path)
        init_database(target)
        with get_connection(target) as conn:
            conn.execute("UPDATE sessions SET revoked = 1 WHERE session_id = ?", (session_id,))

    def change_password(
        self,
        user_id: str,
        current_password: str,
        new_password: str,
        ip_address: str = "",
        db_path: str | None = None,
    ) -> None:
        validate_password_strength(new_password)
        target = self._db_path(db_path)
        with get_connection(target) as conn:
            row = conn.execute(
                "SELECT email, password_hash, role FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if not row or not verify_password(current_password, row["password_hash"]):
                raise HTTPException(status_code=400, detail="Current password is incorrect.")
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE user_id = ?",
                (hash_password(new_password), user_id),
            )
            # Revoke all existing sessions after password change
            conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (user_id,))
        audit_logger.log(
            event_type="auth.password_change",
            action="change_password",
            actor_id=user_id,
            actor_email=row["email"],
            actor_role=row["role"],
            ip_address=ip_address,
            db_path=target,
        )

    def list_users(self, db_path: str | None = None) -> list[dict[str, Any]]:
        target = self._db_path(db_path)
        init_database(target)
        with get_connection(target) as conn:
            rows = conn.execute(
                """
                SELECT user_id, email, full_name, role, is_active, created_at, last_login_at
                FROM users ORDER BY created_at DESC
                """
            ).fetchall()
        return [
            {
                "user_id": r["user_id"],
                "email": r["email"],
                "full_name": r["full_name"],
                "role": r["role"],
                "is_active": bool(r["is_active"]),
                "created_at": r["created_at"],
                "last_login_at": r["last_login_at"],
            }
            for r in rows
        ]

    def update_user_role_or_status(
        self,
        *,
        target_user_id: str,
        actor: AuthenticatedUser,
        new_role: UserRole | None = None,
        is_active: bool | None = None,
        ip_address: str = "",
        db_path: str | None = None,
    ) -> dict[str, Any]:
        target = self._db_path(db_path)
        with get_connection(target) as conn:
            row = conn.execute(
                "SELECT user_id, email, full_name, role, is_active, created_at, last_login_at FROM users WHERE user_id = ?",
                (target_user_id,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="User not found.")
            updated_role = new_role.value if new_role is not None else row["role"]
            updated_active = int(is_active) if is_active is not None else int(row["is_active"])
            if target_user_id == actor.user_id and updated_active == 0:
                raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own account.")
            conn.execute(
                "UPDATE users SET role = ?, is_active = ? WHERE user_id = ?",
                (updated_role, updated_active, target_user_id),
            )
            if updated_active == 0 or updated_role != row["role"]:
                conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (target_user_id,))
        audit_logger.log(
            event_type="rbac.user_updated",
            action="update_user",
            actor_id=actor.user_id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            resource=f"user:{target_user_id}",
            ip_address=ip_address,
            details={"new_role": updated_role, "is_active": bool(updated_active)},
            db_path=target,
        )
        return {
            "user_id": row["user_id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": updated_role,
            "is_active": bool(updated_active),
            "created_at": row["created_at"],
            "last_login_at": row["last_login_at"],
        }


auth_service = AuthService()


def _extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get("rc_access_token")
    return cookie_token.strip() if cookie_token else None


def get_current_user(request: Request) -> AuthenticatedUser:
    """FastAPI dependency requiring a valid authenticated session."""
    token = _extract_bearer_token(request)
    user = auth_service.verify_access_token(token or "")
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_permission(permission: str) -> Callable[..., AuthenticatedUser]:
    """FastAPI dependency verifying backend RBAC permission on every protected route."""

    def _checker(
        request: Request,
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        if permission not in ROLE_PERMISSIONS[user.role]:
            audit_logger.log(
                event_type="rbac.denied",
                action="permission_check",
                status="denied",
                actor_id=user.user_id,
                actor_email=user.email,
                actor_role=user.role.value,
                resource=request.url.path,
                ip_address=request.client.host if request.client else "",
                details={"required_permission": permission},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: '{permission}' requires a higher role.",
            )
        return user

    return _checker
