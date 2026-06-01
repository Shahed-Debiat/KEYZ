/**
 * Inspector Panel — n8n-style right slide-over
 */
import React, { useState, useEffect, useRef } from "react";
import { useWorkflowStore } from "../store/workflowStore";
import { useExecutionStore } from "../store/executionStore";
import "./InspectorPanel.css";

type Tab = "input" | "output";

export const InspectorPanel: React.FC<{
  onSave?: (nodeId: string, updates: any) => void;
  onDelete?: (nodeId: string) => void;
  width?: number;
  onResizeStart?: (e: React.MouseEvent) => void;
}> = ({ onSave, onDelete, width, onResizeStart }) => {
  const selectedNodeId = useExecutionStore((s) => s.selectedNodeId);
  const setSelectedNode = useExecutionStore((s) => s.setSelectedNode);
  const execution = useExecutionStore((s) => s.execution);
  const workflow = useWorkflowStore((s) => s.workflow);
  const [tab, setTab] = useState<Tab>("input");

  const node = workflow?.nodes?.find((n) => n.id === selectedNodeId);
  const nodeExec = selectedNodeId ? execution?.nodes[selectedNodeId] : null;

  if (!selectedNodeId || !node) {
    return (
      <div className="inspector closed" style={width ? { width } : undefined}>
        {onResizeStart && <div className="panel-resizer panel-resizer-left" onMouseDown={onResizeStart} />}
        <div className="inspector-empty">
          <div className="inspector-empty-icon">◈</div>
          <div>Select a node to inspect</div>
        </div>
      </div>
    );
  }

  const status = nodeExec?.status ?? "IDLE";

  return (
    <div className="inspector open" style={width ? { width } : undefined}>
      {onResizeStart && <div className="panel-resizer panel-resizer-left" onMouseDown={onResizeStart} />}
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
        {(["input", "output"] as Tab[]).map((t) => (
          <button key={t} className={`itab ${tab === t ? "active" : ""}`} onClick={() => setTab(t)}>
            {t === "input" ? "Input" : "Output"}
          </button>
        ))}
      </div>

      {/* Content */}
      <div className="inspector-body">
        {tab === "input" && <ConfigTab key={node.id} node={node} onSave={onSave} onDelete={onDelete} selectedNodeId={selectedNodeId} />}
        {tab === "output" && <OutputTab key={node.id} exec={nodeExec} />}
      </div>
    </div>
  );
};

const MODEL_OPTIONS = [
  // — OpenAI —
  { value: "gpt-4o",                           label: "GPT-4o (OpenAI)" },
  { value: "gpt-4o-mini",                      label: "GPT-4o Mini (OpenAI) · cheap" },
  { value: "gpt-4",                            label: "GPT-4 (OpenAI)" },
  // — DeepSeek —
  { value: "deepseek/deepseek-chat",           label: "DeepSeek V3 · cheap" },
  { value: "deepseek/deepseek-r1-0528",        label: "DeepSeek R1 0528 · cheap" },
  { value: "deepseek/deepseek-r1",             label: "DeepSeek R1" },
  // — Meta Llama —
  { value: "meta-llama/llama-3.3-70b-instruct",label: "Llama 3.3 70B" },
  { value: "meta-llama/llama-3.1-8b-instruct", label: "Llama 3.1 8B · very cheap" },
  // — Mistral —
  { value: "mistralai/mistral-7b-instruct",    label: "Mistral 7B · very cheap" },
  { value: "mistralai/mistral-small",          label: "Mistral Small" },
  // — Google —
  { value: "google/gemini-2.0-flash-001",      label: "Gemini 2.0 Flash · cheap" },
  { value: "google/gemma-2-9b-it",             label: "Gemma 2 9B · free" },
  // — Anthropic —
  { value: "anthropic/claude-3.5-sonnet",      label: "Claude 3.5 Sonnet" },
  { value: "anthropic/claude-3-haiku",         label: "Claude 3 Haiku · cheap" },
];

