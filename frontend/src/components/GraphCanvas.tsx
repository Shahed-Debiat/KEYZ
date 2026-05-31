/**
 * Graph Canvas — n8n-style
 * Dark dot-grid canvas, white card nodes, bezier edges, port connectors
 */
import React, { useCallback, useMemo, useRef, useState } from "react";
import { useWorkflowStore } from "../store/workflowStore";
import { useExecutionStore } from "../store/executionStore";
import { NodeStatus } from "../types";
import "./GraphCanvas.css";

/* ── Status helpers ─────────────────────────────────────────────── */
const STATUS_COLOR: Record<NodeStatus, string> = {
  IDLE: "#3a3d48",
  QUEUED: "#7c3aed",
  RUNNING: "#3b82f6",
  SUCCESS: "#10b981",
  FAILED: "#ef4444",
  RETRYING: "#f59e0b",
};

const STATUS_LABEL: Record<NodeStatus, string> = {
  IDLE: "Idle",
  QUEUED: "Queued",
  RUNNING: "Running",
  SUCCESS: "Success",
  FAILED: "Failed",
  RETRYING: "Retrying",
};

const STATUS_ICON: Record<NodeStatus, string> = {
  IDLE: "◯",
  QUEUED: "◷",
  RUNNING: "↻",
  SUCCESS: "✓",
  FAILED: "✕",
  RETRYING: "↺",
};

/* ── Node Card ──────────────────────────────────────────────────── */
interface CanvasNodeProps {
  id: string;
  name: string;
  position: { x: number; y: number };
  status: NodeStatus;
  isSelected: boolean;
  onSelect: (id: string) => void;
  onDelete?: (id: string) => void;
  onDragEnd?: (id: string, x: number, y: number) => void;
  onDragMove?: (id: string, x: number, y: number) => void;
  onPortMouseDown?: (e: React.MouseEvent, nodeId: string, port: "output") => void;
  onPortMouseUp?: (e: React.MouseEvent, nodeId: string, port: "input") => void;
}

const NODE_W = 180;
const NODE_H = 72;

