import { useEffect, useState } from 'react';
import { api } from '../services/api';
import type { AgentExecutionRecord } from '../types/api';
import { AgentFlow } from '../components/AgentFlow';
import {
  AnimatedCard,
  AnimatedPage,
  AnimatedStatusBadge,
  DataSourceBadge,
  ErrorState,
  PageHeader,
  SkeletonLoader,
} from '../components/motion';

export function AgentIntelligence({ refreshTick }: { refreshTick: number }) {
  const [runs, setRuns] = useState<Array<AgentExecutionRecord & { run_id: string; incident_id: string | null }>>([]);
  const [selected, setSelected] = useState<{ rec: AgentExecutionRecord | null; name: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      setRuns(await api.agentRuns(60));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load agent runs.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshTick]);

  const latestRunId = runs[0]?.run_id;
  const latestExecutions = latestRunId ? runs.filter((r) => r.run_id === latestRunId).reverse() : [];

  if (loading) return <SkeletonLoader rows={4} />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  return (
    <AnimatedPage>
      <PageHeader
        title="Agent Intelligence"
        subtitle="Interactive LangGraph 5-agent workflow synchronized strictly with persisted backend execution state"
      />

      <AgentFlow
        executions={latestExecutions}
        running={false}
        onSelectAgent={(rec, name) => setSelected({ rec, name })}
      />

      {selected && (
        <AnimatedCard>
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#263247] pb-3">
            <h2 className="text-base font-semibold text-[#F8FAFC]">{selected.name}</h2>
            <div className="flex items-center gap-2">
              {selected.rec?.data_source && <DataSourceBadge source={selected.rec.data_source} />}
              <AnimatedStatusBadge status={selected.rec?.execution_status || 'waiting'} />
            </div>
          </div>
          {selected.rec ? (
            <div className="mt-4 grid grid-cols-1 gap-4 text-xs md:grid-cols-2">
              <div className="space-y-2">
                <div><span className="text-[#94A3B8]">Duration:</span> <span className="font-mono">{selected.rec.duration_ms.toFixed(2)} ms</span></div>
                <div><span className="text-[#94A3B8]">Model:</span> <span className="font-mono">{selected.rec.model_name || 'deterministic'}</span></div>
                <div><span className="text-[#94A3B8]">Retries:</span> <span className="font-mono">{selected.rec.retry_count || 0}</span></div>
                <div><span className="text-[#94A3B8]">Timestamp:</span> <span className="font-mono">{selected.rec.execution_timestamp}</span></div>
                {selected.rec.failure_reason && (
                  <div className="rounded-lg border border-[#F59E0B]/35 bg-[#F59E0B]/10 p-2.5 text-[#FDE68A]">
                    <strong>Fallback / Failure:</strong> {selected.rec.failure_reason}
                  </div>
                )}
              </div>
              <div>
                <div className="mb-1 text-[#94A3B8]">Findings</div>
                <p className="rounded-lg border border-[#263247] bg-[#0B0F19] p-3 text-[#CBD5E1]">{selected.rec.findings}</p>
              </div>
            </div>
          ) : (
            <p className="mt-3 text-xs text-[#94A3B8]">No execution record yet for this agent.</p>
          )}
        </AnimatedCard>
      )}
    </AnimatedPage>
  );
}
