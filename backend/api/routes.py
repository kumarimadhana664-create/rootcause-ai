"""FastAPI API routes for ROOTCAUSE AI (Auth, RBAC, Telemetry, Workflows, Reports, Audit, Perf)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel

from backend.approval.approval_service import approval_service
from backend.config import settings_manager
from backend.database.models import check_database_ready
from backend.database.repository import repository
from backend.monitoring.prometheus_client import prometheus_client
from backend.monitoring.simulator import SCENARIO_DESCRIPTIONS, SERVICE_DEPENDENCIES, simulator
from backend.reports.report_generator import (
    generate_approval_package_pdf,
    generate_incident_pdf,
    generate_incidents_csv,
)
from backend.schemas import (
    AdminUpdateUserRequest,
    ApprovalDecisionRequest,
    ApprovalPackage,
    ChangePasswordRequest,
    DataSourceType,
    IncidentLifecycleUpdateRequest,
    IncidentReport,
    LoginRequest,
    ReadOnlyVerification,
    RefreshRequest,
    RegisterRequest,
    ScenarioType,
    SettingsUpdateRequest,
    WorkflowRunResponse,
)
from backend.security.audit import audit_logger
from backend.security.auth import (
    HASH_ALGORITHM,
    AuthenticatedUser,
    UserRole,
    auth_service,
    get_current_user,
    require_permission,
)
from backend.security.middleware import performance_monitor, validate_external_url
from backend.workflows.incident_workflow import run_incident_workflow


router = APIRouter(prefix="/api/v1", tags=["rootcause-ai"])


class ScenarioSelectRequest(BaseModel):
    scenario: ScenarioType


class WorkflowRunRequest(BaseModel):
    scenario: ScenarioType | None = None
    persist: bool = True


# ---------------------------------------------------------------------------
# Health & Readiness (public)
# ---------------------------------------------------------------------------


@router.get("/health")
def get_health() -> dict:
    cfg = settings_manager.get()
    return {
        "status": "ok",
        "app_name": cfg.app_name,
        "version": "2.0.0",
        "environment": cfg.environment,
        "monitoring_mode": cfg.monitoring_mode,
        "demo_mode": cfg.demo_mode,
        "read_only": ReadOnlyVerification().model_dump(),
    }


@router.get("/ready")
def get_readiness() -> Response:
    cfg = settings_manager.get()
    db_ok, db_msg = check_database_ready(cfg.database_path)
    payload = {
        "ready": db_ok,
        "database": {"ok": db_ok, "message": db_msg},
        "read_only_enforced": cfg.read_only_mode,
    }
    import json

    return Response(
        content=json.dumps(payload),
        media_type="application/json",
        status_code=200 if db_ok else 503,
    )


# ---------------------------------------------------------------------------
# Authentication & Session Management
# ---------------------------------------------------------------------------


@router.get("/auth/status")
def get_auth_status() -> dict:
    cfg = settings_manager.get()
    return {
        "has_users": auth_service.count_users(cfg.database_path) > 0,
        "allow_public_registration": cfg.allow_public_registration,
        "hash_algorithm": HASH_ALGORITHM,
        "access_ttl_minutes": cfg.session_access_ttl_minutes,
        "refresh_ttl_days": cfg.session_refresh_ttl_days,
        "email_verification_configured": False,
        "password_reset_email_configured": False,
        "note": "First registered user receives Admin role. Email verification & SMTP password reset require external mail infrastructure.",
    }


@router.post("/auth/register", status_code=201)
def register(body: RegisterRequest, request: Request) -> dict:
    ip = request.client.host if request.client else ""
    try:
        user = auth_service.register_user(
            email=body.email,
            password=body.password,
            full_name=body.full_name,
            ip_address=ip,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"user": user.public_dict(), "message": "Account created successfully."}


def _set_auth_cookies(response: Response, cfg, tokens: dict) -> str:
    import secrets

    secure_flag = cfg.cookie_secure or cfg.environment.lower() == "production"
    csrf_token = secrets.token_urlsafe(24)
    response.set_cookie(
        key="rc_access_token",
        value=tokens["access_token"],
        httponly=True,
        secure=secure_flag,
        samesite="lax",
        max_age=tokens["expires_in"],
    )
    response.set_cookie(
        key="rc_csrf_token",
        value=csrf_token,
        httponly=False,
        secure=secure_flag,
        samesite="lax",
        max_age=tokens["expires_in"],
    )
    return csrf_token


@router.post("/auth/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict:
    cfg = settings_manager.get()
    ip = request.client.host if request.client else ""
    ua = request.headers.get("User-Agent", "")
    user, tokens = auth_service.authenticate(
        email=body.email,
        password=body.password,
        ip_address=ip,
        user_agent=ua,
    )
    csrf_token = _set_auth_cookies(response, cfg, tokens)
    return {"user": user.public_dict(), "tokens": tokens, "csrf_token": csrf_token}


@router.post("/auth/refresh")
def refresh_session(body: RefreshRequest, request: Request, response: Response) -> dict:
    cfg = settings_manager.get()
    ip = request.client.host if request.client else ""
    ua = request.headers.get("User-Agent", "")
    user, tokens = auth_service.rotate_refresh_token(
        body.refresh_token,
        ip_address=ip,
        user_agent=ua,
    )
    csrf_token = _set_auth_cookies(response, cfg, tokens)
    return {"user": user.public_dict(), "tokens": tokens, "csrf_token": csrf_token}


@router.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    if user.session_id:
        auth_service.revoke_session(user.session_id)
    audit_logger.log(
        event_type="auth.logout",
        action="logout",
        actor_id=user.user_id,
        actor_email=user.email,
        actor_role=user.role.value,
        resource=f"session:{user.session_id or ''}",
        ip_address=request.client.host if request.client else "",
    )
    response.delete_cookie("rc_access_token")
    response.delete_cookie("rc_csrf_token")
    return {"message": "Logged out successfully."}


@router.get("/auth/me")
def get_me(user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    return user.public_dict()


@router.post("/auth/change-password")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    try:
        auth_service.change_password(
            user_id=user.user_id,
            current_password=body.current_password,
            new_password=body.new_password,
            ip_address=request.client.host if request.client else "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Password updated. All previous sessions have been revoked."}


# ---------------------------------------------------------------------------
# Overview, Live Monitoring & Scenarios (Authenticated)
# ---------------------------------------------------------------------------


@router.get("/overview")
def get_overview(
    _user: AuthenticatedUser = Depends(require_permission("dashboard:read")),
) -> dict:
    cfg = settings_manager.get()
    incidents = repository.list_incidents(limit=100)
    if cfg.monitoring_mode == "prometheus":
        history = repository.list_metric_snapshots(limit=60, data_source=DataSourceType.REAL)
        latest = history[-1] if history else None
        service_health = []
        monitored_services = [latest.service] if latest else ["prometheus-monitored"]
    else:
        history = simulator.get_history(limit=60)
        latest = history[-1] if history else simulator.tick()
        service_health = simulator.get_service_health(latest)
        monitored_services = list(SERVICE_DEPENDENCIES.keys())

    active_count = sum(1 for inc in incidents if inc.lifecycle_status != "resolved")
    resolved_count = sum(1 for inc in incidents if inc.lifecycle_status == "resolved")
    critical_count = sum(1 for inc in incidents if inc.severity.value == "CRITICAL")
    high_count = sum(1 for inc in incidents if inc.severity.value == "HIGH")
    total_anomalies = sum(len(inc.anomalies) for inc in incidents)
    packages = repository.list_approval_packages(limit=200)
    pending_approvals = sum(1 for p in packages if p.approval_status.value == "Pending Approval")
    approved_recommendations = sum(1 for p in packages if p.approval_status.value == "Approved – Not Executed")

    if critical_count > 0 and active_count > 0 or any(s.status == "critical" for s in service_health):
        overall_health = "CRITICAL"
    elif high_count > 0 and active_count > 0 or any(s.status == "degraded" for s in service_health):
        overall_health = "DEGRADED"
    else:
        overall_health = "HEALTHY"

    return {
        "overall_health": overall_health,
        "total_incidents": len(incidents),
        "active_incidents": active_count,
        "resolved_incidents": resolved_count,
        "critical_incidents": critical_count,
        "pending_approvals": pending_approvals,
        "approved_recommendations": approved_recommendations,
        "total_anomalies_detected": total_anomalies,
        "monitored_services": monitored_services,
        "service_health": [s.model_dump() for s in service_health],
        "latest_incident": incidents[0].model_dump() if incidents else None,
        "recent_incidents": [inc.model_dump() for inc in incidents[:8]],
        "latest_metrics": latest.model_dump() if latest else None,
        "metric_history": [m.model_dump() for m in history],
        "data_source": "REAL" if cfg.monitoring_mode == "prometheus" else "SIMULATED",
        "read_only": True,
    }


@router.get("/metrics/live")
def get_live_metrics(
    advance: bool = Query(default=False),
    _user: AuthenticatedUser = Depends(require_permission("metrics:read")),
) -> dict:
    cfg = settings_manager.get()
    prom_status = "disabled (SIMULATED mode)"

    if cfg.monitoring_mode == "prometheus":
        sample, prom_msg = prometheus_client.collect_metrics()
        if sample is not None:
            repository.save_metric_snapshot(sample)
            history = repository.list_metric_snapshots(limit=80, data_source=DataSourceType.REAL)
            return {
                "data_source": sample.data_source.value,
                "prometheus_status": prom_msg,
                "prometheus_reachable": True,
                "unavailable_metrics": sample.unavailable_metrics,
                "latest": sample.model_dump(),
                "history": [m.model_dump() for m in history],
                "logs": [],
                "events": [],
                "service_health": [],
            }
        prom_status = f"UNAVAILABLE — {prom_msg} (showing SIMULATED fallback explicitly labeled as SIMULATED)"

    if advance:
        latest = simulator.tick()
        repository.save_metric_snapshot(latest)
    else:
        hist = simulator.get_history(limit=1)
        latest = hist[-1] if hist else simulator.tick()

    history = simulator.get_history(limit=90)
    return {
        "data_source": latest.data_source.value,
        "prometheus_status": prom_status,
        "prometheus_reachable": False,
        "unavailable_metrics": latest.unavailable_metrics,
        "scenario": latest.scenario,
        "latest": latest.model_dump(),
        "history": [m.model_dump() for m in history],
        "logs": [l.model_dump() for l in simulator.get_logs(limit=25)],
        "events": [e.model_dump() for e in simulator.get_events(limit=20)],
        "service_health": [s.model_dump() for s in simulator.get_service_health(latest)],
    }


@router.get("/scenarios")
def list_scenarios(
    _user: AuthenticatedUser = Depends(require_permission("dashboard:read")),
) -> dict:
    return {
        "current": simulator.get_scenario().value,
        "scenarios": [
            {"id": k, "description": v} for k, v in SCENARIO_DESCRIPTIONS.items()
        ],
    }


@router.post("/simulator/scenario")
def set_simulator_scenario(
    body: ScenarioSelectRequest,
    request: Request,
    user: AuthenticatedUser = Depends(require_permission("workflows:run")),
) -> dict:
    selected = simulator.set_scenario(body.scenario)
    audit_logger.log(
        event_type="simulator.scenario",
        action="set_scenario",
        actor_id=user.user_id,
        actor_email=user.email,
        actor_role=user.role.value,
        resource=f"scenario:{selected.value}",
        ip_address=request.client.host if request.client else "",
    )
    return {
        "scenario": selected.value,
        "description": SCENARIO_DESCRIPTIONS[selected.value],
        "data_source": "SIMULATED",
    }


# ---------------------------------------------------------------------------
# Multi-Agent Workflow & Incidents
# ---------------------------------------------------------------------------


@router.post("/workflows/run", response_model=WorkflowRunResponse)
def trigger_workflow(
    request: Request,
    body: WorkflowRunRequest | None = None,
    user: AuthenticatedUser = Depends(require_permission("workflows:run")),
) -> WorkflowRunResponse:
    req = body or WorkflowRunRequest()
    scenario_val = req.scenario.value if req.scenario else None
    result = run_incident_workflow(scenario_override=scenario_val, persist=req.persist)
    audit_logger.log(
        event_type="workflow.run",
        action="execute_5_agent_pipeline",
        actor_id=user.user_id,
        actor_email=user.email,
        actor_role=user.role.value,
        resource=result.incident.incident_id if result.incident else "no_anomaly",
        ip_address=request.client.host if request.client else "",
        details={"scenario": scenario_val, "status": result.status, "duration_ms": result.workflow_duration_ms},
    )
    return result


@router.get("/incidents", response_model=list[IncidentReport])
def list_incidents(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    severity: str | None = Query(default=None),
    lifecycle_status: str | None = Query(default=None),
    data_source: str | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("incidents:read")),
) -> list[IncidentReport]:
    return repository.list_incidents(
        limit=limit,
        offset=offset,
        severity=severity,
        lifecycle_status=lifecycle_status,
        data_source=data_source,
    )


@router.get("/incidents/export.csv")
def export_incidents_csv(
    request: Request,
    user: AuthenticatedUser = Depends(require_permission("reports:export")),
) -> Response:
    incidents = repository.list_incidents(limit=500)
    csv_text = generate_incidents_csv(incidents)
    audit_logger.log(
        event_type="report.export_csv",
        action="export_incidents_csv",
        actor_id=user.user_id,
        actor_email=user.email,
        actor_role=user.role.value,
        ip_address=request.client.host if request.client else "",
        details={"row_count": len(incidents)},
    )
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="rootcause_incidents.csv"'},
    )


@router.get("/incidents/{incident_id}", response_model=IncidentReport)
def get_incident_detail(
    incident_id: str,
    _user: AuthenticatedUser = Depends(require_permission("incidents:read")),
) -> IncidentReport:
    report = repository.get_incident(incident_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")
    return report


@router.patch("/incidents/{incident_id}/lifecycle", response_model=IncidentReport)
def update_incident_lifecycle(
    incident_id: str,
    body: IncidentLifecycleUpdateRequest,
    request: Request,
    user: AuthenticatedUser = Depends(require_permission("incidents:write")),
) -> IncidentReport:
    updated = repository.update_incident_lifecycle(
        incident_id=incident_id,
        lifecycle_status=body.lifecycle_status,
        resolution_notes=body.resolution_notes,
        owner_id=user.user_id,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")
    audit_logger.log(
        event_type="incident.lifecycle_updated",
        action="update_lifecycle",
        actor_id=user.user_id,
        actor_email=user.email,
        actor_role=user.role.value,
        resource=f"incident:{incident_id}",
        ip_address=request.client.host if request.client else "",
        details={"lifecycle_status": body.lifecycle_status},
    )
    return updated


@router.get("/incidents/{incident_id}/report.pdf")
def download_incident_pdf(
    incident_id: str,
    request: Request,
    user: AuthenticatedUser = Depends(require_permission("reports:export")),
) -> Response:
    report = repository.get_incident(incident_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")
    pdf_bytes = generate_incident_pdf(report)
    audit_logger.log(
        event_type="report.export_pdf",
        action="download_incident_pdf",
        actor_id=user.user_id,
        actor_email=user.email,
        actor_role=user.role.value,
        resource=f"incident:{incident_id}",
        ip_address=request.client.host if request.client else "",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{incident_id}_diagnostic_report.pdf"'},
    )


@router.get("/agents/runs")
def get_agent_runs(
    limit: int = Query(default=50, ge=1, le=200),
    _user: AuthenticatedUser = Depends(require_permission("incidents:read")),
) -> list[dict]:
    return repository.list_agent_runs(limit=limit)


# ---------------------------------------------------------------------------
# Performance Monitoring
# ---------------------------------------------------------------------------


@router.get("/performance")
def get_performance_metrics(
    _user: AuthenticatedUser = Depends(require_permission("metrics:read")),
) -> dict:
    return performance_monitor.snapshot()


# ---------------------------------------------------------------------------
# Settings & Integrations (RBAC protected)
# ---------------------------------------------------------------------------


@router.get("/settings")
def get_settings(
    _user: AuthenticatedUser = Depends(require_permission("settings:read")),
) -> dict:
    return settings_manager.get().masked_dict()


@router.put("/settings")
def update_settings(
    body: SettingsUpdateRequest,
    request: Request,
    user: AuthenticatedUser = Depends(require_permission("settings:write")),
) -> dict:
    patch = body.model_dump(exclude_none=True)
    try:
        if "prometheus_url" in patch:
            patch["prometheus_url"] = validate_external_url(
                patch["prometheus_url"],
                label="Prometheus URL",
            )
        if "ollama_base_url" in patch:
            patch["ollama_base_url"] = validate_external_url(
                patch["ollama_base_url"],
                label="Ollama base URL",
            )
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    updated = settings_manager.update(patch)
    audit_logger.log(
        event_type="settings.updated",
        action="update_settings",
        actor_id=user.user_id,
        actor_email=user.email,
        actor_role=user.role.value,
        resource="settings",
        ip_address=request.client.host if request.client else "",
        details=patch,
    )
    return updated.masked_dict()


@router.get("/prometheus/test")
def test_prometheus_connection(
    url: str | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("integrations:manage")),
) -> dict:
    try:
        if url:
            validate_external_url(url, label="Prometheus URL")
        ok, msg = prometheus_client.check_health(base_url=url)
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "reachable": ok,
        "message": msg,
        "method_used": "GET",
        "read_only_verified": True,
    }


# ---------------------------------------------------------------------------
# Admin & Security Audit Logs (Admin only)
# ---------------------------------------------------------------------------


@router.get("/admin/users")
def admin_list_users(
    _admin: AuthenticatedUser = Depends(require_permission("users:manage")),
) -> list[dict]:
    return auth_service.list_users()


@router.put("/admin/users/{user_id}")
def admin_update_user(
    user_id: str,
    body: AdminUpdateUserRequest,
    request: Request,
    admin: AuthenticatedUser = Depends(require_permission("users:manage")),
) -> dict:
    role_enum = UserRole(body.role) if body.role is not None else None
    return auth_service.update_user_role_or_status(
        target_user_id=user_id,
        actor=admin,
        new_role=role_enum,
        is_active=body.is_active,
        ip_address=request.client.host if request.client else "",
    )


@router.get("/audit/logs")
def get_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    event_type: str | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("audit:read")),
) -> list[dict]:
    return audit_logger.list_logs(limit=limit, event_type=event_type)


# ---------------------------------------------------------------------------
# Level 02: Remediation Approval Packages & Human Approval Gate
# ---------------------------------------------------------------------------


@router.get("/approvals", response_model=list[ApprovalPackage])
def list_approval_packages(
    limit: int = Query(default=100, ge=1, le=500),
    approval_status: str | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("approvals:read")),
) -> list[ApprovalPackage]:
    return repository.list_approval_packages(limit=limit, approval_status=approval_status)


@router.get("/approvals/{incident_id}", response_model=ApprovalPackage)
def get_approval_package(
    incident_id: str,
    _user: AuthenticatedUser = Depends(require_permission("approvals:read")),
) -> ApprovalPackage:
    pkg = repository.get_approval_package(incident_id)
    if pkg is None:
        raise HTTPException(status_code=404, detail=f"Approval package for '{incident_id}' not found")
    return pkg


@router.post("/approvals/{incident_id}/generate", response_model=ApprovalPackage)
def generate_approval_package(
    incident_id: str,
    request: Request,
    user: AuthenticatedUser = Depends(require_permission("workflows:run")),
) -> ApprovalPackage:
    report = repository.get_incident(incident_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")
    return approval_service.build_package(
        report,
        persist=True,
        actor_email=user.email,
        ip_address=request.client.host if request.client else "",
    )


@router.post("/approvals/{incident_id}/decision", response_model=ApprovalPackage)
def submit_approval_decision(
    incident_id: str,
    body: ApprovalDecisionRequest,
    request: Request,
    user: AuthenticatedUser = Depends(require_permission("approvals:decide")),
) -> ApprovalPackage:
    return approval_service.record_decision(
        incident_id=incident_id,
        decision=body.decision,
        approver=user,
        comments=body.comments,
        ip_address=request.client.host if request.client else "",
    )


@router.get("/approvals/{incident_id}/package.pdf")
def download_approval_package_pdf(
    incident_id: str,
    request: Request,
    user: AuthenticatedUser = Depends(require_permission("reports:export")),
) -> Response:
    pkg = repository.get_approval_package(incident_id)
    if pkg is None:
        raise HTTPException(status_code=404, detail=f"Approval package for '{incident_id}' not found")
    pdf_bytes = generate_approval_package_pdf(pkg)
    audit_logger.log(
        event_type="approval.package_pdf_exported",
        action="download_approval_package_pdf",
        actor_id=user.user_id,
        actor_email=user.email,
        actor_role=user.role.value,
        resource=f"approval:{pkg.package_id}",
        ip_address=request.client.host if request.client else "",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{incident_id}_approval_package.pdf"'},
    )
