import { useMemo } from 'react';
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { AlertTriangle, CheckCircle2, Clock, Loader2, ShieldAlert } from 'lucide-react';
import type { AgentExecutionRecord } from '../types/api';

const AGENT_PIPELINE = [
  { id: 'monitoring', name: 'Monitoring Agent', x: 40, y: 120 },
  { id: 'anomaly', name: 'Anomaly Detection Agent', x: 290, y: 120 },
  { id: 'investigation', name: 'Investigation Agent', x: 540, y: 120 },
  { id: 'root_cause', name: 'Root Cause Diagnosis Agent', x: 790, y: 120 },
  { id: 'evidence', name: 'Evidence and Confidence Agent', x: 1040, y: 120 },
];

type AgentNodeData = {
  label: string;
  status: string;
  durationMs: number;
  dataSource: string;
  retryCount: number;
  hasFallback: boolean;
  onSelect: () => void;
};

function AgentNode({ data }: NodeProps<Node<AgentNodeData>>) {
  const s = data.status.toLowerCase();
  const isRunning = s === 'running';
  const isDone = s === 'completed' && !data.hasFallback;
  const isFallback = data.hasFallback || s === 'fallback' || s === 'partial';
  const isFailed = s === 'failed' || s === 'timed_out';

  const border = isFailed
    ? 'border-[#EF4444] shadow-[0_0_16px_rgba(239,68,68,0.28)]'
    : isFallback
      ? 'border-[#F59E0B] shadow-[0_0_14px_rgba(245,158,11,0.22)]'
      : isRunning
        ? 'border-[#8B5CF6] shadow-[0_0_20px_rgba(139,92,246,0.35)] rc-pulse-soft'
        : isDone
          ? 'border-[#10B981]/80'
          : 'border-[#263247] opacity-75';

  return (
    <button
      onClick={data.onSelect}
      className={`w-[210px] rounded-xl border bg-[#111827] px-3.5 py-3 text-left transition-colors hover:bg-[#182131] ${border}`}
    >
      <Handle type="target" position={Position.Left} className="!bg-[#8B5CF6]" />
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-[#F8FAFC] leading-tight">{data.label}</span>
        {isRunning && <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#A78BFA]" />}
        {isDone && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#10B981]" />}
        {isFailed && <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-[#EF4444]" />}
        {!isFailed && isFallback && <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-[#F59E0B]" />}
        {s === 'waiting' && <Clock className="h-3.5 w-3.5 shrink-0 text-[#94A3B8]" />}
      </div>
      <div className="mt-2 flex items-center justify-between text-[11px] text-[#94A3B8]">
        <span className="uppercase font-medium">{isFallback ? 'FALLBACK' : s}</span>
        <span className="tabular-nums">{data.durationMs > 0 ? `${data.durationMs.toFixed(0)} ms` : '—'}</span>
      </div>
      {(data.retryCount > 0 || data.dataSource) && (
        <div className="mt-1.5 flex items-center gap-1.5 text-[10px]">
          {data.dataSource && (
            <span className="rounded bg-[#182131] px-1.5 py-0.5 text-[#06B6D4]">{data.dataSource}</span>
          )}
          {data.retryCount > 0 && (
            <span className="rounded bg-[#F59E0B]/15 px-1.5 py-0.5 text-[#F59E0B]">
              {data.retryCount} retr{data.retryCount === 1 ? 'y' : 'ies'}
            </span>
          )}
        </div>
      )}
      <Handle type="source" position={Position.Right} className="!bg-[#06B6D4]" />
    </button>
  );
}

const nodeTypes = { agentNode: AgentNode };

export function AgentFlow({
  executions,
  running,
  onSelectAgent,
}: {
  executions: AgentExecutionRecord[];
  running: boolean;
  onSelectAgent: (rec: AgentExecutionRecord | null, agentName: string) => void;
}) {
  const { nodes, edges } = useMemo(() => {
    const byName = new Map(executions.map((e) => [e.agent_name, e]));
    const builtNodes: Node<AgentNodeData>[] = AGENT_PIPELINE.map((item) => {
      const rec = byName.get(item.name);
      const status = running && !rec ? 'running' : rec?.execution_status || 'waiting';
      const hasFallback = rec?.data_source === 'FALLBACK' || Boolean(rec?.failure_reason);
      return {
        id: item.id,
        type: 'agentNode',
        position: { x: item.x, y: item.y },
        data: {
          label: item.name,
          status,
          durationMs: rec?.duration_ms || 0,
          dataSource: rec?.data_source || '',
          retryCount: rec?.retry_count || 0,
          hasFallback,
          onSelect: () => onSelectAgent(rec || null, item.name),
        },
      };
    });

    const builtEdges: Edge[] = AGENT_PIPELINE.slice(0, -1).map((item, idx) => {
      const next = AGENT_PIPELINE[idx + 1];
      return {
        id: `${item.id}-${next.id}`,
        source: item.id,
        target: next.id,
        animated: running,
        style: {
          stroke: running ? '#8B5CF6' : '#263247',
          strokeWidth: running ? 2 : 1.5,
        },
      };
    });
    return { nodes: builtNodes, edges: builtEdges };
  }, [executions, running, onSelectAgent]);

  return (
    <div className="h-[340px] w-full overflow-hidden rounded-2xl border border-[#263247] bg-[#0B0F19]">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#263247" gap={26} size={1} />
        <Controls />
      </ReactFlow>
    </div>
  );
}
