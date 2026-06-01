/**
 * Main Application Component — n8n-style layout
 */
import React, { useEffect, useState, useRef } from "react";
import { GraphCanvas } from "./components/GraphCanvas";
import { InspectorPanel } from "./components/InspectorPanel";
import { useWorkflowStore } from "./store/workflowStore";
import { useExecutionStore } from "./store/executionStore";
import { apiClient } from "./api/client";
import { WebSocketManager } from "./api/websocket";
import "./App.css";

export const App: React.FC = () => {
  const workflow = useWorkflowStore((s) => s.workflow);
  const setWorkflow = useWorkflowStore((s) => s.setWorkflow);
  const execution = useExecutionStore((s) => s.execution);
  const resetExecution = useExecutionStore((s) => s.resetExecution);
  const initializeExecution = useExecutionStore((s) => s.initializeExecution);
  const handleNodeStatusUpdate = useExecutionStore((s) => s.handleNodeStatusUpdate);
  const handleOutputChunk = useExecutionStore((s) => s.handleOutputChunk);
  const handleValidationError = useExecutionStore((s) => s.handleValidationError);
  const handleRunComplete = useExecutionStore((s) => s.handleRunComplete);
  const selectedNodeId = useExecutionStore((s) => s.selectedNodeId);
  const setSelectedNode = useExecutionStore((s) => s.setSelectedNode);

  const [wsManager, setWsManager] = useState<WebSocketManager | null>(null);
  const [workflowList, setWorkflowList] = useState<any[]>([]);
  const [creating, setCreating] = useState(false);
  const [newWfName, setNewWfName] = useState("");
  const [generating, setGenerating] = useState(false);
  const [generateDesc, setGenerateDesc] = useState("");
  const [generateError, setGenerateError] = useState("");
  const [generateLoading, setGenerateLoading] = useState(false);
  const [inputText, setInputText] = useState("AI is transforming the world of software development");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [lightMode, setLightMode] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(220);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const renameInputRef = useRef<HTMLInputElement>(null);
  const [inspectorWidth, setInspectorWidth] = useState(360);
  const createInputRef = useRef<HTMLInputElement>(null);
  const generateRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const startSidebarResize = (e: React.MouseEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startW = sidebarWidth;
    const onMove = (ev: MouseEvent) => setSidebarWidth(Math.max(160, Math.min(520, startW + ev.clientX - startX)));
    const onUp = () => { window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const startInspectorResize = (e: React.MouseEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startW = inspectorWidth;
    const onMove = (ev: MouseEvent) => setInspectorWidth(Math.max(260, Math.min(640, startW - (ev.clientX - startX))));
    const onUp = () => { window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  useEffect(() => { loadWorkflows(); }, []);

  useEffect(() => {
    if (creating && createInputRef.current) createInputRef.current.focus();
  }, [creating]);

  useEffect(() => {
    if (generating && generateRef.current) generateRef.current.focus();
  }, [generating]);

  useEffect(() => {
    if (!execution) return;
    const manager = new WebSocketManager(execution.workflow_id);
    manager.connect().then(() => {
      manager.subscribe((event: any) => {
        switch (event.type) {
          case "node_status_update": handleNodeStatusUpdate(event); break;
          case "output_chunk": handleOutputChunk(event); break;
          case "validation_error": handleValidationError(event); break;
          case "run_complete": handleRunComplete(event); break;
        }
      });
      setWsManager(manager);
    }).catch((e) => console.error("WebSocket connection failed:", e));
    return () => { manager.disconnect(); setWsManager(null); };
  }, [execution?.execution_id]);

  const loadWorkflows = async () => {
    try { setWorkflowList(await apiClient.listWorkflows()); }
    catch (e) { console.error("Failed to load workflows:", e); }
  };

  const loadWorkflow = async (workflowId: string) => {
    if (!workflowId) { setWorkflow(null); setSelectedNode(null); return; }
    setSelectedNode(null); // clear inspector before loading new workflow
    try { setWorkflow(await apiClient.getWorkflow(workflowId)); }
    catch (e) { console.error("Failed to load workflow:", e); }
  };

  const createWorkflow = async () => {
    if (!newWfName.trim()) return;
    try {
      const wf = await apiClient.createWorkflow(newWfName.trim(), "");
      setNewWfName(""); setCreating(false);
      await loadWorkflows();
      setWorkflow(await apiClient.getWorkflow(wf.id));
    } catch (e) { console.error("Failed to create workflow:", e); }
  };

  const deleteWorkflow = async (workflowId: string) => {
    try {
      await apiClient.deleteWorkflow(workflowId);
      if (workflow?.id === workflowId) setWorkflow(null);
      await loadWorkflows();
    } catch (e) { console.error("Failed to delete workflow:", e); }
  };

  const addNode = async () => {
    if (!workflow) return;
    try {
      const node = await apiClient.createNode(workflow.id, {
        name: "New Node",
        prompt_template: "",
        input_variables: [],
        output_schema: null,
        position_x: Math.round(200 + Math.random() * 200),
        position_y: Math.round(200 + Math.random() * 100),
      });
      useWorkflowStore.getState().addNode(node);
      setSelectedNode(node.id);
    } catch (e) { console.error("Failed to add node:", e); }
  };

  const aiGenerateWorkflow = async () => {
    if (!generateDesc.trim()) return;
    setGenerateLoading(true);
    setGenerateError("");
    try {
      const wf = await apiClient.generateWorkflow(generateDesc.trim());
      setGenerateDesc("");
      setGenerating(false);
      await loadWorkflows();
      setWorkflow(wf);
    } catch (e: any) {
      const msg = e?.response?.data?.detail ?? e?.message ?? "Generation failed";
      setGenerateError(msg);
    } finally {
      setGenerateLoading(false);
    }
  };

  const addEdgeBetween = async (fromId: string, toId: string) => {
    if (!workflow) return;
    try {
      const edge = await apiClient.createEdge(workflow.id, { from_node_id: fromId, to_node_id: toId });
      useWorkflowStore.getState().addEdge(edge);
    } catch (e) { console.error("Failed to add edge:", e); }
  };

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setInputText(text);
  };

  const startExecution = async () => {
    if (!workflow) return;
    try {
      const run = await apiClient.startExecution(workflow.id, { text: inputText });
      initializeExecution(workflow.id, run.id, { text: inputText });
    } catch (e) { console.error("Failed to start execution:", e); }
  };

  const saveNode = async (nodeId: string, updates: any) => {
    if (!workflow) return;
    try {
      await apiClient.updateNode(workflow.id, nodeId, updates);
      useWorkflowStore.getState().updateNode(nodeId, updates);
    } catch (e) { console.error("Failed to save node:", e); }
  };

  const handleNodeDrag = async (nodeId: string, x: number, y: number) => {
    if (!workflow) return;
    const node = workflow.nodes?.find((n) => n.id === nodeId);
    if (!node) return;
    try {
      await apiClient.updateNode(workflow.id, nodeId, {
        name: node.name, prompt_template: node.prompt_template,
        input_variables: node.input_variables, output_schema: node.output_schema,
        model: node.model, temperature: node.temperature, max_tokens: node.max_tokens,
        max_retries: node.max_retries, retry_delay: node.retry_delay,
        position_x: Math.round(x), position_y: Math.round(y),
      });
      useWorkflowStore.getState().updateNode(nodeId, { position: { x: Math.round(x), y: Math.round(y) } });
    } catch (e) { console.error("Failed to save node position:", e); }
  };

  const resetAll = () => {
    fetch("http://localhost:8000/api/reset", { method: "POST" }).catch(() => {});
    wsManager?.disconnect(); setWsManager(null); resetExecution();
  };

  const deleteNode = async (nodeId: string) => {
    if (!workflow) return;
    // Optimistic: remove from UI immediately, rollback if API fails
    setSelectedNode(null);
    useWorkflowStore.getState().removeNode(nodeId);
    try {
      await apiClient.deleteNode(workflow.id, nodeId);
    } catch (e) {
      console.error("Failed to delete node:", e);
      setWorkflow(await apiClient.getWorkflow(workflow.id)); // rollback
    }
  };

  const renameWorkflow = async (workflowId: string) => {
    const name = renameValue.trim();
    setRenamingId(null);
    if (!name) return;
    try {
      await apiClient.updateWorkflow(workflowId, name);
      await loadWorkflows();
      if (workflow?.id === workflowId) setWorkflow({ ...workflow!, name });
    } catch (e) { console.error("Failed to rename workflow:", e); }
  };

  const deleteEdge = async (edgeId: string) => {
    if (!workflow) return;
    useWorkflowStore.getState().removeEdge(edgeId);
    try {
      await apiClient.deleteEdge(workflow.id, edgeId);
    } catch (e) {
      console.error("Failed to delete edge:", e);
      setWorkflow(await apiClient.getWorkflow(workflow.id)); // rollback
    }
  };

  // Delete/Backspace key deletes the selected node (when not typing in an input)
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key !== "Delete" && e.key !== "Backspace") return;
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (selectedNodeId) deleteNode(selectedNodeId);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [selectedNodeId, workflow]);

  const isConnected = wsManager?.isConnected() ?? false;

  return (
    <div className="app">
      {/* Left Sidebar */}
      <aside
        className={`sidebar ${sidebarOpen ? "open" : "collapsed"}`}
        style={sidebarOpen ? { width: sidebarWidth } : undefined}
      >
        <div className="sidebar-logo" onClick={() => setSidebarOpen(!sidebarOpen)}>
          <span className="logo-icon">⚙</span>
          {sidebarOpen && <span className="logo-text">KEYZ</span>}
        </div>

        {sidebarOpen && (
          <>
            <div className="sidebar-section">
              <div className="sidebar-section-label">Workflows</div>

              {creating ? (
                <div className="sidebar-create">
                  <input
                    ref={createInputRef}
                    className="sidebar-input"
                    placeholder="Workflow name..."
                    value={newWfName}
                    onChange={(e) => setNewWfName(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter") createWorkflow(); if (e.key === "Escape") setCreating(false); }}
                  />
                  <div className="sidebar-create-actions">
                    <button className="sidebar-btn primary" onClick={createWorkflow}>Create</button>
                    <button className="sidebar-btn" onClick={() => setCreating(false)}>Cancel</button>
                  </div>
                </div>
              ) : generating ? (
                <div className="sidebar-create">
                  <textarea
                    ref={generateRef}
                    className="sidebar-input sidebar-generate-textarea"
                    placeholder={"Describe your workflow…\ne.g. \"Extract claims from a research article, identify conflicts, then write a final summary\""}
                    value={generateDesc}
                    onChange={(e) => setGenerateDesc(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Escape") { setGenerating(false); setGenerateError(""); } }}
                    rows={4}
                  />
                  {generateError && <div className="sidebar-generate-error">{generateError}</div>}
                  <div className="sidebar-create-actions">
                    <button
                      className="sidebar-btn primary"
                      onClick={aiGenerateWorkflow}
                      disabled={generateLoading || !generateDesc.trim()}
                    >
                      {generateLoading ? <><span className="exec-spinner" /> Generating…</> : "✦ Generate"}
                    </button>
                    <button className="sidebar-btn" onClick={() => { setGenerating(false); setGenerateError(""); }}>Cancel</button>
                  </div>
                </div>
              ) : (
                <div className="sidebar-new-row">
                  <button className="sidebar-new-btn" onClick={() => setCreating(true)}>
                    <span>+</span> New Workflow
                  </button>
                  <button className="sidebar-ai-btn" title="Generate workflow with AI" onClick={() => setGenerating(true)}>
                    ✦ AI
                  </button>
                </div>
              )}

              <div className="workflow-list">
                {workflowList.map((w) => (
                  <div
                    key={w.id}
                    className={`workflow-item ${workflow?.id === w.id ? "active" : ""}`}
                    onClick={() => { if (renamingId !== w.id) loadWorkflow(w.id); }}
                  >
                    <span className="workflow-item-icon">◈</span>
                    {renamingId === w.id ? (
                      <input
                        ref={renameInputRef}
                        className="workflow-rename-input"
                        value={renameValue}
                        onChange={(e) => setRenameValue(e.target.value)}
                        onBlur={() => renameWorkflow(w.id)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") { e.preventDefault(); renameWorkflow(w.id); }
                          if (e.key === "Escape") { setRenamingId(null); }
                        }}
                        onClick={(e) => e.stopPropagation()}
                        autoFocus
                      />
                    ) : (
                      <span
                        className="workflow-item-name"
                        title="Double-click to rename"
                        onDoubleClick={(e) => {
                          e.stopPropagation();
                          setRenamingId(w.id);
                          setRenameValue(w.name);
                        }}
                      >{w.name}</span>
                    )}
                    <button
                      className="workflow-item-delete"
                      title="Delete workflow"
                      onClick={(e) => { e.stopPropagation(); deleteWorkflow(w.id); }}
                    >
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                        <polyline points="3 6 5 6 21 6" />
                        <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                        <path d="M9 6V4h6v2" />
                      </svg>
                    </button>
                  </div>
                ))}
                {workflowList.length === 0 && (
                  <div className="workflow-empty">No workflows yet</div>
                )}
              </div>
            </div>

            <div className="sidebar-footer">
              <div className={`ws-status ${isConnected ? "connected" : ""}`}>
                <span className="ws-dot" />
                {isConnected ? "Live" : "Offline"}
              </div>
            </div>
          </>
        )}
        {/* Resize handle */}
        {sidebarOpen && <div className="panel-resizer panel-resizer-right" onMouseDown={startSidebarResize} />}
      </aside>

      {/* Main canvas area */}
      <div className="canvas-area">
        {/* Floating top toolbar */}
        {workflow && (
          <div className="floating-toolbar">
            <div className="toolbar-left">
              <span className="workflow-title">{workflow.name}</span>
              <button className="tool-btn" onClick={addNode} title="Add Node">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
                Add Node
              </button>
              <button className="tool-btn" onClick={loadWorkflows} title="Refresh">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-4.51"/></svg>
              </button>
              <button
                className={`tool-btn ${lightMode ? "active" : ""}`}
                onClick={() => setLightMode((l) => !l)}
                title={lightMode ? "Switch to dark canvas" : "Switch to light canvas"}
              >
                {lightMode ? (
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
                ) : (
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="4"/><line x1="12" y1="2" x2="12" y2="6"/><line x1="12" y1="18" x2="12" y2="22"/><line x1="4.22" y1="4.22" x2="7.05" y2="7.05"/><line x1="16.95" y1="16.95" x2="19.78" y2="19.78"/><line x1="2" y1="12" x2="6" y2="12"/><line x1="18" y1="12" x2="22" y2="12"/><line x1="4.22" y1="19.78" x2="7.05" y2="16.95"/><line x1="16.95" y1="7.05" x2="19.78" y2="4.22"/></svg>
                )}
              </button>
            </div>
            <div className="toolbar-right">
              {execution && (
                <button className="tool-btn danger" onClick={resetAll}>Reset</button>
              )}
              <button
                className={`exec-btn ${execution?.status === "RUNNING" ? "running" : execution?.status === "SUCCESS" ? "success" : execution?.status === "FAILED" ? "failed" : ""}`}
                onClick={execution?.status === "SUCCESS" || execution?.status === "FAILED" ? resetAll : startExecution}
                disabled={!workflow || execution?.status === "RUNNING"}
                title={execution?.status === "SUCCESS" || execution?.status === "FAILED" ? "Click to reset and run again" : ""}
              >
                {execution?.status === "RUNNING" ? (
                  <><span className="exec-spinner" /> Executing...</>
                ) : execution?.status === "SUCCESS" ? (
                  <>&#10003; Done — click to reset</>
                ) : execution?.status === "FAILED" ? (
                  <>&#10007; Failed — click to reset</>
                ) : (
                  <><svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg> Execute</>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Canvas */}
        <GraphCanvas
          onAddEdge={addEdgeBetween}
          onDeleteEdge={deleteEdge}
          isExecuting={!!execution}
          onDragEnd={handleNodeDrag}
          onDeleteNode={deleteNode}
          lightMode={lightMode}
        />

        {/* Empty state */}
        {!workflow && (
          <div className="canvas-empty">
            <div className="canvas-empty-icon">⚙</div>
            <div className="canvas-empty-title">No workflow selected</div>
            <div className="canvas-empty-sub">Create or select a workflow from the sidebar to get started</div>
          </div>
        )}
      </div>

      {/* Right inspector */}
      <InspectorPanel onSave={saveNode} onDelete={deleteNode} width={inspectorWidth} onResizeStart={startInspectorResize} />
    </div>
  );
};

export default App;
