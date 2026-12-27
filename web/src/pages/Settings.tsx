import { useEffect, useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { api } from '../services/api';
import type { AppSettingsMasked } from '../types/api';
import { AnimatedCard, AnimatedPage, ErrorState, PageHeader, SkeletonLoader } from '../components/motion';

export function Settings() {
  const [cfg, setCfg] = useState<AppSettingsMasked | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [promResult, setPromResult] = useState<string | null>(null);

  useEffect(() => {
    api
      .settings()
      .then(setCfg)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load settings.'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <SkeletonLoader rows={4} />;
  if (error) return <ErrorState message={error} />;
  if (!cfg) return null;

  const testProm = async () => {
    try {
      const res = await api.testPrometheus(cfg.prometheus_url);
      setPromResult(`${res.reachable ? 'Reachable' : 'Unavailable'}: ${res.message} (${res.method_used})`);
    } catch (err) {
      setPromResult(err instanceof Error ? err.message : 'Test failed.');
    }
  };

  return (
    <AnimatedPage>
      <PageHeader
        title="Settings"
        subtitle="Read-only monitoring configuration, LLM provider status, and timeout budgets (secrets masked)"
      />

      <div className="rounded-2xl border border-[#10B981]/35 bg-[#10B981]/10 p-4 text-xs text-[#A7F3D0] flex items-center gap-2">
        <ShieldCheck className="h-4 w-4 shrink-0" />
        READ-ONLY SECURITY POLICY ACTIVE — External monitoring integrations only allow HTTP GET. API keys are never exposed to the browser.
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <AnimatedCard className="space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-[#F8FAFC]">Monitoring & Prometheus</h2>
          <div className="flex justify-between"><span className="text-[#94A3B8]">Environment</span><span>{cfg.environment}</span></div>
          <div className="flex justify-between"><span className="text-[#94A3B8]">Monitoring Mode</span><span className="uppercase">{cfg.monitoring_mode}</span></div>
          <div className="flex justify-between"><span className="text-[#94A3B8]">Prometheus URL</span><span className="font-mono">{cfg.prometheus_url}</span></div>
          <div className="flex justify-between"><span className="text-[#94A3B8]">Anomaly Sensitivity</span><span className="uppercase">{cfg.anomaly_sensitivity}</span></div>
          <button
            onClick={testProm}
            className="mt-2 rounded-xl border border-[#263247] bg-[#182131] px-3 py-2 font-medium text-[#F8FAFC] hover:border-[#06B6D4]/50"
          >
            Test Prometheus (GET-only)
          </button>
          {promResult && <p className="text-[#CBD5E1]">{promResult}</p>}
        </AnimatedCard>

        <AnimatedCard className="space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-[#F8FAFC]">LLM & Timeout Budgets</h2>
          <div className="flex justify-between"><span className="text-[#94A3B8]">Provider</span><span className="uppercase">{cfg.llm_provider}</span></div>
          <div className="flex justify-between"><span className="text-[#94A3B8]">Model</span><span className="font-mono">{cfg.llm_model}</span></div>
          <div className="flex justify-between"><span className="text-[#94A3B8]">API Key Configured</span><span>{cfg.has_api_key ? 'Yes (masked)' : 'No'}</span></div>
          <div className="flex justify-between"><span className="text-[#94A3B8]">LLM Timeout</span><span className="font-mono">{cfg.llm_timeout_seconds}s</span></div>
          <div className="flex justify-between"><span className="text-[#94A3B8]">LLM Max Retries</span><span className="font-mono">{cfg.llm_max_retries}</span></div>
          <div className="flex justify-between"><span className="text-[#94A3B8]">Agent Timeout Budget</span><span className="font-mono">{cfg.agent_timeout_seconds}s</span></div>
        </AnimatedCard>
      </div>
    </AnimatedPage>
  );
}
