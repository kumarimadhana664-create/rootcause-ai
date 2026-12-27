import { useEffect, useState } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../services/api';
import type { LiveMetricsResponse } from '../types/api';
import {
  AnimatedCard,
  AnimatedMetric,
  AnimatedPage,
  DataSourceBadge,
  ErrorState,
  PageHeader,
  SkeletonLoader,
} from '../components/motion';

export function MetricsExplorer({ refreshTick }: { refreshTick: number }) {
  const [data, setData] = useState<LiveMetricsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (advance = false) => {
    try {
      setError(null);
      setData(await api.liveMetrics(advance));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load live metrics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(false);
  }, [refreshTick]);

  if (loading) return <SkeletonLoader rows={4} />;
  if (error) return <ErrorState message={error} onRetry={() => load(false)} />;
  if (!data) return null;

  const series = (data.history || []).slice(-40).map((m) => ({
    time: new Date(m.timestamp).toLocaleTimeString([], { hour12: false }),
    cpu: m.cpu_usage,
    memory: m.memory_usage,
    latency: m.api_response_time_ms,
    errorRate: m.http_error_rate_pct,
    dbLatency: m.db_latency_ms,
    dbPool: m.db_connection_usage_pct,
  }));

  const latest = data.latest;
  return (
    <AnimatedPage>
      <PageHeader
        title="Metrics Explorer"
        subtitle="GET-only read-only telemetry with explicit REAL vs SIMULATED provenance"
        actions={
          <>
            <DataSourceBadge source={data.data_source} />
            <button
              onClick={() => load(true)}
              className="rounded-xl border border-[#263247] bg-[#182131] px-3 py-1.5 text-xs font-medium text-[#F8FAFC] hover:border-[#06B6D4]/50"
            >
              Collect Sample
            </button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <AnimatedCard><div className="text-xs text-[#94A3B8]">CPU Usage</div><div className="mt-1 text-2xl font-bold"><AnimatedMetric value={latest.cpu_usage} suffix="%" decimals={1} /></div></AnimatedCard>
        <AnimatedCard><div className="text-xs text-[#94A3B8]">Memory Usage</div><div className="mt-1 text-2xl font-bold"><AnimatedMetric value={latest.memory_usage} suffix="%" decimals={1} /></div></AnimatedCard>
        <AnimatedCard><div className="text-xs text-[#94A3B8]">API p95 Latency</div><div className="mt-1 text-2xl font-bold"><AnimatedMetric value={latest.api_response_time_ms} suffix=" ms" /></div></AnimatedCard>
        <AnimatedCard><div className="text-xs text-[#94A3B8]">HTTP 5xx Rate</div><div className="mt-1 text-2xl font-bold"><AnimatedMetric value={latest.http_error_rate_pct} suffix="%" decimals={2} /></div></AnimatedCard>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <AnimatedCard>
          <h3 className="mb-3 text-sm font-semibold">Compute & DB Pool (%)</h3>
          <div className="h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={series}>
                <CartesianGrid stroke="#263247" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="time" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#111827', border: '1px solid #263247', borderRadius: 10 }} />
                <Line type="monotone" dataKey="cpu" name="CPU %" stroke="#8B5CF6" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="memory" name="Memory %" stroke="#06B6D4" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="dbPool" name="DB Pool %" stroke="#F59E0B" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </AnimatedCard>

        <AnimatedCard>
          <h3 className="mb-3 text-sm font-semibold">API & DB Latency (ms)</h3>
          <div className="h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={series}>
                <CartesianGrid stroke="#263247" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="time" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#111827', border: '1px solid #263247', borderRadius: 10 }} />
                <Line type="monotone" dataKey="latency" name="API p95 (ms)" stroke="#EF4444" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="dbLatency" name="DB Latency (ms)" stroke="#8B5CF6" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </AnimatedCard>
      </div>
    </AnimatedPage>
  );
}
