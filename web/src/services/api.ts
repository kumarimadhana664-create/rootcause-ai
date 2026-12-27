import type {
  AppSettingsMasked,
  ApprovalPackage,
  AuthUser,
  HealthResponse,
  IncidentReport,
  LiveMetricsResponse,
  OverviewResponse,
  PerformanceResponse,
  ScenarioInfo,
  WorkflowRunResponse,
  AgentExecutionRecord,
} from '../types/api';

const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
const TOKEN_KEY = 'rc_access_token';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init.headers as Record<string, string>) || {}),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // keep HTTP status text
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<HealthResponse>('/api/v1/health'),
  authStatus: () => req<{ has_users: boolean; allow_public_registration: boolean; hash_algorithm: string }>('/api/v1/auth/status'),
  login: async (email: string, password: string) => {
    const data = await req<{ user: AuthUser; tokens: { access_token: string } }>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setToken(data.tokens.access_token);
    return data.user;
  },
  register: (email: string, password: string, full_name: string) =>
    req('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, full_name }),
    }),
  me: () => req<AuthUser>('/api/v1/auth/me'),
  logout: async () => {
    try {
      await req('/api/v1/auth/logout', { method: 'POST' });
    } finally {
      setToken(null);
    }
  },
  overview: () => req<OverviewResponse>('/api/v1/overview'),
  liveMetrics: (advance = false) => req<LiveMetricsResponse>(`/api/v1/metrics/live?advance=${advance}`),
  scenarios: () => req<ScenarioInfo>('/api/v1/scenarios'),
  setScenario: (scenario: string) =>
    req<{ scenario: string; description: string }>('/api/v1/simulator/scenario', {
      method: 'POST',
      body: JSON.stringify({ scenario }),
    }),
  runWorkflow: (scenario?: string) =>
    req<WorkflowRunResponse>('/api/v1/workflows/run', {
      method: 'POST',
      body: JSON.stringify({ scenario: scenario || null, persist: true }),
    }),
  incidents: () => req<IncidentReport[]>('/api/v1/incidents'),
  incident: (id: string) => req<IncidentReport>(`/api/v1/incidents/${encodeURIComponent(id)}`),
  agentRuns: (limit = 50) => req<Array<AgentExecutionRecord & { run_id: string; incident_id: string | null }>>(`/api/v1/agents/runs?limit=${limit}`),
  approvals: () => req<ApprovalPackage[]>('/api/v1/approvals'),
  performance: () => req<PerformanceResponse>('/api/v1/performance'),
  settings: () => req<AppSettingsMasked>('/api/v1/settings'),
  updateSettings: (patch: Partial<AppSettingsMasked>) =>
    req<AppSettingsMasked>('/api/v1/settings', {
      method: 'PUT',
      body: JSON.stringify(patch),
    }),
  testPrometheus: (url: string) =>
    req<{ reachable: boolean; message: string; method_used: string; read_only_verified: boolean }>(
      `/api/v1/prometheus/test?url=${encodeURIComponent(url)}`
    ),
};