export const CanvasNode: React.FC<CanvasNodeProps> = ({
  id, name, position, status, isSelected, onSelect, onDelete, onDragEnd, onDragMove,
  onPortMouseDown, onPortMouseUp,
}) => {
  const dragRef = useRef<{ sx: number; sy: number; ox: number; oy: number } | null>(null);
  const [localPos, setLocalPos] = useState(position);
  const [hovered, setHovered] = useState(false);

  React.useEffect(() => { setLocalPos(position); }, [position.x, position.y]);

  const color = STATUS_COLOR[status];
  const isActive = status === "RUNNING" || status === "RETRYING";
  const showActions = hovered || isSelected;

  const handleMouseDown = (e: React.MouseEvent) => {
    if ((e.target as HTMLElement).classList.contains("port")) return;
    e.preventDefault(); e.stopPropagation();
    dragRef.current = { sx: e.clientX, sy: e.clientY, ox: localPos.x, oy: localPos.y };
    const onMove = (ev: MouseEvent) => {
      if (!dragRef.current) return;
      const nx = dragRef.current.ox + ev.clientX - dragRef.current.sx;
      const ny = dragRef.current.oy + ev.clientY - dragRef.current.sy;
      setLocalPos({ x: nx, y: ny });
      onDragMove?.(id, nx, ny);
    };
    const onUp = (ev: MouseEvent) => {
      if (!dragRef.current) return;
      const nx = dragRef.current.ox + ev.clientX - dragRef.current.sx;
      const ny = dragRef.current.oy + ev.clientY - dragRef.current.sy;
      dragRef.current = null;
      onDragEnd?.(id, nx, ny);
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  return (
    <div
      className={`n8n-node ${isSelected ? "selected" : ""} ${isActive ? "active" : ""} status-${status.toLowerCase()}`}
      style={{ left: localPos.x, top: localPos.y, "--status-color": color } as React.CSSProperties}
      onMouseDown={handleMouseDown}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onClick={(e) => { e.stopPropagation(); onSelect(id); }}
    >
      {/* Input port */}
      <div
        className="port port-in"
        title="Input"
        onMouseUp={(e) => { e.stopPropagation(); onPortMouseUp?.(e, id, "input"); }}
      />

      {/* Node body */}
      <div className="node-body">
        <div className="node-icon-wrap" style={{ background: color }}>
          <span className={`node-status-icon ${isActive ? "spin" : ""}`}>
            {STATUS_ICON[status]}
          </span>
        </div>
        <div className="node-info">
          <div className="node-name">{name}</div>
          <div className="node-status-label" style={{ color }}>{STATUS_LABEL[status]}</div>
        </div>
      </div>

      {/* Output port */}
      <div
        className="port port-out"
        title="Output — drag to connect"
        onMouseDown={(e) => { e.stopPropagation(); onPortMouseDown?.(e, id, "output"); }}
      />

      {/* Active pulse ring */}
      {isActive && <div className="node-pulse" style={{ borderColor: color }} />}

      {/* Floating action bar — visible on hover / selection */}
      <div
        className={`node-actions ${showActions ? "visible" : ""}`}
        onMouseDown={(e) => e.stopPropagation()}
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={() => setHovered(false)}
      >
        <button
          className="node-action-btn node-action-delete"
          title="Delete node  (Del)"
          onClick={(e) => { e.stopPropagation(); onDelete?.(id); }}
        >
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <polyline points="3 6 5 6 21 6" />
            <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
            <path d="M10 11v6M14 11v6" />
            <path d="M9 6V4h6v2" />
          </svg>
          Delete
        </button>
      </div>
    </div>
  );
};

/* ── Edge ───────────────────────────────────────────────────────── */
const Edge: React.FC<{ from: { x: number; y: number }; to: { x: number; y: number }; animated?: boolean }> = ({ from, to, animated }) => {
  const x1 = from.x + NODE_W;
  const y1 = from.y + NODE_H / 2;
  const x2 = to.x;
  const y2 = to.y + NODE_H / 2;
  const cx = (x1 + x2) / 2;
  const d = `M${x1},${y1} C${cx},${y1} ${cx},${y2} ${x2},${y2}`;
  return (
    <path
      d={d}
      className={`n8n-edge ${animated ? "animated" : ""}`}
    />
  );
};

/* ── Ghost edge while dragging ──────────────────────────────────── */
const GhostEdge: React.FC<{ from: { x: number; y: number }; to: { x: number; y: number } }> = ({ from, to }) => {
  const d = `M${from.x},${from.y} C${(from.x + to.x) / 2},${from.y} ${(from.x + to.x) / 2},${to.y} ${to.x},${to.y}`;
  return <path d={d} className="n8n-edge ghost" />;
};

/* ── Canvas ─────────────────────────────────────────────────────── */
export const GraphCanvas: React.FC<{
  onAddEdge?: (fromId: string, toId: string) => void;
  isExecuting?: boolean;
  onDragEnd?: (id: string, x: number, y: number) => void;
  onDeleteNode?: (id: string) => void;
}> = ({ onAddEdge, isExecuting, onDragEnd, onDeleteNode }) => {
  const workflow = useWorkflowStore((s) => s.workflow);
  const execution = useExecutionStore((s) => s.execution);
  const selectedNodeId = useExecutionStore((s) => s.selectedNodeId);
  const setSelectedNode = useExecutionStore((s) => s.setSelectedNode);

  /* Live positions during drag (overrides workflow positions for edge rendering) */
  const [livePositions, setLivePositions] = useState<Record<string, { x: number; y: number }>>({});

  /* Pan state */
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const panRef = useRef<{ sx: number; sy: number; ox: number; oy: number } | null>(null);

  /* Edge-drawing state */
  const [drawing, setDrawing] = useState<{ fromId: string; fromX: number; fromY: number; mouseX: number; mouseY: number } | null>(null);
  const drawingRef = useRef(drawing);
  drawingRef.current = drawing;

  const getNodeStatus = useCallback((nodeId: string): NodeStatus => {
    if (!execution) return "IDLE";
    return execution.nodes[nodeId]?.status || "IDLE";
  }, [execution]);

  /* Node positions keyed by id */
  const nodePositions = useMemo(() => {
    const map: Record<string, { x: number; y: number }> = {};
    workflow?.nodes?.forEach((n) => { map[n.id] = n.position; });
    return map;
  }, [workflow?.nodes]);

  /* Merged positions: live drag overrides stored position for edge rendering */
  const effectivePositions = useMemo(
    () => ({ ...nodePositions, ...livePositions }),
    [nodePositions, livePositions]
  );

  /* Canvas pan via middle-click or space+drag */
  const handleCanvasMouseDown = (e: React.MouseEvent) => {
    if (e.button === 1 || e.altKey) {
      e.preventDefault();
      panRef.current = { sx: e.clientX, sy: e.clientY, ox: pan.x, oy: pan.y };
      const onMove = (ev: MouseEvent) => {
        if (!panRef.current) return;
        setPan({ x: panRef.current.ox + ev.clientX - panRef.current.sx, y: panRef.current.oy + ev.clientY - panRef.current.sy });
      };
      const onUp = () => { panRef.current = null; window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    } else {
      setSelectedNode(null);
    }
  };

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const delta = e.deltaY > 0 ? 0.9 : 1.1;
    setZoom((z) => Math.min(2, Math.max(0.3, z * delta)));
  };

  /* Port drag-to-connect */
  const handlePortMouseDown = useCallback((e: React.MouseEvent, nodeId: string) => {
    e.preventDefault();
    const node = workflow?.nodes?.find((n) => n.id === nodeId);
    if (!node) return;
    const fromX = node.position.x + NODE_W + pan.x;
    const fromY = node.position.y + NODE_H / 2 + pan.y;
    setDrawing({ fromId: nodeId, fromX: node.position.x + NODE_W, fromY: node.position.y + NODE_H / 2, mouseX: e.clientX - pan.x, mouseY: e.clientY - pan.y });

    const svgEl = document.querySelector(".canvas-svg") as SVGSVGElement | null;
    const rect = svgEl?.getBoundingClientRect();

    const onMove = (ev: MouseEvent) => {
      if (!rect) return;
      setDrawing((d) => d ? { ...d, mouseX: ev.clientX - (rect?.left ?? 0), mouseY: ev.clientY - (rect?.top ?? 0) } : null);
    };
    const onUp = (ev: MouseEvent) => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      const target = document.elementFromPoint(ev.clientX, ev.clientY);
      const toNodeEl = target?.closest("[data-nodeid]") as HTMLElement | null;
      const toNodeId = toNodeEl?.dataset.nodeid;
      if (toNodeId && toNodeId !== nodeId) onAddEdge?.(nodeId, toNodeId);
      setDrawing(null);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }, [workflow, pan, onAddEdge]);

  const handlePortMouseUp = useCallback((_e: React.MouseEvent, nodeId: string) => {
    if (drawingRef.current && drawingRef.current.fromId !== nodeId) {
      onAddEdge?.(drawingRef.current.fromId, nodeId);
      setDrawing(null);
    }
  }, [onAddEdge]);

  const edges = useMemo(() => {
    if (!workflow?.edges || !workflow?.nodes) return [];
    return workflow.edges.map((edge) => {
      const from = effectivePositions[edge.from_node_id];
      const to = effectivePositions[edge.to_node_id];
      if (!from || !to) return null;
      const fromStatus = getNodeStatus(edge.from_node_id);
      const animated = fromStatus === "RUNNING" || fromStatus === "SUCCESS";
      return <Edge key={edge.id} from={from} to={to} animated={animated} />;
    });
  }, [workflow?.edges, effectivePositions, getNodeStatus]);

  return (
    <div
      className="n8n-canvas"
      onMouseDown={handleCanvasMouseDown}
      onWheel={handleWheel}
    >
      {/* SVG layer for edges */}
      <svg className="canvas-svg">
        <g transform={`translate(${pan.x},${pan.y}) scale(${zoom})`}>
          {edges}
          {drawing && (
            <GhostEdge
              from={{ x: drawing.fromX, y: drawing.fromY }}
              to={{ x: drawing.mouseX, y: drawing.mouseY }}
            />
          )}
        </g>
      </svg>

      {/* Nodes layer */}
      <div
        className="canvas-nodes"
        style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`, transformOrigin: "0 0" }}
      >
        {(workflow?.nodes || []).map((node) => (
          <div key={node.id} data-nodeid={node.id} style={{ position: "absolute", left: 0, top: 0 }}>
            <CanvasNode
              id={node.id}
              name={node.name}
              position={node.position}
              status={getNodeStatus(node.id)}
              isSelected={selectedNodeId === node.id}
              onSelect={(id) => setSelectedNode(selectedNodeId === id ? null : id)}
              onDelete={onDeleteNode}
              onDragEnd={onDragEnd}
              onDragMove={(id, x, y) => setLivePositions((prev) => ({ ...prev, [id]: { x, y } }))}
              onPortMouseDown={handlePortMouseDown}
              onPortMouseUp={handlePortMouseUp}
            />
          </div>
        ))}
      </div>

      {/* Minimap hint */}
      <div className="canvas-hint">Alt+drag to pan · Scroll to zoom · Drag output port to connect</div>
    </div>
  );
};
