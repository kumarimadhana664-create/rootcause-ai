import { useEffect, useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import { api } from '../services/api';
import type { IncidentReport } from '../types/api';
import {
  AnimatedCard,
  AnimatedPage,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  PageHeader,
  SeverityBadge,
  SkeletonLoader,
} from '../components/motion';

export function KnowledgeHistory() {
  const [incidents, setIncidents] = useState<IncidentReport[]>([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .incidents()
      .then(setIncidents)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load history.'))
      .finally(() => setLoading(false));
  }, []);

  const filtered = useMemo(() => {
    if (!query.trim()) return incidents;
    const q = query.toLowerCase();
    return incidents.filter((i) =>
      `${i.incident_id} ${i.affected_service} ${i.probable_root_cause} ${i.detailed_explanation}`.toLowerCase().includes(q)
    );
  }, [incidents, query]);

  if (loading) return <SkeletonLoader rows={4} />;
  if (error) return <ErrorState message={error} />;

  return (
    <AnimatedPage>
      <PageHeader
        title="Knowledge & History"
        subtitle="Searchable historical incident records and root-cause knowledge from SQLite"
      />

      <div className="relative">
        <Search className="absolute left-3 top-2.5 h-4 w-4 text-[#94A3B8]" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search previous root causes, services, or evidence…"
          className="w-full rounded-xl border border-[#263247] bg-[#111827] py-2 pl-9 pr-3 text-sm text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
        />
      </div>

      {filtered.length === 0 ? (
        <EmptyState title="No historical incidents found" description="Investigate an incident to build your team's diagnostic knowledge base." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {filtered.map((inc) => (
            <AnimatedCard key={inc.incident_id}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-xs text-[#A78BFA]">{inc.incident_id}</span>
                <div className="flex gap-1.5">
                  <SeverityBadge severity={inc.severity} />
                  <DataSourceBadge source={inc.data_source} />
                </div>
              </div>
              <h3 className="mt-2 text-sm font-semibold text-[#F8FAFC]">{inc.probable_root_cause}</h3>
              <p className="mt-1 text-xs leading-relaxed text-[#94A3B8]">{inc.detailed_explanation.slice(0, 180)}…</p>
              <div className="mt-3 flex items-center justify-between text-[11px] text-[#94A3B8]">
                <span>Service: {inc.affected_service}</span>
                <span>Confidence: {inc.confidence_score}/100</span>
              </div>
            </AnimatedCard>
          ))}
        </div>
      )}
    </AnimatedPage>
  );
}
