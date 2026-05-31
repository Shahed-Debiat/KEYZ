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
  const selectedNodeId = useExecutionStore((s) => s.selectedNodeId);
  const setSelectedNode = useExecutionStore((s) => s.setSelectedNode);

  const [wsManager, setWsManager] = useState<WebSocketManager | null>(null);
  const [workflowList, setWorkflowList] = useState<any[]>([]);
  const [creating, setCreating] = useState(false);
  const [newWfName, setNewWfName] = useState("");
  const [inputText, setInputText] = useState("AI is transforming the world of software development");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const createInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => { loadWorkflows(); }, []);

  useEffect(() => {
    if (creating && createInputRef.current) createInputRef.current.focus();
  }, [creating]);

  useEffect(() => {
    if (!execution) return;
    const manager = new WebSocketManager(execution.workflow_id);
    manager.connect().then(() => {
      manager.subscribe((event) => {
        switch (event.type) {
          case "node_status_update": handleNodeStatusUpdate(event); break;
          case "output_chunk": handleOutputChunk(event); break;
          case "validation_error": handleValidationError(event); break;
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
    if (!workflowId) { setWorkflow(null); return; }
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
      await apiClient.createNode(workflow.id, {
        name: "New Node",
        prompt_template: `Process: {{input.text}}`,
        input_variables: ["input.text"],
        output_schema: { type: "object", properties: { result: { type: "string" } } },
        position_x: Math.round(200 + Math.random() * 200),
        position_y: Math.round(200 + Math.random() * 100),
      });
      setWorkflow(await apiClient.getWorkflow(workflow.id));
    } catch (e) { console.error("Failed to add node:", e); }
  };

  const addEdgeBetween = async (fromId: string, toId: string) => {
    if (!workflow) return;
    try {
      await apiClient.createEdge(workflow.id, { from_node_id: fromId, to_node_id: toId });
      setWorkflow(await apiClient.getWorkflow(workflow.id));
    } catch (e) { console.error("Failed to add edge:", e); }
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
      setWorkflow(await apiClient.getWorkflow(workflow.id));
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
    try {
      await apiClient.deleteNode(workflow.id, nodeId);
      setSelectedNode(null);
      setWorkflow(await apiClient.getWorkflow(workflow.id));
    } catch (e) { console.error("Failed to delete node:", e); }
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
      <aside className={`sidebar ${sidebarOpen ? "open" : "collapsed"}`}>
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
              ) : (
                <button className="sidebar-new-btn" onClick={() => setCreating(true)}>
                  <span>+</span> New Workflow
                </button>
              )}

              <div className="workflow-list">
                {workflowList.map((w) => (
                  <div
                    key={w.id}
                    className={`workflow-item ${workflow?.id === w.id ? "active" : ""}`}
                    onClick={() => loadWorkflow(w.id)}
                  >
                    <span className="workflow-item-icon">◈</span>
                    <span className="workflow-item-name">{w.name}</span>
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
            </div>
            <div className="toolbar-center">
              <input
                className="exec-input"
                placeholder="Input text for execution..."
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
              />
            </div>
            <div className="toolbar-right">
              {execution && (
                <button className="tool-btn danger" onClick={resetAll}>Reset</button>
              )}
              <button
                className={`exec-btn ${execution ? "running" : ""}`}
                onClick={startExecution}
                disabled={!workflow || !!execution}
              >
                {execution ? (
                  <><span className="exec-spinner" /> Executing...</>
                ) : (
                  <><svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg> Execute</>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Canvas */}
        <GraphCanvas
          onAddEdge={addEdgeBetween}
          isExecuting={!!execution}
          onDragEnd={handleNodeDrag}
          onDeleteNode={deleteNode}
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
      <InspectorPanel onSave={saveNode} onDelete={deleteNode} />
    </div>
  );
};

export default App;
