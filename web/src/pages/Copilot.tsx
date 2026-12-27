import { useEffect, useState } from 'react';
import { Send, Trash2 } from 'lucide-react';
import { api } from '../services/api';
import type { IncidentReport } from '../types/api';
import { AIOrb, AnimatedCard, AnimatedPage, PageHeader } from '../components/motion';

interface ChatMsg {
  role: 'user' | 'assistant';
  text: string;
}

const SUGGESTIONS = [
  'What is the root cause of this incident?',
  'What evidence is missing or conflicting?',
  'What are the recommended next steps?',
];

export function Copilot() {
  const [incidents, setIncidents] = useState<IncidentReport[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [input, setInput] = useState('');
  const [orbState, setOrbState] = useState<'idle' | 'listening' | 'processing' | 'completed'>('idle');
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: 'assistant',
      text: 'Select an incident context and ask about its root cause, supporting evidence, missing observability gaps, or recommended read-only checks. I only answer from real persisted backend data.',
    },
  ]);

  useEffect(() => {
    api
      .incidents()
      .then((list) => {
        setIncidents(list);
        if (list[0]) setSelectedId(list[0].incident_id);
      })
      .catch(() => {});
  }, []);

  const answerFromContext = (question: string) => {
    const inc = incidents.find((i) => i.incident_id === selectedId);
    if (!inc) {
      return 'No incident data is currently available in the database. Run an investigation first to inspect evidence-backed answers.';
    }
    const q = question.toLowerCase();
    if (q.includes('missing') || q.includes('conflict')) {
      const missing = inc.missing_evidence.length ? inc.missing_evidence.map((m) => `• ${m}`).join('\n') : '• None recorded.';
      const conflicts = inc.conflicting_signals.length ? inc.conflicting_signals.map((c) => `• ${c}`).join('\n') : '• None recorded.';
      return `Incident ${inc.incident_id} (${inc.data_source})\n\nMissing evidence:\n${missing}\n\nConflicting signals:\n${conflicts}`;
    }
    if (q.includes('recommend') || q.includes('next step') || q.includes('fix')) {
      const recs = inc.recommendations.length ? inc.recommendations.map((r) => `• ${r}`).join('\n') : '• Conduct manual telemetry review.';
      return `Advisory recommendations for ${inc.incident_id} (NOT EXECUTED — human approval required):\n\n${recs}`;
    }
    return `Incident ${inc.incident_id} [${inc.severity} · ${inc.data_source}]\nRoot cause: ${inc.probable_root_cause}\nConfidence: ${inc.confidence_score}/100\n\n${inc.detailed_explanation}`;
  };

  const send = (text?: string) => {
    const q = (text ?? input).trim();
    if (!q) return;
    setOrbState('processing');
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setInput('');
    const reply = answerFromContext(q);
    setMessages((prev) => [...prev, { role: 'assistant', text: reply }]);
    setOrbState('completed');
  };

  return (
    <AnimatedPage>
      <PageHeader
        title="RootCause Copilot"
        subtitle="Evidence-grounded incident Q&A backed exclusively by persisted backend reports"
        actions={<AIOrb state={orbState} />}
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-4">
        <AnimatedCard className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[#CBD5E1]">Incident Context</label>
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="w-full rounded-xl border border-[#263247] bg-[#0B0F19] px-3 py-2 text-xs text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
            >
              {incidents.length === 0 && <option value="">No incidents loaded</option>}
              {incidents.map((i) => (
                <option key={i.incident_id} value={i.incident_id}>
                  {i.incident_id} ({i.severity})
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-2">
            <div className="text-xs font-semibold text-[#94A3B8]">Suggested Questions</div>
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                onClick={() => send(s)}
                className="w-full rounded-xl border border-[#263247] bg-[#182131] px-3 py-2 text-left text-xs text-[#CBD5E1] hover:border-[#8B5CF6]/50"
              >
                {s}
              </button>
            ))}
          </div>
          <button
            onClick={() => setMessages(messages.slice(0, 1))}
            className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-[#263247] px-3 py-2 text-xs text-[#94A3B8] hover:text-[#EF4444]"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear conversation
          </button>
        </AnimatedCard>

        <AnimatedCard className="flex h-[520px] flex-col lg:col-span-3">
          <div className="flex-1 space-y-3 overflow-y-auto pr-1">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  m.role === 'user'
                    ? 'ml-auto bg-gradient-to-r from-[#8B5CF6] to-[#6366F1] text-white'
                    : 'border border-[#263247] bg-[#0B0F19] text-[#CBD5E1]'
                }`}
              >
                {m.text}
              </div>
            ))}
          </div>
          <div className="mt-4 flex gap-2 border-t border-[#263247] pt-3">
            <input
              value={input}
              onFocus={() => setOrbState('listening')}
              onBlur={() => setOrbState('idle')}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && send()}
              placeholder="Ask about root cause, evidence, or recommendations…"
              className="flex-1 rounded-xl border border-[#263247] bg-[#0B0F19] px-3.5 py-2.5 text-sm text-[#F8FAFC] outline-none focus:border-[#8B5CF6]"
            />
            <button
              onClick={() => send()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#8B5CF6] to-[#06B6D4] px-4 py-2 text-sm font-semibold text-white"
            >
              <Send className="h-4 w-4" /> Send
            </button>
          </div>
        </AnimatedCard>
      </div>
    </AnimatedPage>
  );
}
