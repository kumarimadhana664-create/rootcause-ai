export type DataSource = 'REAL' | 'SIMULATED' | 'FALLBACK' | 'UNAVAILABLE';
export type Severity = 'INFO' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type AgentExecutionStatus = 'completed' | 'skipped' | 'failed' | 'timed_out' | 'running' | 'waiting';

export interface AuthUser {
  user_id: string;
  email: string;
  full_name: string;
  role: 'admin' | 'engineer' | 'viewer';
  is_active: boolean;
  permissions: string[];
}

export interface MetricSample {
  timestamp: string;
  service: string;
  data_source: DataSource;
  scenario: string;
  cpu_usage: number | null;
  memory_usage: number | null;
  disk_usage: number | null;
  network_traffic_mbps: number | null;
  network_latency_ms: number | null;
  api_response_time_ms: number | null;
  http_error_rate_pct: number | null;
  db_latency_ms: number | null;
  db_connection_usage_pct: number | null;
  db_active_connections: number | null;
  db_max_connections: number | null;
  unavailable_metrics?: string[];
}

export interface ServiceHealth {
  service: string;
  status: 'healthy' | 'degraded' | 'critical' | 'unknown';
  dependencies: string[];
  data_source: DataSource;
  details: string;
}

export interface AnomalyRecord {
  metric_name: string;
  observed_value: number;
  expected_baseline: number;
  unit: string;
  deviation_score: number;
  isolation_score: number;
  detection_method: string;
  detection_timestamp: string;
  severity: Severity;
  explanation: string;
}

export interface TimelineEntry {
  timestamp: string;
  source: string;
  event: string;
  severity: string;
  data_source: DataSource;
}

export interface LogEntry {
  timestamp: string;
  service: string;
  level: 'INFO' | 'WARN' | 'ERROR' | 'CRITICAL';
  message: string;
  data_source: DataSource;
}

export interface AgentExecutionRecord {
  agent_name: string;
  current_task: string;
  execution_status: AgentExecutionStatus;
  findings: string;
  execution_timestamp: string;
  duration_ms: number;
  retry_count?: number;
  model_name?: string | null;
  failure_reason?: string | null;
  data_source?: string | null;
  output?: Record<string, unknown>;
}

export interface IncidentReport {
  incident_id: string;
  incident_timestamp: string;
  severity: Severity;
  affected_service: string;
  affected_component: string;
  data_source: DataSource;
  scenario: string;
  lifecycle_status: 'active' | 'investigating' | 'resolved';
  investigation_status: 'completed' | 'partial' | 'failed';
  diagnosis_status: 'diagnosed' | 'inconclusive';
  reasoning_mode: 'deterministic' | 'llm_assisted';
  llm_provider_used: string;
  workflow_duration_ms: number;
  detected_abnormal_signal: string;
  observed_metric: string;
  expected_baseline: string;
  anomalies: AnomalyRecord[];
  investigation_summary: string;
  probable_root_cause: string;
  detailed_explanation: string;
  recommendations: string[];
  supporting_evidence: string[];
  correlated_events: string[];
  alternative_possible_causes: string[];
  confidence_score: number;
  confidence_explanation: string;
  missing_evidence: string[];
  conflicting_signals: string[];
  confirmed_observations: string[];
  probable_explanations: string[];
  unverified_hypotheses: string[];
  timeline: TimelineEntry[];
  related_logs: LogEntry[];
  agent_executions: AgentExecutionRecord[];
  read_only_verification_status: string;
}

export interface OverviewResponse {
  overall_health: string;
  total_incidents: number;
  active_incidents: number;
  resolved_incidents: number;
  critical_incidents: number;
  pending_approvals: number;
  approved_recommendations: number;
  total_anomalies_detected: number;
  monitored_services: string[];
  service_health: ServiceHealth[];
  latest_incident: IncidentReport | null;
  recent_incidents: IncidentReport[];
  latest_metrics: MetricSample | null;
  metric_history: MetricSample[];
  data_source: DataSource;
  read_only: boolean;
}

export interface LiveMetricsResponse {
  data_source: DataSource;
  prometheus_status: string;
  prometheus_reachable?: boolean;
  unavailable_metrics?: string[];
  scenario?: string;
  latest: MetricSample;
  history: MetricSample[];
  logs: LogEntry[];
  events: Array<{ timestamp: string; service: string; event_type: string; description: string; data_source: DataSource }>;
  service_health: ServiceHealth[];
}

export interface WorkflowRunResponse {
  status: 'no_anomaly' | 'incident_created' | 'error';
  incident: IncidentReport | null;
  approval_package: ApprovalPackage | null;
  agent_executions: AgentExecutionRecord[];
  workflow_duration_ms: number;
  message: string;
}

export interface ApprovalPackage {
  package_id: string;
  incident_id: string;
  approval_status: string;
  approval_blocked?: boolean;
  approval_block_reason?: string;
  execution_status: string;
  human_approval_banner: string;
  confidence_score: number;
  data_source: DataSource;
}

export interface ScenarioInfo {
  current: string;
  scenarios: Array<{ id: string; description: string }>;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  monitoring_mode: string;
  read_only: { read_only_enforced: boolean };
}

export interface PerformanceResponse {
  uptime_seconds: number;
  total_requests: number;
  requests_per_second: number;
  error_rate_pct: number;
  timeout_count: number;
  api_latency: { avg_ms: number; p50_ms: number; p95_ms: number; p99_ms: number; count: number };
  database_latency: { avg_ms: number; p95_ms: number; count: number };
  ai_workflow_latency: { avg_ms: number; p95_ms: number; count: number };
  agent_latency: Record<string, { avg_ms: number; p50_ms: number; p95_ms: number; p99_ms: number; count: number }>;
}

export interface AppSettingsMasked {
  environment: string;
  monitoring_mode: 'simulated' | 'prometheus';
  monitoring_interval_seconds: number;
  prometheus_url: string;
  prometheus_timeout_seconds: number;
  anomaly_sensitivity: 'low' | 'medium' | 'high';
  llm_provider: string;
  llm_model: string;
  has_api_key: boolean;
  llm_timeout_seconds: number;
  llm_max_retries: number;
  agent_timeout_seconds: number;
  ui_theme: 'dark' | 'light';
  read_only_mode: boolean;
}
