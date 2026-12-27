"""Pydantic schemas for ROOTCAUSE AI telemetry, anomalies, agents, auth, and incident reports."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class Severity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class DataSourceType(str, Enum):
    SIMULATED = "SIMULATED"
    REAL = "REAL"


class ScenarioType(str, Enum):
    NORMAL = "normal"
    CPU_SPIKE = "cpu_spike"
    MEMORY_INCREASE = "memory_increase"
    DB_CONNECTION_EXHAUSTION = "db_connection_exhaustion"
    API_LATENCY_INCREASE = "api_latency_increase"
    HTTP_500_SPIKE = "http_500_spike"
    DISK_ANOMALY = "disk_anomaly"
    NETWORK_LATENCY_INCREASE = "network_latency_increase"
    CORRELATED_MULTI_ANOMALY = "correlated_multi_anomaly"


class MetricSample(BaseModel):
    timestamp: str = Field(default_factory=utc_now_iso)
    service: str = "checkout-api"
    data_source: DataSourceType = DataSourceType.SIMULATED
    scenario: str = "normal"
    cpu_usage: float | None = None
    memory_usage: float | None = None
    disk_usage: float | None = None
    network_traffic_mbps: float | None = None
    network_latency_ms: float | None = None
    api_response_time_ms: float | None = None
    http_error_rate_pct: float | None = None
    db_latency_ms: float | None = None
    db_connection_usage_pct: float | None = None
    db_active_connections: int | None = None
    db_max_connections: int | None = None
    unavailable_metrics: list[str] = Field(default_factory=list)


class LogEntry(BaseModel):
    timestamp: str
    service: str
    level: Literal["INFO", "WARN", "ERROR", "CRITICAL"]
    message: str
    data_source: DataSourceType = DataSourceType.SIMULATED
    metadata: dict[str, Any] = Field(default_factory=dict)


class SystemEvent(BaseModel):
    timestamp: str
    service: str
    event_type: str
    description: str
    data_source: DataSourceType = DataSourceType.SIMULATED
    metadata: dict[str, Any] = Field(default_factory=dict)


class ServiceHealth(BaseModel):
    service: str
    status: Literal["healthy", "degraded", "critical", "unknown"]
    dependencies: list[str] = Field(default_factory=list)
    data_source: DataSourceType = DataSourceType.SIMULATED
    details: str = ""


class MonitoringSnapshot(BaseModel):
    snapshot_id: str
    timestamp: str = Field(default_factory=utc_now_iso)
    data_source: DataSourceType = DataSourceType.SIMULATED
    scenario: str = "normal"
    metrics: MetricSample
    history: list[MetricSample] = Field(default_factory=list)
    behavior_changes: list[str] = Field(default_factory=list)
    monitoring_events: list[SystemEvent] = Field(default_factory=list)
    prometheus_status: str = "disabled"


class AnomalyRecord(BaseModel):
    metric_name: str
    observed_value: float
    expected_baseline: float
    unit: str = ""
    deviation_score: float = 0.0
    isolation_score: float = 0.0
    detection_method: str = "statistical+isolation_forest"
    detection_timestamp: str = Field(default_factory=utc_now_iso)
    severity: Severity = Severity.MEDIUM
    explanation: str


class TimelineEntry(BaseModel):
    timestamp: str
    source: str
    event: str
    severity: str = "INFO"
    data_source: DataSourceType = DataSourceType.SIMULATED


class EvidenceItem(BaseModel):
    source_type: Literal["metric", "log", "event", "dependency", "health"]
    summary: str
    details: str
    timestamp: str
    data_source: DataSourceType = DataSourceType.SIMULATED
    corroborates: bool = True


class InvestigationFindings(BaseModel):
    incident_id: str
    investigation_timestamp: str = Field(default_factory=utc_now_iso)
    data_source: DataSourceType = DataSourceType.SIMULATED
    related_logs: list[LogEntry] = Field(default_factory=list)
    related_metrics: dict[str, Any] = Field(default_factory=dict)
    correlated_events: list[SystemEvent] = Field(default_factory=list)
    service_health: list[ServiceHealth] = Field(default_factory=list)
    deployment_history: list[SystemEvent] = Field(default_factory=list)
    dependency_chain: list[str] = Field(default_factory=list)
    timeline: list[TimelineEntry] = Field(default_factory=list)
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    unavailable_sources: list[str] = Field(default_factory=list)
    summary: str = ""


class RootCauseDiagnosis(BaseModel):
    affected_service: str
    affected_component: str
    probable_root_cause: str
    symptom_vs_cause: str
    detailed_explanation: str
    causal_chain: list[str] = Field(default_factory=list)
    alternative_possible_causes: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    reasoning_mode: Literal["deterministic", "llm_assisted"] = "deterministic"
    llm_provider_used: str = "deterministic"


class LLMDiagnosisOutput(BaseModel):
    """Strict schema for validating untrusted LLM JSON responses."""

    probable_root_cause: str = Field(min_length=5, max_length=400)
    affected_component: str = Field(default="", max_length=160)
    symptom_vs_cause: str = Field(default="", max_length=1000)
    detailed_explanation: str = Field(default="", max_length=2500)
    alternative_possible_causes: list[str] = Field(default_factory=list, max_length=6)
    recommendations: list[str] = Field(default_factory=list, max_length=6)


class ConfidenceAssessment(BaseModel):
    confidence_score: int = Field(ge=0, le=100)
    confidence_label: Literal["LOW", "MODERATE", "HIGH"]
    confidence_explanation: str
    score_breakdown: dict[str, int] = Field(default_factory=dict)
    supporting_evidence: list[str] = Field(default_factory=list)
    conflicting_signals: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    confirmed_observations: list[str] = Field(default_factory=list)
    probable_explanations: list[str] = Field(default_factory=list)
    unverified_hypotheses: list[str] = Field(default_factory=list)
    # Structured evidence audit fields (distinguishes REAL / SIMULATED / FALLBACK)
    evidence_collected: list[str] = Field(default_factory=list)
    evidence_evaluated: list[str] = Field(default_factory=list)
    failed_evidence_sources: list[str] = Field(default_factory=list)
    fallback_reason: str | None = None
    data_source: str = "SIMULATED"


class AgentExecutionRecord(BaseModel):
    agent_name: str
    current_task: str
    execution_status: Literal["completed", "skipped", "failed", "timed_out"]
    findings: str
    execution_timestamp: str = Field(default_factory=utc_now_iso)
    duration_ms: float = 0.0
    retry_count: int = 0
    model_name: str | None = None
    failure_reason: str | None = None
    data_source: str | None = None
    output: dict[str, Any] = Field(default_factory=dict)


class ReadOnlyVerification(BaseModel):
    read_only_enforced: bool = True
    external_http_methods_allowed: list[str] = Field(default_factory=lambda: ["GET"])
    write_operations_attempted: int = 0
    remediation_commands_executed: int = 0
    verification_status: str = "VERIFIED READ-ONLY: External GET-only queries; zero mutations executed."


class IncidentReport(BaseModel):
    incident_id: str
    incident_timestamp: str
    severity: Severity
    affected_service: str
    affected_component: str
    data_source: DataSourceType
    scenario: str = "normal"
    lifecycle_status: Literal["active", "investigating", "resolved"] = "active"
    owner_id: str | None = None
    resolved_at: str | None = None
    resolution_notes: str = ""
    investigation_status: Literal["completed", "partial", "failed"] = "completed"
    diagnosis_status: Literal["diagnosed", "inconclusive"] = "diagnosed"
    reasoning_mode: Literal["deterministic", "llm_assisted"] = "deterministic"
    llm_provider_used: str = "deterministic"
    workflow_duration_ms: float = 0.0
    detected_abnormal_signal: str
    observed_metric: str
    expected_baseline: str
    anomalies: list[AnomalyRecord] = Field(default_factory=list)
    investigation_summary: str
    probable_root_cause: str
    detailed_explanation: str
    recommendations: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    correlated_events: list[str] = Field(default_factory=list)
    alternative_possible_causes: list[str] = Field(default_factory=list)
    confidence_score: int = Field(ge=0, le=100)
    confidence_explanation: str
    missing_evidence: list[str] = Field(default_factory=list)
    conflicting_signals: list[str] = Field(default_factory=list)
    confirmed_observations: list[str] = Field(default_factory=list)
    probable_explanations: list[str] = Field(default_factory=list)
    unverified_hypotheses: list[str] = Field(default_factory=list)
    timeline: list[TimelineEntry] = Field(default_factory=list)
    related_logs: list[LogEntry] = Field(default_factory=list)
    agent_executions: list[AgentExecutionRecord] = Field(default_factory=list)
    read_only_verification_status: str = (
        "VERIFIED READ-ONLY: External GET-only queries; zero infrastructure mutations."
    )


class WorkflowRunResponse(BaseModel):
    status: Literal["no_anomaly", "incident_created", "error"]
    snapshot: MonitoringSnapshot | None = None
    anomalies: list[AnomalyRecord] = Field(default_factory=list)
    incident: IncidentReport | None = None
    approval_package: ApprovalPackage | None = None
    agent_executions: list[AgentExecutionRecord] = Field(default_factory=list)
    workflow_duration_ms: float = 0.0
    message: str = ""


class SettingsUpdateRequest(BaseModel):
    environment: str | None = Field(default=None, min_length=1, max_length=60)
    monitoring_mode: Literal["simulated", "prometheus"] | None = None
    monitoring_interval_seconds: int | None = Field(default=None, ge=1, le=300)
    prometheus_url: str | None = None
    prometheus_timeout_seconds: float | None = Field(default=None, ge=0.5, le=30.0)
    anomaly_sensitivity: Literal["low", "medium", "high"] | None = None
    service_slos: dict[str, float] | None = None
    target_ranges: dict[str, tuple[float, float]] | None = None
    llm_provider: Literal["deterministic", "ollama", "openai", "gemini", "anthropic"] | None = None
    llm_model: str | None = Field(default=None, max_length=120)
    llm_api_key: str | None = None
    ollama_base_url: str | None = None
    ui_theme: Literal["light", "dark"] | None = None


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=100)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=300)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class AdminUpdateUserRequest(BaseModel):
    role: Literal["admin", "engineer", "viewer"] | None = None
    is_active: bool | None = None


class IncidentLifecycleUpdateRequest(BaseModel):
    lifecycle_status: Literal["active", "investigating", "resolved"]
    resolution_notes: str = Field(default="", max_length=1000)


# ---------------------------------------------------------------------------
# Level 02 Schemas: Remediation, Risk, Validation, Rollback & Approval Gate
# ---------------------------------------------------------------------------


class ApprovalStatus(str, Enum):
    PENDING_APPROVAL = "Pending Approval"
    APPROVED_NOT_EXECUTED = "Approved – Not Executed"
    REJECTED = "Rejected"
    CHANGES_REQUESTED = "Changes Requested"


class RemediationRecommendation(BaseModel):
    recommendation_id: str
    version: int = 1
    priority: Literal["P0", "P1", "P2"] = "P1"
    title: str
    problem_addressed: str
    proposed_action: str
    technical_explanation: str
    why_appropriate: str = ""
    expected_outcome: str
    required_resources: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    potential_side_effects: list[str] = Field(default_factory=list)
    business_impact: str
    operational_impact: str
    preconditions: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    supporting_evidence_refs: list[str] = Field(default_factory=list)
    verified_facts: list[str] = Field(default_factory=list)
    ai_hypotheses: list[str] = Field(default_factory=list)
    requires_manual_investigation: bool = False
    approval_blocked: bool = False
    blocked_reason: str = ""
    confidence_score: int = Field(default=0, ge=0, le=100)
    reasoning_mode: Literal["deterministic", "llm_assisted"] = "deterministic"
    llm_provider_used: str = "deterministic"


class RiskDimension(BaseModel):
    category: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    reasoning: str


class RecommendationRiskAssessment(BaseModel):
    recommendation_id: str
    recommendation_title: str
    overall_risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    overall_risk_score: float = Field(default=0.0, ge=0.0, le=100.0)
    aggregation_formula: str = ""
    uncertain: bool = False
    uncertainty_reason: str = ""
    blast_radius: str = ""
    mitigation_suggestions: list[str] = Field(default_factory=list)
    technical_risks: RiskDimension
    security_risks: RiskDimension
    availability_risks: RiskDimension
    data_integrity_risks: RiskDimension
    performance_impact: RiskDimension
    downtime_possibility: RiskDimension
    business_impact: RiskDimension
    dependencies_and_prerequisites: RiskDimension


class RiskAssessment(BaseModel):
    overall_risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    overall_risk_score: float = Field(default=0.0, ge=0.0, le=100.0)
    aggregation_formula: str = ""
    uncertain: bool = False
    uncertainty_reason: str = ""
    blast_radius: str = ""
    mitigation_suggestions: list[str] = Field(default_factory=list)
    technical_risks: RiskDimension
    security_risks: RiskDimension
    availability_risks: RiskDimension
    data_integrity_risks: RiskDimension
    performance_impact: RiskDimension
    downtime_possibility: RiskDimension
    business_impact: RiskDimension
    dependencies_and_prerequisites: RiskDimension
    per_recommendation_risks: list[RecommendationRiskAssessment] = Field(default_factory=list)


class ValidationPlan(BaseModel):
    pre_remediation_baseline: dict[str, Any] = Field(default_factory=dict)
    expected_measurements: dict[str, Any] = Field(default_factory=dict)
    expected_results: list[str] = Field(default_factory=list)
    validation_steps: list[str] = Field(default_factory=list)
    metrics_to_monitor: list[str] = Field(default_factory=list)
    success_criteria: list[str] = Field(default_factory=list)
    failure_criteria: list[str] = Field(default_factory=list)
    threshold_sources: list[dict[str, str]] = Field(default_factory=list)
    has_estimated_thresholds: bool = False
    post_remediation_verification: list[str] = Field(default_factory=list)
    observation_period: str = "15–30 minutes post-change continuous observation"


class RollbackPlan(BaseModel):
    recommendation_id: str = ""
    rollback_applicable: bool = True
    rollback_type: str = "configuration_change"
    applicability_reason: str = ""
    trigger_conditions: list[str] = Field(default_factory=list)
    artifact_to_restore: str = "Verify active release/config SHA before applying change"
    rollback_steps: list[str] = Field(default_factory=list)
    recovery_prerequisites: list[str] = Field(default_factory=list)
    backup_requirements: list[str] = Field(default_factory=list)
    responsible_role: str = "On-Call SRE & Service Owner"
    expected_recovery_time: str = "5–15 minutes (estimate)"
    rollback_validation: list[str] = Field(default_factory=list)
    rollback_risks: list[str] = Field(default_factory=list)
    manual_recovery_requirements: list[str] = Field(default_factory=list)
    guarantee_disclaimer: str = (
        "Rollback is NOT guaranteed; state changes, in-flight transactions, or external dependencies "
        "may require manual verification during recovery."
    )


class ApprovalDecisionRecord(BaseModel):
    decision_id: str
    recommendation_version: int
    previous_status: ApprovalStatus
    new_status: ApprovalStatus
    approver_id: str
    approver_name: str
    approver_role: str
    comments: str = ""
    timestamp: str = Field(default_factory=utc_now_iso)
    execution_blocked_notice: str = "NO_EXECUTION: Approval records decision only; zero changes applied."


class ApprovalPackage(BaseModel):
    package_id: str
    incident_id: str
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    data_source: DataSourceType = DataSourceType.SIMULATED
    incident_summary: str
    detection_info: dict[str, Any] = Field(default_factory=dict)
    affected_services: list[str] = Field(default_factory=list)
    root_cause_diagnosis: str
    supporting_evidence: list[str] = Field(default_factory=list)
    confidence_score: int = Field(ge=0, le=100)
    confidence_explanation: str
    recommendations: list[RemediationRecommendation] = Field(default_factory=list)
    risk_assessment: RiskAssessment
    business_impact_summary: str
    technical_impact_summary: str
    validation_plan: ValidationPlan
    rollback_plan: RollbackPlan
    per_recommendation_rollbacks: list[RollbackPlan] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    approval_status: ApprovalStatus = ApprovalStatus.PENDING_APPROVAL
    approval_blocked: bool = False
    approval_block_reason: str = ""
    recommendation_version: int = 1
    decision_history: list[ApprovalDecisionRecord] = Field(default_factory=list)
    audit_trail_summary: str = ""
    execution_status: Literal["NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"] = (
        "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"
    )
    human_approval_banner: str = "HUMAN APPROVAL REQUIRED – NO CHANGES HAVE BEEN APPLIED."


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["Approved – Not Executed", "Rejected", "Changes Requested"]
    comments: str = Field(default="", max_length=1500)

