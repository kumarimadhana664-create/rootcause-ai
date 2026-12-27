import { useState } from 'react';
import { motion } from 'framer-motion';
import { ShieldCheck, Lock, Loader2 } from 'lucide-react';
import { api } from '../services/api';
import type { AuthUser } from '../types/api';

export function LoginPage({ onAuthenticated }: { onAuthenticated: (user: AuthUser) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      if (mode === 'login') {
        const user = await api.login(email.trim(), password);
        onAuthenticated(user);
      } else {
        await api.register(email.trim(), password, fullName.trim());
        setNotice('Account created. You can now sign in.');
        setMode('login');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rc-ambient-bg flex min-h-screen items-center justify-center p-4">
      <div className="grid w-full max-w-4xl grid-cols-1 gap-6 md:grid-cols-2">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          className="rounded-2xl border border-[#263247] bg-[#111827]/90 p-8"
        >
          <div className="mb-5 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#06B6D4] text-sm font-bold text-white">
              RC
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-[#F8FAFC]">ROOTCAUSE AI</h1>
              <p className="text-xs font-semibold uppercase tracking-wider text-[#06B6D4]">
                AI Incident Command Center
              </p>
            </div>
          </div>
          <p className="text-sm leading-relaxed text-[#94A3B8]">
            Autonomous multi-agent incident detection, evidence-grounded root-cause analysis,
            8-dimension risk assessment, and human-gated remediation planning.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#10B981]/35 bg-[#10B981]/10 px-3 py-1 text-[11px] font-semibold text-[#10B981]">
              <ShieldCheck className="h-3.5 w-3.5" /> READ-ONLY MONITORING
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#06B6D4]/35 bg-[#06B6D4]/10 px-3 py-1 text-[11px] font-semibold text-[#06B6D4]">
              <Lock className="h-3.5 w-3.5" /> HUMAN APPROVAL GATE
            </span>
          </div>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.08 }}
          className="rounded-2xl border border-[#263247] bg-[#111827]/95 p-8"
        >
          <div className="mb-5 flex rounded-xl border border-[#263247] bg-[#182131] p-1">
            {(['login', 'register'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setMode(m);
                  setError(null);
                  setNotice(null);
                }}
                className={`flex-1 rounded-lg py-2 text-xs font-semibold transition-all ${
                  mode === m
                    ? 'bg-gradient-to-r from-[#8B5CF6] to-[#6366F1] text-white'
                    : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                }`}
              >
                {m === 'login' ? 'Sign In' : 'Create Account'}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label className="mb-1 block text-xs font-medium text-[#CBD5E1]">Full Name</label>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Rivera"
                  className="w-full rounded-xl border border-[#263247] bg-[#182131] px-3.5 py-2.5 text-sm text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
                />
              </div>
            )}
            <div>
              <label className="mb-1 block text-xs font-medium text-[#CBD5E1]">Email Address</label>
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="sre@company.com"
                className="w-full rounded-xl border border-[#263247] bg-[#182131] px-3.5 py-2.5 text-sm text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#CBD5E1]">Password</label>
              <input
                required
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="w-full rounded-xl border border-[#263247] bg-[#182131] px-3.5 py-2.5 text-sm text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
              />
            </div>

            {error && (
              <div className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-xs text-[#FCA5A5]">
                {error}
              </div>
            )}
            {notice && (
              <div className="rounded-xl border border-[#10B981]/40 bg-[#10B981]/10 px-3 py-2 text-xs text-[#6EE7B7]">
                {notice}
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#8B5CF6] to-[#6366F1] py-2.5 text-sm font-semibold text-white transition hover:opacity-95 disabled:opacity-60"
            >
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              {mode === 'login' ? 'Sign In' : 'Create Account'}
            </button>
          </form>
          <p className="mt-5 text-center text-[11px] text-[#94A3B8]">
            Secured with Argon2id hashing · Brute-force protection enabled
          </p>
        </motion.div>
      </div>
    </div>
  );
}
