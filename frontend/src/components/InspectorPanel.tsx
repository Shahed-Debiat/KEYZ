/**
 * Inspector Panel — n8n-style right slide-over
 */
import React, { useState, useEffect, useRef } from "react";
import { useWorkflowStore } from "../store/workflowStore";
import { useExecutionStore } from "../store/executionStore";
import "./InspectorPanel.css";

type Tab = "config" | "context" | "output";

export const InspectorPanel: React.FC<{ onSave?: (nodeId: string, updates: any) => void; onDelete?: (nodeId: string) => void }> = ({ onSave, onDelete }) => {
  const selectedNodeId = useExecutionStore((s) => s.selectedNodeId);
  const setSelectedNode = useExecutionStore((s) => s.setSelectedNode);
  const execution = useExecutionStore((s) => s.execution);
  const workflow = useWorkflowStore((s) => s.workflow);
  const [tab, setTab] = useState<Tab>("config");

  const node = workflow?.nodes?.find((n) => n.id === selectedNodeId);
  const nodeExec = selectedNodeId ? execution?.nodes[selectedNodeId] : null;

  if (!selectedNodeId || !node) {
    return (
      <div className="inspector closed">
        <div className="inspector-empty">
          <div className="inspector-empty-icon">◈</div>
          <div>Select a node to inspect</div>
        </div>
      </div>
    );
  }

  const status = nodeExec?.status ?? "IDLE";

  return (
    <div className="inspector open">
      {/* Header */}
      <div className="inspector-header">
        <div className="inspector-title">
          <span className="inspector-node-name">{node.name}</span>
          <span className={`inspector-badge status-${status.toLowerCase()}`}>{status}</span>
        </div>
        <button className="inspector-close" onClick={() => setSelectedNode(null)} title="Close">✕</button>
      </div>

      {/* Tabs */}
      <div className="inspector-tabs">
        {(["config", "context", "output"] as Tab[]).map((t) => (
          <button key={t} className={`itab ${tab === t ? "active" : ""}`} onClick={() => setTab(t)}>
            {t === "config" ? "Config" : t === "context" ? "Context" : "Output"}
          </button>
        ))}
      </div>

      {/* Content */}
      <div className="inspector-body">
        {tab === "config" && <ConfigTab node={node} onSave={onSave} onDelete={onDelete} selectedNodeId={selectedNodeId} />}
        {tab === "context" && <ContextTab resolvedInput={nodeExec?.resolved_input} initialInput={execution?.input_payload} node={node} />}
        {tab === "output" && <OutputTab exec={nodeExec} />}
      </div>
    </div>
  );
};

