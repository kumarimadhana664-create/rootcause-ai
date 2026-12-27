import { useEffect, useMemo, useState } from 'react';
import { Copy, Search, X } from 'lucide-react';
import { api } from '../services/api';
import type { IncidentReport } from '../types/api';
import {
  AnimatedCard,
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

export function IncidentCenter({ refreshTick }: { refreshTick: number }) {
  const [incidents, setIncidents] = useState<IncidentReport[]>([]);
  const [selected, setSelected] = useState<IncidentReport | null>(null);
  const [query, setQuery] = useState('');
  const [sevFilter, setSevFilter] = useState('ALL');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      setIncidents(await api.incidents());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load incidents.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshTick]);

  const filtered = useMemo(() => {
    return incidents.filter((inc) => {
      if (sevFilter !== 'ALL' && inc.severity !== sevFilter) return false;
      if (query) {
        const hay = `${inc.incident_id} ${inc.affected_service} ${inc.probable_root_cause}`.toLowerCase();
        if (!hay.includes(query.toLowerCase())) return false;
      }
      return true;
    });
  }, [incidents, query, sevFilter]);

  if (loading) return <SkeletonLoader rows={5} />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  return (
    <AnimatedPage>
      <PageHeader
        title="Incident Center"
        subtitle="Filter, inspect, and audit every diagnosed incident with full evidence provenance"
      />

      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search incident ID, service, or root cause…"
            className="w-full rounded-xl border border-[#263247] bg-[#111827] py-2 pl-9 pr-3 text-sm text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
          />
        </div>
        <select
          value={sevFilter}
          onChange={(e) => setSevFilter(e.target.value)}
          className="rounded-xl border border-[#263247] bg-[#111827] px-3 py-2 text-sm text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
        >
          {['ALL', 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'INFO'].map((s) => (
            <option key={s} value={s}>
              Severity: {s}
            </option>
          ))}
        </select>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          title="No matching incidents"
          description="Try clearing your filters or run a simulation from Command Center / Simulation Lab."
        />
      ) : (
        <AnimatedCard>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#263247] text-[#94A3B8]">
                <tr>
                  <th className="py-2 pr-4">Incident ID</th>
                  <th className="py-2 pr-4">Severity</th>
                  <th className="py-2 pr-4">Service</th>
                  <th className="py-2 pr-4">Probable Root Cause</th>
                  <th className="py-2 pr-4">Investigation</th>
                  <th className="py-2 pr-4">Source</th>
                  <th className="py-2">Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#263247]/60">
                {filtered.map((inc) => (
                  <tr
                    key={inc.incident_id}
                    onClick={() => setSelected(inc)}
                    className="cursor-pointer transition hover:bg-[#182131]"
                  >
                    <td className="py-3 pr-4 font-mono text-[#A78BFA]">{inc.incident_id}</td>
                    <td className="py-3 pr-4"><SeverityBadge severity={inc.severity} /></td>
                    <td className="py-3 pr-4 text-[#F8FAFC]">{inc.affected_service}</td>
                    <td className="py-3 pr-4 text-[#CBD5E1]">{inc.probable_root_cause}</td>
                    <td className="py-3 pr-4"><AnimatedStatusBadge status={inc.investigation_status} /></td>
                    <td className="py-3 pr-4"><DataSourceBadge source={inc.data_source} /></td>
                    <td className="py-3 font-semibold tabular-nums">{inc.confidence_score}/100</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </AnimatedCard>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm" onClick={() => setSelected(null)}>
          <div
            onClick={(e) => e.stopPropagation()}
            className="h-full w-full max-w-xl overflow-y-auto border-l border-[#263247] bg-[#111827] p-6 space-y-5"
          >
            <div className="flex items-start justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-semibold text-[#A78BFA]">{selected.incident_id}</span>
                  <button
                    onClick={() => navigator.clipboard.writeText(selected.incident_id)}
                    className="rounded p-1 text-[#94A3B8] hover:bg-[#182131]"
                    title="Copy ID"
                  >
                    <Copy className="h-3.5 w-3.5" />
                  </button>
                </div>
                <h2 className="mt-1 text-lg font-semibold text-[#F8FAFC]">{selected.probable_root_cause}</h2>
              </div>
              <button onClick={() => setSelected(null)} className="rounded-lg p-1 text-[#94A3B8] hover:bg-[#182131]">
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-[#263247] bg-[#182131] p-4">
              <div className="space-y-1">
                <div className="flex flex-wrap gap-2">
                  <SeverityBadge severity={selected.severity} />
                  <DataSourceBadge source={selected.data_source} />
                  <AnimatedStatusBadge status={selected.investigation_status} />
                </div>
                <p className="text-xs text-[#94A3B8]">{selected.read_only_verification_status}</p>
              </div>
              <ConfidenceRing score={selected.confidence_score} />
            </div>

            <section>
              <h3 className="mb-1 text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">Explanation</h3>
              <p className="text-sm leading-relaxed text-[#CBD5E1]">{selected.detailed_explanation}</p>
            </section>

            <section>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">Confirmed Evidence</h3>
              <ul className="space-y-1 text-xs text-[#CBD5E1]">
                {(selected.confirmed_observations || selected.supporting_evidence).map((ev, i) => (
                  <li key={i} className="rounded-lg border border-[#263247] bg-[#0B0F19] px-3 py-2">
                    {ev}
                  </li>
                ))}
              </ul>
            </section>

            {selected.missing_evidence.length > 0 && (
              <section>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[#F59E0B]">Missing Evidence</h3>
                <ul className="space-y-1 text-xs text-[#FDE68A]">
                  {selected.missing_evidence.map((m, i) => (
                    <li key={i} className="rounded-lg border border-[#F59E0B]/30 bg-[#F59E0B]/10 px-3 py-2">
                      {m}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </div>
      )}
    </AnimatedPage>
  );
}
