import { useEffect, useState } from 'react';
import { api } from '../services/api';
import type { AgentExecutionRecord } from '../types/api';
import {
  AnimatedCard,
  AnimatedPage,
  AnimatedStatusBadge,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  PageHeader,
  SkeletonLoader,
} from '../components/motion';

export function LiveTrace({ refreshTick }: { refreshTick: number }) {
  const [runs, setRuns] = useState<Array<AgentExecutionRecord & { run_id: string; incident_id: string | null }>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      setRuns(await api.agentRuns(80));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load traces.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshTick]);

  const maxDur = Math.max(1, ...runs.map((r) => r.duration_ms || 0));

  if (loading) return <SkeletonLoader rows={5} />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  return (
    <AnimatedPage>
      <PageHeader
        title="Live Trace"
        subtitle="Waterfall execution timeline, agent latencies, retries, timeouts, and fallback events"
      />

      {runs.length === 0 ? (
        <EmptyState title="No trace records yet" description="Execute an investigation workflow to capture agent trace spans." />
      ) : (
        <AnimatedCard>
          <div className="space-y-3">
            {runs.slice(0, 30).map((r, i) => {
              const pct = Math.max(2, Math.min(100, ((r.duration_ms || 0) / maxDur) * 100));
              const barColor =
                r.execution_status === 'failed' || r.execution_status === 'timed_out'
                  ? '#EF4444'
                  : r.data_source === 'FALLBACK' || r.failure_reason
                    ? '#F59E0B'
                    : '#8B5CF6';
              return (
                <div key={`${r.run_id}-${i}`} className="rounded-xl border border-[#263247] bg-[#0B0F19] p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[#94A3B8]">{r.run_id}</span>
                      <span className="font-semibold text-[#F8FAFC]">{r.agent_name}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      {r.data_source && <DataSourceBadge source={r.data_source} />}
                      <AnimatedStatusBadge status={r.execution_status} />
                      <span className="font-mono tabular-nums text-[#CBD5E1]">{(r.duration_ms || 0).toFixed(1)} ms</span>
                    </div>
                  </div>
                  <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[#182131]">
                    <div className="h-full rounded-full transition-all duration-300" style={{ width: `${pct}%`, backgroundColor: barColor }} />
                  </div>
                  {r.failure_reason && (
                    <div className="mt-1.5 text-[11px] text-[#FDE68A]">Reason: {r.failure_reason}</div>
                  )}
                </div>
              );
            })}
          </div>
        </AnimatedCard>
      )}
    </AnimatedPage>
  );
}
