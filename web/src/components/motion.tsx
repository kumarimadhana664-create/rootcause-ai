import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { AlertTriangle, CheckCircle2, Info, Loader2, ShieldCheck, Wifi, WifiOff } from 'lucide-react';
import type { DataSource, Severity } from '../types/api';

export const pageVariants = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.24, ease: [0.22, 1, 0.36, 1] } },
  exit: { opacity: 0, y: -6, transition: { duration: 0.16 } },
};

export const cardVariants = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.26, ease: 'easeOut' } },
};

export function AnimatedPage({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return (
    <motion.div
      variants={pageVariants}
      initial="initial"
      animate="animate"
      exit="exit"
      className={`space-y-5 ${className}`}
    >
      {children}
    </motion.div>
  );
}

export function AnimatedCard({
  children,
  className = '',
  delay = 0,
}: {
  children: React.ReactNode;
  className?: string;
  delay?: number;
}) {
  return (
    <motion.div
      variants={cardVariants}
      initial="initial"
      animate="animate"
      transition={{ delay }}
      whileHover={{ y: -2 }}
      className={`rounded-2xl border border-[#263247] bg-[#111827]/90 backdrop-blur-sm p-5 transition-colors hover:border-[#8B5CF6]/45 ${className}`}
    >
      {children}
    </motion.div>
  );
}

export function AnimatedMetric({
  value,
  suffix = '',
  decimals = 0,
}: {
  value: number | null | undefined;
  suffix?: string;
  decimals?: number;
}) {
  const [display, setDisplay] = useState<number>(value ?? 0);

  useEffect(() => {
    if (value === null || value === undefined || Number.isNaN(value)) return;
    const start = display;
    const end = value;
    const duration = 380;
    const startTime = performance.now();
    let raf = 0;

    const tick = (now: number) => {
      const p = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setDisplay(start + (end - start) * eased);
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);

  if (value === null || value === undefined || Number.isNaN(value)) {
    return <span className="text-[#94A3B8]">N/A</span>;
  }
  return (
    <span className="tabular-nums">
      {display.toFixed(decimals)}
      {suffix}
    </span>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between border-b border-[#263247] pb-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#F8FAFC]">{title}</h1>
        <p className="mt-1 text-sm text-[#94A3B8]">{subtitle}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function SeverityBadge({ severity }: { severity: Severity | string }) {
  const sev = String(severity).toUpperCase();
  const styles: Record<string, string> = {
    CRITICAL: 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/40',
    HIGH: 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/40',
    MEDIUM: 'bg-[#06B6D4]/15 text-[#06B6D4] border-[#06B6D4]/40',
    LOW: 'bg-[#10B981]/15 text-[#10B981] border-[#10B981]/40',
    INFO: 'bg-[#94A3B8]/15 text-[#94A3B8] border-[#94A3B8]/30',
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${styles[sev] || styles.INFO}`}
    >
      {sev === 'CRITICAL' && <AlertTriangle className="h-3 w-3" />}
      {sev}
    </span>
  );
}

export function DataSourceBadge({ source }: { source: DataSource | string }) {
  const s = String(source).toUpperCase();
  const map: Record<string, string> = {
    REAL: 'bg-[#10B981]/15 text-[#10B981] border-[#10B981]/35',
    SIMULATED: 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/35',
    FALLBACK: 'bg-[#8B5CF6]/15 text-[#8B5CF6] border-[#8B5CF6]/35',
    UNAVAILABLE: 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/35',
  };
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${map[s] || map.UNAVAILABLE}`}>
      {s === 'REAL' && <ShieldCheck className="h-3 w-3" />}
      {s}
    </span>
  );
}

export function AnimatedStatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  const styles =
    s === 'completed' || s === 'resolved' || s === 'healthy'
      ? 'bg-[#10B981]/15 text-[#10B981] border-[#10B981]/35'
      : s === 'running'
        ? 'bg-[#8B5CF6]/15 text-[#A78BFA] border-[#8B5CF6]/45'
        : s === 'failed' || s === 'timed_out' || s === 'critical'
          ? 'bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/35'
          : s === 'partial' || s === 'fallback' || s === 'degraded' || s === 'pending approval'
            ? 'bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/35'
            : 'bg-[#94A3B8]/15 text-[#94A3B8] border-[#94A3B8]/30';
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${styles}`}>
      {s === 'running' && <Loader2 className="h-3 w-3 animate-spin" />}
      {s === 'completed' && <CheckCircle2 className="h-3 w-3" />}
      {status}
    </span>
  );
}

export function ConnectionIndicator({ connected, label }: { connected: boolean; label?: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
        connected
          ? 'border-[#10B981]/35 bg-[#10B981]/10 text-[#10B981]'
          : 'border-[#EF4444]/35 bg-[#EF4444]/10 text-[#EF4444]'
      }`}
    >
      {connected ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
      {label || (connected ? 'API Connected' : 'Disconnected')}
    </span>
  );
}

export function AIScanner({
  state = 'idle',
  size = 88,
}: {
  state?: 'idle' | 'running' | 'completed' | 'fallback' | 'failed';
  size?: number;
}) {
  const color =
    state === 'completed'
      ? '#10B981'
      : state === 'fallback'
        ? '#F59E0B'
        : state === 'failed'
          ? '#EF4444'
          : '#8B5CF6';
  const spinning = state === 'running';
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <div
        className={`absolute inset-0 rounded-full border-2 border-dashed ${spinning ? 'rc-spin-slow' : ''}`}
        style={{ borderColor: color, opacity: state === 'idle' ? 0.35 : 0.85 }}
      />
      <div
        className={`absolute inset-2 rounded-full border ${spinning ? 'rc-spin-reverse' : ''}`}
        style={{ borderColor: state === 'running' ? '#06B6D4' : color, opacity: 0.6 }}
      />
      <div
        className={`flex h-10 w-10 items-center justify-center rounded-full ${spinning ? 'rc-pulse-soft' : ''}`}
        style={{ backgroundColor: `${color}22`, border: `1px solid ${color}` }}
      >
        <span className="text-xs font-bold tracking-wider" style={{ color }}>
          AI
        </span>
      </div>
    </div>
  );
}

export function AIOrb({
  state = 'idle',
}: {
  state?: 'idle' | 'listening' | 'processing' | 'responding' | 'completed' | 'error';
}) {
  const color =
    state === 'listening'
      ? '#06B6D4'
      : state === 'completed'
        ? '#10B981'
        : state === 'error'
          ? '#EF4444'
          : '#8B5CF6';
  return (
    <div className="relative inline-flex h-10 w-10 items-center justify-center">
      <span
        className={`absolute inset-0 rounded-full blur-md ${state === 'processing' ? 'rc-spin-slow' : 'rc-pulse-soft'}`}
        style={{ backgroundColor: `${color}55` }}
      />
      <span
        className="relative flex h-8 w-8 items-center justify-center rounded-full border"
        style={{
          background: `radial-gradient(circle at 30% 30%, ${color}, #0B0F19)`,
          borderColor: `${color}aa`,
        }}
      />
    </div>
  );
}

export function ConfidenceRing({ score }: { score: number | null | undefined }) {
  if (score === null || score === undefined) {
    return <span className="text-xs text-[#94A3B8]">N/A</span>;
  }
  const clamped = Math.max(0, Math.min(100, score));
  const r = 24;
  const c = 2 * Math.PI * r;
  const offset = c - (clamped / 100) * c;
  const color = clamped >= 75 ? '#10B981' : clamped >= 45 ? '#F59E0B' : '#EF4444';
  return (
    <div className="relative inline-flex h-14 w-14 items-center justify-center">
      <svg className="h-14 w-14 -rotate-90" viewBox="0 0 60 60">
        <circle cx="30" cy="30" r={r} stroke="#263247" strokeWidth="5" fill="none" />
        <motion.circle
          cx="30"
          cy="30"
          r={r}
          stroke={color}
          strokeWidth="5"
          fill="none"
          strokeLinecap="round"
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 0.65, ease: 'easeOut' }}
          strokeDasharray={c}
        />
      </svg>
      <span className="absolute text-xs font-bold tabular-nums text-[#F8FAFC]">{Math.round(clamped)}</span>
    </div>
  );
}

export function SkeletonLoader({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3">
      {Array.from({ length: rows }).map((_, idx) => (
        <div key={idx} className="rc-shimmer h-14 w-full rounded-xl border border-[#263247]" />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-[#263247] bg-[#111827]/60 px-6 py-12 text-center">
      <Info className="mb-3 h-8 w-8 text-[#94A3B8]" />
      <h3 className="text-base font-semibold text-[#F8FAFC]">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-[#94A3B8]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-2xl border border-[#EF4444]/40 bg-[#EF4444]/10 p-5 text-sm text-[#F8FAFC]">
      <div className="flex items-center gap-2 font-semibold text-[#EF4444]">
        <AlertTriangle className="h-4 w-4" />
        Backend Request Error
      </div>
      <p className="mt-1 text-[#CBD5E1]">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-3 rounded-lg border border-[#EF4444]/40 bg-[#182131] px-3 py-1.5 text-xs font-medium text-[#F8FAFC] hover:bg-[#223047]"
        >
          Retry
        </button>
      )}
    </div>
  );
}
