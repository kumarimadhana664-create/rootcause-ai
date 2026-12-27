import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ArrowRight, Play, ShieldCheck } from 'lucide-react';
import { api } from '../services/api';
import type { OverviewResponse } from '../types/api';
import {
  AIScanner,
  AnimatedCard,
  AnimatedMetric,
  AnimatedPage,
  AnimatedStatusBadge,
  ConfidenceRing,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  PageHeader,
  SeverityBadge,
  SkeletonLoader,
} from '../components/motion';

export function CommandCenter({ refreshTick }: { refreshTick: number }) {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const load = async () => {
    try {
      setError(null);
      const ov = await api.overview();
      setData(ov);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load command center overview.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshTick]);

  const handleQuickRun = async () => {
    try {
      setRunning(true);
      await api.runWorkflow('db_connection_exhaustion');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Investigation failed.');
    } finally {
      setRunning(false);
    }
  };

  if (loading) return <SkeletonLoader rows={5} />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!data) return <EmptyState title="No overview data" description="Backend returned an empty response." />;

  const chartData = (data.metric_history || []).slice(-30).map((m) => ({
    time: new Date(m.timestamp).toLocaleTimeString([], { hour12: false }),
    cpu: m.cpu_usage,
    memory: m.memory_usage,
    latency: m.api_response_time_ms,
    dbPool: m.db_connection_usage_pct,
  }));

  return (
    <AnimatedPage>
      <PageHeader
        title="Command Center"
        subtitle="Real-time operational posture, multi-agent workflow activity, and root-cause readiness"
        actions={
          <>
            <DataSourceBadge source={data.data_source} />
            <button
              onClick={handleQuickRun}
              disabled={running}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#8B5CF6] to-[#6366F1] px-4 py-2 text-xs font-semibold text-white hover:opacity-95 disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? 'Investigating…' : 'Run DB Pool Demo'}
            </button>
          </>
        }
      />

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <AnimatedCard delay={0.02}>
          <div className="text-xs font-medium uppercase tracking-wider text-[#94A3B8]">System Health</div>
          <div className="mt-2 flex items-center justify-between">
            <span className="text-2xl font-bold text-[#F8FAFC]">{data.overall_health}</span>
            <AIScanner state={running ? 'running' : data.overall_health === 'CRITICAL' ? 'failed' : 'completed'} size={44} />
          </div>
          <div className="mt-1 flex items-center gap-1.5 text-xs text-[#10B981]">
            <ShieldCheck className="h-3.5 w-3.5" /> Read-only enforced
          </div>
        </AnimatedCard>

        <AnimatedCard delay={0.05}>
          <div className="text-xs font-medium uppercase tracking-wider text-[#94A3B8]">Active Incidents</div>
          <div className="mt-2 text-3xl font-bold text-[#F8FAFC]">
            <AnimatedMetric value={data.active_incidents} />
          </div>
          <div className="mt-1 text-xs text-[#94A3B8]">
            {data.critical_incidents} critical · {data.resolved_incidents} resolved
          </div>
        </AnimatedCard>

        <AnimatedCard delay={0.08}>
          <div className="text-xs font-medium uppercase tracking-wider text-[#94A3B8]">Pending Approvals</div>
          <div className="mt-2 text-3xl font-bold text-[#F59E0B]">
            <AnimatedMetric value={data.pending_approvals} />
          </div>
          <div className="mt-1 text-xs text-[#94A3B8]">
            Approved (not exec.): {data.approved_recommendations}
          </div>
        </AnimatedCard>

        <AnimatedCard delay={0.11}>
          <div className="text-xs font-medium uppercase tracking-wider text-[#94A3B8]">Detected Anomalies</div>
          <div className="mt-2 text-3xl font-bold text-[#06B6D4]">
            <AnimatedMetric value={data.total_anomalies_detected} />
          </div>
          <div className="mt-1 text-xs text-[#94A3B8]">
            Services monitored: {data.monitored_services.length}
          </div>
        </AnimatedCard>
      </div>

      {/* Charts + Latest Investigation */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <AnimatedCard className="lg:col-span-2" delay={0.14}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#F8FAFC]">Resource & DB Pool Utilization</h2>
            <DataSourceBadge source={data.data_source} />
          </div>
          <div className="h-[250px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="rcViolet" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#8B5CF6" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#8B5CF6" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="rcCyan" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#06B6D4" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#06B6D4" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#263247" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="time" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#111827', border: '1px solid #263247', borderRadius: 10 }}
                />
                <Area type="monotone" dataKey="cpu" name="CPU %" stroke="#8B5CF6" fill="url(#rcViolet)" strokeWidth={2} />
                <Area type="monotone" dataKey="dbPool" name="DB Pool %" stroke="#06B6D4" fill="url(#rcCyan)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </AnimatedCard>

        <AnimatedCard delay={0.18}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#F8FAFC]">Latest Investigation</h2>
            {data.latest_incident && <ConfidenceRing score={data.latest_incident.confidence_score} />}
          </div>
          {data.latest_incident ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <SeverityBadge severity={data.latest_incident.severity} />
                <AnimatedStatusBadge status={data.latest_incident.investigation_status} />
              </div>
              <div className="text-sm font-semibold text-[#F8FAFC]">{data.latest_incident.probable_root_cause}</div>
              <p className="text-xs leading-relaxed text-[#94A3B8]">
                {data.latest_incident.detailed_explanation.slice(0, 180)}…
              </p>
              <Link
                to="/incidents"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#A78BFA] hover:text-[#C4B5FD]"
              >
                Inspect full diagnosis <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          ) : (
            <EmptyState
              title="No investigations yet"
              description="Run the DB Pool Demo above or open Simulation Lab to trigger the 5-agent workflow."
            />
          )}
        </AnimatedCard>
      </div>

      {/* Recent Incidents */}
      <AnimatedCard delay={0.2}>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#F8FAFC]">Recent Incidents</h2>
          <Link to="/incidents" className="text-xs font-medium text-[#06B6D4] hover:underline">
            View all
          </Link>
        </div>
        {data.recent_incidents.length === 0 ? (
          <EmptyState title="No incidents recorded" description="Your SQLite incident log is currently empty." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#263247] text-[#94A3B8]">
                <tr>
                  <th className="py-2 pr-4">ID</th>
                  <th className="py-2 pr-4">Severity</th>
                  <th className="py-2 pr-4">Service</th>
                  <th className="py-2 pr-4">Root Cause</th>
                  <th className="py-2 pr-4">Source</th>
                  <th className="py-2">Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#263247]/60">
                {data.recent_incidents.map((inc) => (
                  <tr key={inc.incident_id} className="hover:bg-[#182131]/60">
                    <td className="py-2.5 pr-4 font-mono text-[#CBD5E1]">{inc.incident_id}</td>
                    <td className="py-2.5 pr-4"><SeverityBadge severity={inc.severity} /></td>
                    <td className="py-2.5 pr-4 text-[#F8FAFC]">{inc.affected_service}</td>
                    <td className="py-2.5 pr-4 text-[#CBD5E1]">{inc.probable_root_cause}</td>
                    <td className="py-2.5 pr-4"><DataSourceBadge source={inc.data_source} /></td>
                    <td className="py-2.5 font-semibold tabular-nums text-[#F8FAFC]">{inc.confidence_score}/100</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </AnimatedCard>
    </AnimatedPage>
  );
}
