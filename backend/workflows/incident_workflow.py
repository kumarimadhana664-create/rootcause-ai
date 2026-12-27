"""LangGraph multi-agent orchestration for ROOTCAUSE AI.

Coordinates the five specialized agents with typed shared state, conditional routing,
per-agent timeouts, error recovery, and local SQLite persistence.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Any, Callable, TypedDict

from langgraph.graph import END, StateGraph

from backend.agents.anomaly_agent import anomaly_agent
from backend.agents.evidence_agent import evidence_agent
from backend.agents.investigation_agent import investigation_agent
from backend.agents.monitoring_agent import monitoring_agent
from backend.agents.root_cause_agent import root_cause_agent
from backend.approval.approval_service import approval_service
from backend.config import settings_manager
from backend.database.repository import repository
from backend.schemas import (
    AgentExecutionRecord,
    AnomalyRecord,
    ApprovalPackage,
    ConfidenceAssessment,
    IncidentReport,
    InvestigationFindings,
    LogEntry,
    MetricSample,
    MonitoringSnapshot,
    RootCauseDiagnosis,
    SystemEvent,
    WorkflowRunResponse,
    utc_now_iso,
)


class IncidentGraphState(TypedDict, total=False):
    run_id: str
    scenario_override: str | None
    sample_override: MetricSample | None
    history_override: list[MetricSample] | None
    logs_override: list[LogEntry] | None
    events_override: list[SystemEvent] | None
    persist: bool
    service_slos: dict[str, float] | None
    target_ranges: dict[str, tuple[float, float]] | None
    snapshot: MonitoringSnapshot
    anomalies: list[AnomalyRecord]
    incident_id: str | None
    findings: InvestigationFindings
    diagnosis: RootCauseDiagnosis
    assessment: ConfidenceAssessment
    report: IncidentReport | None
    approval_package: ApprovalPackage | None
    agent_executions: list[AgentExecutionRecord]
    status: str
    message: str


_SHARED_AGENT_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="rc-agent")


def _execute_with_timeout(fn: Callable[..., Any], timeout_s: float, *args: Any, **kwargs: Any) -> Any:
    """Execute an agent step with a hard timeout using a bounded shared thread pool."""
    future = _SHARED_AGENT_EXECUTOR.submit(fn, *args, **kwargs)
    try:
        return future.result(timeout=timeout_s)
    except FuturesTimeoutError:
        future.cancel()
        raise


def _node_monitor(state: IncidentGraphState) -> dict[str, Any]:
    timeout_s = settings_manager.get().agent_timeout_seconds
    try:
        snapshot, record = _execute_with_timeout(
            monitoring_agent.run,
            timeout_s,
            scenario_override=state.get("scenario_override"),
            sample_override=state.get("sample_override"),
            history_override=state.get("history_override"),
        )
        executions = list(state.get("agent_executions", [])) + [record]
        return {"snapshot": snapshot, "agent_executions": executions}
    except FuturesTimeoutError:
        rec = AgentExecutionRecord(
            agent_name=monitoring_agent.name,
            current_task="Collect metrics",
            execution_status="timed_out",
            findings=f"Monitoring Agent timed out after {timeout_s}s.",
            execution_timestamp=utc_now_iso(),
        )
        return {
            "agent_executions": list(state.get("agent_executions", [])) + [rec],
            "status": "error",
            "message": rec.findings,
        }
    except Exception as exc:
        rec = AgentExecutionRecord(
            agent_name=monitoring_agent.name,
            current_task="Collect metrics",
            execution_status="failed",
            findings=f"Monitoring Agent error: {exc}",
            execution_timestamp=utc_now_iso(),
        )
        return {
            "agent_executions": list(state.get("agent_executions", [])) + [rec],
            "status": "error",
            "message": rec.findings,
        }


def _node_anomaly(state: IncidentGraphState) -> dict[str, Any]:
    if state.get("status") == "error" or "snapshot" not in state:
        return {"anomalies": [], "status": "error"}
    timeout_s = settings_manager.get().agent_timeout_seconds
    try:
        anomalies, record = _execute_with_timeout(anomaly_agent.run, timeout_s, state["snapshot"])
        executions = list(state.get("agent_executions", [])) + [record]
        incident_id = f"INC-{uuid.uuid4().hex[:8].upper()}" if anomalies else None
        return {
            "anomalies": anomalies,
            "incident_id": incident_id,
            "agent_executions": executions,
        }
    except FuturesTimeoutError:
        rec = AgentExecutionRecord(
            agent_name=anomaly_agent.name,
            current_task="Detect anomalies",
            execution_status="timed_out",
            findings=f"Anomaly Detection Agent timed out after {timeout_s}s.",
            execution_timestamp=utc_now_iso(),
        )
        return {
            "anomalies": [],
            "agent_executions": list(state.get("agent_executions", [])) + [rec],
            "status": "error",
            "message": rec.findings,
        }
    except Exception as exc:
        rec = AgentExecutionRecord(
            agent_name=anomaly_agent.name,
            current_task="Detect anomalies",
            execution_status="failed",
            findings=f"Anomaly Detection Agent failed: {exc}",
            execution_timestamp=utc_now_iso(),
        )
        return {
            "anomalies": [],
            "agent_executions": list(state.get("agent_executions", [])) + [rec],
            "status": "error",
            "message": rec.findings,
        }


def _route_after_anomaly(state: IncidentGraphState) -> str:
    if state.get("status") == "error":
        return "persist_only"
    if state.get("anomalies"):
        return "investigate"
    return "no_anomaly"


def _node_no_anomaly(state: IncidentGraphState) -> dict[str, Any]:
    now_iso = utc_now_iso()
    executions = list(state.get("agent_executions", []))
    for agent_name in (
        investigation_agent.name,
        root_cause_agent.name,
        evidence_agent.name,
    ):
        executions.append(
            AgentExecutionRecord(
                agent_name=agent_name,
                current_task="Standby — awaiting anomaly trigger",
                execution_status="skipped",
                findings="Skipped because no anomaly was detected in this monitoring cycle.",
                execution_timestamp=now_iso,
                duration_ms=0.0,
            )
        )
    return {
        "agent_executions": executions,
        "report": None,
        "status": "no_anomaly",
        "message": "System metrics within baseline. No incident created.",
    }


def _node_investigate(state: IncidentGraphState) -> dict[str, Any]:
    timeout_s = settings_manager.get().agent_timeout_seconds
    incident_id = state.get("incident_id") or f"INC-{uuid.uuid4().hex[:8].upper()}"
    try:
        findings, record = _execute_with_timeout(
            investigation_agent.run,
            timeout_s,
            incident_id=incident_id,
            snapshot=state["snapshot"],
            anomalies=state["anomalies"],
            logs_override=state.get("logs_override"),
            events_override=state.get("events_override"),
        )
        executions = list(state.get("agent_executions", [])) + [record]
        return {"findings": findings, "agent_executions": executions}
    except FuturesTimeoutError:
        rec = AgentExecutionRecord(
            agent_name=investigation_agent.name,
            current_task="Investigate logs and events",
            execution_status="timed_out",
            findings=f"Investigation Agent timed out after {timeout_s}s.",
            execution_timestamp=utc_now_iso(),
        )
        fallback_findings = InvestigationFindings(
            incident_id=incident_id,
            data_source=state["snapshot"].data_source,
            unavailable_sources=[rec.findings],
            summary=rec.findings,
        )
        return {
            "findings": fallback_findings,
            "agent_executions": list(state.get("agent_executions", [])) + [rec],
        }
    except Exception as exc:
        rec = AgentExecutionRecord(
            agent_name=investigation_agent.name,
            current_task="Investigate logs and events",
            execution_status="failed",
            findings=f"Investigation error (continuing with partial context): {exc}",
            execution_timestamp=utc_now_iso(),
        )
        fallback_findings = InvestigationFindings(
            incident_id=incident_id,
            data_source=state["snapshot"].data_source,
            unavailable_sources=[f"Investigation failed: {exc}"],
            summary=f"Partial investigation due to agent error: {exc}",
        )
        return {
            "findings": fallback_findings,
            "agent_executions": list(state.get("agent_executions", [])) + [rec],
        }


def _node_diagnose(state: IncidentGraphState) -> dict[str, Any]:
    timeout_s = settings_manager.get().agent_timeout_seconds
    try:
        diagnosis, record = _execute_with_timeout(
            root_cause_agent.run,
            timeout_s,
            snapshot=state["snapshot"],
            anomalies=state["anomalies"],
            findings=state["findings"],
        )
        executions = list(state.get("agent_executions", [])) + [record]
        return {"diagnosis": diagnosis, "agent_executions": executions}
    except FuturesTimeoutError:
        rec = AgentExecutionRecord(
            agent_name=root_cause_agent.name,
            current_task="Diagnose root cause",
            execution_status="timed_out",
            findings=f"Root Cause Agent timed out after {timeout_s}s.",
            failure_reason=f"Agent execution timed out after {timeout_s}s.",
            data_source="FALLBACK",
            execution_timestamp=utc_now_iso(),
        )
        fallback_diag = RootCauseDiagnosis(
            affected_service=state["snapshot"].metrics.service,
            affected_component="unknown",
            probable_root_cause=rec.findings,
            symptom_vs_cause="Unable to distinguish symptom from cause due to timeout.",
            detailed_explanation=rec.findings,
            alternative_possible_causes=["Manual review required due to agent timeout"],
        )
        return {
            "diagnosis": fallback_diag,
            "agent_executions": list(state.get("agent_executions", [])) + [rec],
        }
    except Exception as exc:
        rec = AgentExecutionRecord(
            agent_name=root_cause_agent.name,
            current_task="Diagnose root cause",
            execution_status="failed",
            findings=f"Root Cause Agent fallback triggered: {exc}",
            failure_reason=str(exc),
            data_source="FALLBACK",
            execution_timestamp=utc_now_iso(),
        )
        fallback_diag = RootCauseDiagnosis(
            affected_service=state["snapshot"].metrics.service,
            affected_component="unknown",
            probable_root_cause=f"Root cause analysis failed cleanly: {exc}",
            symptom_vs_cause="Unable to distinguish symptom from cause due to agent failure.",
            detailed_explanation=str(exc),
            alternative_possible_causes=["Manual review required due to agent timeout/error"],
        )
        return {
            "diagnosis": fallback_diag,
            "agent_executions": list(state.get("agent_executions", [])) + [rec],
        }


def _node_evidence(state: IncidentGraphState) -> dict[str, Any]:
    timeout_s = settings_manager.get().agent_timeout_seconds
    incident_id = state.get("incident_id") or f"INC-{uuid.uuid4().hex[:8].upper()}"
    prior = list(state.get("agent_executions", []))
    try:
        assessment, report, _record = _execute_with_timeout(
            evidence_agent.run,
            timeout_s,
            incident_id=incident_id,
            snapshot=state["snapshot"],
            anomalies=state["anomalies"],
            findings=state["findings"],
            diagnosis=state["diagnosis"],
            prior_executions=prior,
        )
        return {
            "assessment": assessment,
            "report": report,
            "agent_executions": report.agent_executions,
            "status": "incident_created",
            "message": f"Incident {report.incident_id} diagnosed with {report.confidence_score}/100 confidence.",
        }
    except FuturesTimeoutError:
        rec = AgentExecutionRecord(
            agent_name=evidence_agent.name,
            current_task="Score confidence and compile report",
            execution_status="timed_out",
            findings=f"Evidence Agent timed out after {timeout_s}s.",
            execution_timestamp=utc_now_iso(),
        )
        return {
            "agent_executions": prior + [rec],
            "status": "error",
            "message": rec.findings,
        }
    except Exception as exc:
        rec = AgentExecutionRecord(
            agent_name=evidence_agent.name,
            current_task="Score confidence and compile report",
            execution_status="failed",
            findings=f"Evidence Agent failed: {exc}",
            execution_timestamp=utc_now_iso(),
        )
        return {
            "agent_executions": prior + [rec],
            "status": "error",
            "message": f"Evidence compilation error: {exc}",
        }


def _node_approval_package(state: IncidentGraphState) -> dict[str, Any]:
    """Level 02: Generate recommendations, risk, validation, rollback & stop at Human Approval Gate."""
    report = state.get("report")
    if report is None:
        return {"approval_package": None}
    cfg = settings_manager.get()
    eff_slos = cfg.service_slos if state.get("service_slos") is None else state.get("service_slos")
    eff_ranges = cfg.target_ranges if state.get("target_ranges") is None else state.get("target_ranges")
    package = approval_service.build_package(
        report,
        persist=state.get("persist", True),
        service_slos=eff_slos,
        target_ranges=eff_ranges,
    )
    return {"approval_package": package}


def _node_persist(state: IncidentGraphState) -> dict[str, Any]:
    if not state.get("persist", True):
        return {}
    run_id = state.get("run_id") or f"run-{uuid.uuid4().hex[:8]}"
    snapshot = state.get("snapshot")
    if snapshot is not None:
        repository.save_metric_snapshot(snapshot.metrics)
    report = state.get("report")
    if report is not None:
        repository.save_incident(report)
    executions = state.get("agent_executions", [])
    if executions:
        repository.save_agent_runs(
            run_id=run_id,
            executions=executions,
            incident_id=report.incident_id if report else None,
        )
    return {}


def build_incident_graph():
    """Compile the LangGraph StateGraph coordinating all 5 ROOTCAUSE AI agents."""
    graph = StateGraph(IncidentGraphState)

    graph.add_node("monitor", _node_monitor)
    graph.add_node("detect_anomaly", _node_anomaly)
    graph.add_node("no_anomaly", _node_no_anomaly)
    graph.add_node("investigate", _node_investigate)
    graph.add_node("diagnose", _node_diagnose)
    graph.add_node("validate_evidence", _node_evidence)
    graph.add_node("generate_approval_package", _node_approval_package)
    graph.add_node("persist", _node_persist)

    graph.set_entry_point("monitor")
    graph.add_edge("monitor", "detect_anomaly")
    graph.add_conditional_edges(
        "detect_anomaly",
        _route_after_anomaly,
        {
            "investigate": "investigate",
            "no_anomaly": "no_anomaly",
            "persist_only": "persist",
        },
    )
    graph.add_edge("no_anomaly", "persist")
    graph.add_edge("investigate", "diagnose")
    graph.add_edge("diagnose", "validate_evidence")
    graph.add_edge("validate_evidence", "generate_approval_package")
    graph.add_edge("generate_approval_package", "persist")
    graph.add_edge("persist", END)

    return graph.compile()


compiled_incident_workflow = build_incident_graph()


def run_incident_workflow(
    scenario_override: str | None = None,
    sample_override: MetricSample | None = None,
    history_override: list[MetricSample] | None = None,
    logs_override: list[LogEntry] | None = None,
    events_override: list[SystemEvent] | None = None,
    persist: bool = True,
    service_slos: dict[str, float] | None = None,
    target_ranges: dict[str, tuple[float, float]] | None = None,
) -> WorkflowRunResponse:
    """Execute one full multi-agent monitoring & diagnosis cycle via LangGraph."""
    import time
    from backend.security.middleware import performance_monitor

    t0 = time.perf_counter()
    initial_state: IncidentGraphState = {
        "run_id": f"run-{uuid.uuid4().hex[:8]}",
        "scenario_override": scenario_override,
        "sample_override": sample_override,
        "history_override": history_override,
        "logs_override": logs_override,
        "events_override": events_override,
        "persist": persist,
        "service_slos": service_slos,
        "target_ranges": target_ranges,
        "agent_executions": [],
    }
    final_state = compiled_incident_workflow.invoke(initial_state)
    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    executions = final_state.get("agent_executions", [])
    any_timeout = any(ex.execution_status == "timed_out" for ex in executions)
    performance_monitor.record_workflow(total_ms, timed_out=any_timeout)
    for ex in executions:
        performance_monitor.record_agent(
            ex.agent_name,
            ex.duration_ms,
            timed_out=ex.execution_status == "timed_out",
        )

    report = final_state.get("report")
    if report is not None:
        report = report.model_copy(update={"workflow_duration_ms": total_ms})
        if persist:
            repository.save_incident(report)

    status = final_state.get("status", "no_anomaly")
    if status not in {"no_anomaly", "incident_created", "error"}:
        status = "error"

    return WorkflowRunResponse(
        status=status,  # type: ignore[arg-type]
        snapshot=final_state.get("snapshot"),
        anomalies=final_state.get("anomalies", []),
        incident=report,
        approval_package=final_state.get("approval_package"),
        agent_executions=executions,
        workflow_duration_ms=total_ms,
        message=final_state.get("message", ""),
    )