/* ── Config tab ─────────────────────────────────────────────────── */
const ConfigTab: React.FC<{ node: any; onSave?: (id: string, u: any) => void; onDelete?: (id: string) => void; selectedNodeId?: string | null }> = ({ node, onSave, onDelete, selectedNodeId }) => {
  const [prompt, setPrompt] = useState(node.prompt_template ?? "");
  const [model, setModel] = useState(node.model ?? "gpt-4o");
  const [temp, setTemp] = useState(node.temperature ?? 70);
  const [retries, setRetries] = useState(node.max_retries ?? 3);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    setPrompt(node.prompt_template ?? "");
    setModel(node.model ?? "gpt-4o");
    setTemp(node.temperature ?? 70);
    setRetries(node.max_retries ?? 3);
    setDirty(false);
  }, [node.id]);

  const save = () => {
    onSave?.(node.id, {
      name: node.name, prompt_template: prompt, model, temperature: temp,
      max_retries: retries, retry_delay: node.retry_delay,
      input_variables: node.input_variables, output_schema: node.output_schema,
      position_x: node.position?.x ?? 0, position_y: node.position?.y ?? 0,
    });
    setDirty(false);
  };

  return (
    <div className="tab-content">
      <Field label="Prompt Template">
        <textarea
          className="ifield itextarea"
          value={prompt}
          onChange={(e) => { setPrompt(e.target.value); setDirty(true); }}
        />
      </Field>

      <Field label="Input Variables">
        <div className="var-list">
          {node.input_variables?.length > 0
            ? node.input_variables.map((v: string, i: number) => <code key={i} className="var-chip">{v}</code>)
            : <span className="empty-text">None</span>}
        </div>
      </Field>

      <Field label="Output Schema">
        {node.output_schema
          ? <pre className="icode">{JSON.stringify(node.output_schema, null, 2)}</pre>
          : <span className="empty-text">No schema defined</span>}
      </Field>

      <div className="field-row">
        <Field label="Model">
          <input className="ifield" value={model} onChange={(e) => { setModel(e.target.value); setDirty(true); }} />
        </Field>
        <Field label="Temperature">
          <input className="ifield" type="number" min={0} max={100} value={temp} onChange={(e) => { setTemp(Number(e.target.value)); setDirty(true); }} />
        </Field>
      </div>

      <Field label="Max Retries">
        <input className="ifield" type="number" min={0} max={10} value={retries} onChange={(e) => { setRetries(Number(e.target.value)); setDirty(true); }} />
      </Field>

      {dirty && (
        <button className="save-btn" onClick={save}>Save Changes</button>
      )}

      <div className="inspector-danger-zone">
        <button
          className="delete-node-btn"
          onClick={() => selectedNodeId && onDelete?.(selectedNodeId)}
        >
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <polyline points="3 6 5 6 21 6" />
            <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
            <path d="M10 11v6M14 11v6" />
            <path d="M9 6V4h6v2" />
          </svg>
          Delete node
        </button>
      </div>
    </div>
  );
};

/* ── Context tab ──────────────────────────────────────────────── */
const ContextTab: React.FC<{ node: any; resolvedInput?: Record<string, any>; initialInput?: Record<string, any> }> = ({ node, resolvedInput, initialInput }) => (
  <div className="tab-content">
    <Field label="Resolved Input">
      {resolvedInput
        ? <pre className="icode">{JSON.stringify(resolvedInput, null, 2)}</pre>
        : <span className="empty-text">Not yet resolved — run the workflow first</span>}
    </Field>
    <Field label="Workflow Input">
      {initialInput
        ? <pre className="icode">{JSON.stringify(initialInput, null, 2)}</pre>
        : <span className="empty-text">No input provided</span>}
    </Field>
  </div>
);

/* ── Output tab ──────────────────────────────────────────────── */
const OutputTab: React.FC<{ exec: any }> = ({ exec }) => {
  const logRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [exec?.logs]);

  if (!exec) return (
    <div className="tab-content">
      <span className="empty-text">No execution data yet</span>
    </div>
  );

  return (
    <div className="tab-content">
      {exec.errors?.length > 0 && (
        <Field label="Validation Errors">
          <div className="error-list">
            {exec.errors.map((err: any, i: number) => (
              <div key={i} className="error-item">
                <span className="error-msg">{err.message ?? JSON.stringify(err)}</span>
                {err.path && <span className="error-path">@ {err.path}</span>}
              </div>
            ))}
          </div>
        </Field>
      )}

      <Field label="Live Stream">
        <div className="log-box" ref={logRef}>
          {exec.logs?.length > 0
            ? exec.logs.map((line: string, i: number) => <div key={i} className="log-line">{line}</div>)
            : <span className="empty-text">No output yet</span>}
        </div>
      </Field>

      {exec.raw_output && (
        <Field label="Raw Output">
          <pre className="icode">{exec.raw_output}</pre>
        </Field>
      )}

      {exec.structured_output && (
        <Field label="Structured Output">
          <pre className="icode">{JSON.stringify(exec.structured_output, null, 2)}</pre>
        </Field>
      )}
    </div>
  );
};

/* ── Helpers ──────────────────────────────────────────────────── */
const Field: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div className="ifield-group">
    <div className="ifield-label">{label}</div>
    {children}
  </div>
);
