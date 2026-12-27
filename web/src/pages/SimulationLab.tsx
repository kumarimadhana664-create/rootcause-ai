import { useEffect, useState } from 'react';
import { FlaskConical, Play } from 'lucide-react';
import { api } from '../services/api';
import type { ScenarioInfo, WorkflowRunResponse } from '../types/api';
import {
  AIScanner,
  AnimatedCard,
  AnimatedPage,
  AnimatedStatusBadge,
  ConfidenceRing,
  DataSourceBadge,
  ErrorState,
  PageHeader,
  SeverityBadge,
} from '../components/motion';

export function SimulationLab() {
  const [scenarios, setScenarios] = useState<ScenarioInfo | null>(null);
  const [selected, setSelected] = useState('db_connection_exhaustion');
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<WorkflowRunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .scenarios()
      .then((d) => {
        setScenarios(d);
        if (d.scenarios.some((s) => s.id === 'db_connection_exhaustion')) {
          setSelected('db_connection_exhaustion');
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load scenarios.'));
  }, []);

  const handleRun = async () => {
    setError(null);
    setRunning(true);
    try {
      await api.setScenario(selected);
      let latest: WorkflowRunResponse | null = null;
      for (let i = 0; i < 3; i += 1) {
        latest = await api.runWorkflow(selected);
      }
      setResult(latest);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Simulation failed.');
    } finally {
      setRunning(false);
    }
  };

  return (
    <AnimatedPage>
      <PageHeader
        title="Simulation Lab"
        subtitle="Safe read-only incident simulations (SIMULATED data only — zero real infrastructure changes)"
        actions={<DataSourceBadge source="SIMULATED" />}
      />

      {error && <ErrorState message={error} />}

      <AnimatedCard>
        <div className="flex flex-col gap-4 md:flex-row md:items-end">
          <div className="flex-1">
            <label className="mb-1.5 block text-xs font-medium text-[#CBD5E1]">Incident Scenario</label>
            <select
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
              className="w-full rounded-xl border border-[#263247] bg-[#0B0F19] px-3.5 py-2.5 text-sm text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
            >
              {(scenarios?.scenarios || []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.id} — {s.description}
                </option>
              ))}
            </select>
          </div>
          <button
            onClick={handleRun}
            disabled={running}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#8B5CF6] to-[#06B6D4] px-5 py-2.5 text-sm font-semibold text-white hover:opacity-95 disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {running ? 'Running 5 Agents…' : 'Start Simulation'}
          </button>
        </div>
      </AnimatedCard>

      {running && (
        <AnimatedCard className="flex items-center gap-4">
          <AIScanner state="running" size={64} />
          <div>
            <div className="text-sm font-semibold text-[#F8FAFC]">Executing 5-Agent LangGraph Workflow</div>
            <p className="text-xs text-[#94A3B8]">
              Collecting simulated telemetry, running anomaly detection, correlating logs, diagnosing root cause, and assembling approval package…
            </p>
          </div>
        </AnimatedCard>
      )}

      {result?.incident && !running && (
        <AnimatedCard>
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#263247] pb-4">
            <div>
              <div className="flex items-center gap-2">
                <FlaskConical className="h-4 w-4 text-[#F59E0B]" />
                <span className="font-mono text-sm text-[#A78BFA]">{result.incident.incident_id}</span>
                <SeverityBadge severity={result.incident.severity} />
                <DataSourceBadge source={result.incident.data_source} />
              </div>
              <h2 className="mt-1.5 text-lg font-semibold text-[#F8FAFC]">{result.incident.probable_root_cause}</h2>
            </div>
            <ConfidenceRing score={result.incident.confidence_score} />
          </div>
          <p className="mt-3 text-sm text-[#CBD5E1]">{result.incident.detailed_explanation}</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <AnimatedStatusBadge status={result.incident.investigation_status} />
            <span className="rounded-full border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-0.5 text-[11px] font-semibold text-[#FCA5A5]">
              {result.approval_package?.execution_status || 'NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE'}
            </span>
          </div>
        </AnimatedCard>
      )}
    </AnimatedPage>
  );
}