/* ── Config tab ─────────────────────────────────────────────────── */
const ConfigTab: React.FC<{ node: any; onSave?: (id: string, u: any) => void; onDelete?: (id: string) => void; selectedNodeId?: string | null }> = ({ node, onSave, onDelete, selectedNodeId }) => {
  const [name, setName] = useState(node.name ?? "");
  const [prompt, setPrompt] = useState(node.prompt_template ?? "");
  const [model, setModel] = useState(node.model ?? "gpt-4o");
  const [temp, setTemp] = useState(node.temperature ?? 70);
  const [retries, setRetries] = useState(node.max_retries ?? 3);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    setName(node.name ?? "");
    setPrompt(node.prompt_template ?? "");
    setModel(node.model ?? "gpt-4o");
    setTemp(node.temperature ?? 70);
    setRetries(node.max_retries ?? 3);
    setDirty(false);
  }, [node.id]);

  const save = React.useCallback(() => {
    onSave?.(node.id, {
      name,
      prompt_template: prompt,
      model,
      temperature: temp,
      max_retries: retries,
      retry_delay: node.retry_delay,
      input_variables: node.input_variables,
      position_x: node.position?.x ?? 0,
      position_y: node.position?.y ?? 0,
    });
    setDirty(false);
  }, [name, prompt, model, temp, retries, node, onSave]);

  React.useEffect(() => {
    if (!dirty) return;
    const timer = window.setTimeout(() => {
      save();
    }, 650);
    return () => window.clearTimeout(timer);
  }, [dirty, save]);

  return (
    <div className="tab-content">
      <Field label="Node Name">
        <input
          className="ifield"
          value={name}
          onChange={(e) => { setName(e.target.value); setDirty(true); }}
          placeholder="Node name"
        />
      </Field>

      <Field label="Prompt Template">
        <textarea
          className="ifield itextarea"
          value={prompt}
          onChange={(e) => { setPrompt(e.target.value); setDirty(true); }}
        />
        <label className="prompt-upload-btn" title="Load text from a file">
          <input
            type="file"
            accept=".txt,.md,.csv,.json"
            style={{ display: "none" }}
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              const text = await file.text();
              setPrompt(text);
              setDirty(true);
            }}
          />
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/>
          </svg>
          Attach file
        </label>
      </Field>

      <Field label="Input Variables">
        <div className="var-list">
          {node.input_variables?.length > 0
            ? node.input_variables.map((v: string, i: number) => <code key={i} className="var-chip">{v}</code>)
            : <span className="empty-text">None</span>}
        </div>
      </Field>


      <div className="field-row">
        <Field label="Model">
          <select
            className="ifield iselect"
            value={MODEL_OPTIONS.some(o => o.value === model) ? model : "__custom__"}
            onChange={(e) => { if (e.target.value !== "__custom__") { setModel(e.target.value); setDirty(true); } }}
          >
            {MODEL_OPTIONS.map(o => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
            {!MODEL_OPTIONS.some(o => o.value === model) && (
              <option value="__custom__">{model}</option>
            )}
          </select>
        </Field>
        <Field label="Temperature">
          <input className="ifield" type="number" min={0} max={100} value={temp} onChange={(e) => { setTemp(Number(e.target.value)); setDirty(true); }} />
        </Field>
      </div>

      <Field label="Max Retries">
        <input className="ifield" type="number" min={0} max={10} value={retries} onChange={(e) => { setRetries(Number(e.target.value)); setDirty(true); }} />
      </Field>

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

/* ── Output tab ──────────────────────────────────────────────── */
const OutputTab: React.FC<{ exec: any }> = ({ exec }) => {
  if (!exec || exec.status === "IDLE") return (
    <div className="tab-content">
      <span className="empty-text">Run the workflow to see the output</span>
    </div>
  );

  // Schema metadata keys — never render these as output text
  const SCHEMA_KEYS = new Set(["$schema","type","properties","required","additionalProperties",
    "minLength","maxLength","minimum","maximum","minItems","maxItems","items","enum","definitions",
    "allOf","anyOf","oneOf","not","format","description","default","examples","title"]);

  // Collect only meaningful string/number leaf values from the LLM output object,
  // skipping any keys that look like JSON Schema metadata.
  const collectAnswerLines = (val: any, depth = 0): string[] => {
    if (val === null || val === undefined) return [];
    if (typeof val === "string") return val.trim() ? [val.trim()] : [];
    if (typeof val === "number" || typeof val === "boolean") return [String(val)];
    if (Array.isArray(val)) return val.flatMap(v => collectAnswerLines(v, depth));
    if (typeof val === "object") {
      return Object.entries(val).flatMap(([k, v]) => {
        if (SCHEMA_KEYS.has(k)) return [];
        return collectAnswerLines(v, depth + 1);
      });
    }
    return [];
  };

  let answer: string | null = null;

  // 1. Try structured output (parsed JSON from schema-validated nodes)
  if (exec.structured_output && typeof exec.structured_output === "object") {
    const lines = collectAnswerLines(exec.structured_output);
    answer = lines.join("\n\n") || null;
  }

  // 2. Fall back to raw_output — plain text for schema-less nodes (songs, essays, etc.)
  if (!answer && exec.raw_output) {
    const trimmed = exec.raw_output.trim();
    // Show as-is if it's plain text; if it looks like JSON, try to extract values from it
    if (!trimmed.startsWith("{") && !trimmed.startsWith("[")) {
      answer = trimmed;
    } else {
      try {
        const parsed = JSON.parse(trimmed);
        const lines = collectAnswerLines(parsed);
        answer = lines.join("\n\n") || trimmed;
      } catch {
        answer = trimmed;
      }
    }
  }

  const isRunning = exec.status === "RUNNING" || exec.status === "RETRYING";

  return (
    <div className="tab-content">

      {/* ── Main answer ── */}
      <Field label="Answer">
        {isRunning ? (
          <div className="output-running">
            <span className="exec-spinner" style={{ width: 10, height: 10, borderWidth: 2 }} />
            Running…
          </div>
        ) : answer ? (
          <div className="output-answer">{answer}</div>
        ) : (
          <span className="empty-text">No answer yet</span>
        )}
      </Field>

      {/* ── Retry history (collapsed by default) ── */}
      {exec.validation_history?.length > 0 && (
        <details className="retry-details">
          <summary className="retry-summary">
            ⚠ Self-healed ({exec.validation_history.length} retr{exec.validation_history.length > 1 ? "ies" : "y"})
          </summary>
          <div className="retry-history" style={{ marginTop: 8 }}>
            {exec.validation_history.map((attempt: any, i: number) => (
              <div key={i} className="retry-attempt">
                <div className="retry-attempt-header">
                  <span className="retry-badge">Attempt {attempt.attempt}</span>
                  <span className="retry-fail-label">✗ Validation failed</span>
                </div>
                <div className="error-list">
                  {attempt.errors.map((err: any, j: number) => (
                    <div key={j} className="error-item">
                      <span className="error-msg">{err.message ?? JSON.stringify(err)}</span>
                      {err.path && <span className="error-path">@ {err.path}</span>}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </details>
      )}

      {/* ── Final errors ── */}
      {exec.status === "FAILED" && exec.errors?.length > 0 && (
        <Field label="Error">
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
