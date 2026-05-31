/**
 * Execution Store
 * Zustand-based state management for live execution state
 * Real-time updates flow in via WebSocket events
 */
import { create } from "zustand";
import {
  ExecutionState,
  NodeUIState,
  WebSocketEvent,
  NodeStatus,
} from "../types";

interface ExecutionStore {
  execution: ExecutionState | null;
  selectedNodeId: string | null;

  resetExecution: () => void;

  // Setters
  initializeExecution: (
    workflowId: string,
    executionId: string,
    inputPayload: Record<string, any>,
  ) => void;
  setSelectedNode: (nodeId: string | null) => void;

  // Real-time updates from WebSocket
  handleNodeStatusUpdate: (event: WebSocketEvent) => void;
  handleOutputChunk: (event: WebSocketEvent) => void;
  handleValidationError: (event: WebSocketEvent) => void;

  // Node state mutations
  updateNodeStatus: (nodeId: string, status: NodeStatus) => void;
  appendNodeLog: (nodeId: string, log: string) => void;
  setNodeOutput: (nodeId: string, output: Record<string, any>) => void;
  setNodeErrors: (nodeId: string, errors: any[]) => void;
}

const createDefaultNodeState = (nodeId: string): NodeUIState => ({
  id: nodeId,
  status: "IDLE",
  logs: [],
  output: undefined,
  errors: undefined,
});

export const useExecutionStore = create<ExecutionStore>((set) => ({
  execution: null,
  selectedNodeId: null,

  resetExecution: () => {
    set({ execution: null, selectedNodeId: null });
  },

  initializeExecution: (workflowId, executionId, inputPayload) => {
    set({
      execution: {
        workflow_id: workflowId,
        execution_id: executionId,
        status: "RUNNING",
        nodes: {},
        input_payload: inputPayload,
      },
      selectedNodeId: null,
    });
  },

  setSelectedNode: (nodeId) => {
    set({ selectedNodeId: nodeId });
  },

  handleNodeStatusUpdate: (event) => {
    set((state) => {
      if (!state.execution) return state;

      const nodeId = event.node_id!;
      const status = event.status!;

      return {
        execution: {
          ...state.execution,
          nodes: {
            ...state.execution.nodes,
            [nodeId]: {
              ...(state.execution.nodes[nodeId] ||
                createDefaultNodeState(nodeId)),
              status,
              output: event.output,
              errors: event.errors,
              resolved_input: event.resolved_input,
            },
          },
        },
      };
    });
  },

  handleOutputChunk: (event) => {
    set((state) => {
      if (!state.execution) return state;

      const nodeId = event.node_id || event.node_execution_id;
      const existingNode =
        state.execution.nodes[nodeId] || createDefaultNodeState(nodeId);

      return {
        execution: {
          ...state.execution,
          nodes: {
            ...state.execution.nodes,
            [nodeId]: {
              ...existingNode,
              logs: [...existingNode.logs, event.chunk || ""],
            },
          },
        },
      };
    });
  },

  handleValidationError: (event) => {
    set((state) => {
      if (!state.execution) return state;

      const nodeId = event.node_id || event.node_execution_id;
      const existingNode =
        state.execution.nodes[nodeId] || createDefaultNodeState(nodeId);

      return {
        execution: {
          ...state.execution,
          nodes: {
            ...state.execution.nodes,
            [nodeId]: {
              ...existingNode,
              status: "RETRYING" as NodeStatus,
              errors: event.errors,
            },
          },
        },
      };
    });
  },

  updateNodeStatus: (nodeId, status) => {
    set((state) => {
      if (!state.execution) return state;

      return {
        execution: {
          ...state.execution,
          nodes: {
            ...state.execution.nodes,
            [nodeId]: {
              ...(state.execution.nodes[nodeId] ||
                createDefaultNodeState(nodeId)),
              status,
            },
          },
        },
      };
    });
  },

  appendNodeLog: (nodeId, log) => {
    set((state) => {
      if (!state.execution) return state;

      const existingNode =
        state.execution.nodes[nodeId] || createDefaultNodeState(nodeId);

      return {
        execution: {
          ...state.execution,
          nodes: {
            ...state.execution.nodes,
            [nodeId]: {
              ...existingNode,
              logs: [...existingNode.logs, log],
            },
          },
        },
      };
    });
  },

  setNodeOutput: (nodeId, output) => {
    set((state) => {
      if (!state.execution) return state;

      return {
        execution: {
          ...state.execution,
          nodes: {
            ...state.execution.nodes,
            [nodeId]: {
              ...(state.execution.nodes[nodeId] ||
                createDefaultNodeState(nodeId)),
              output,
            },
          },
        },
      };
    });
  },

  setNodeErrors: (nodeId, errors) => {
    set((state) => {
      if (!state.execution) return state;

      return {
        execution: {
          ...state.execution,
          nodes: {
            ...state.execution.nodes,
            [nodeId]: {
              ...(state.execution.nodes[nodeId] ||
                createDefaultNodeState(nodeId)),
              errors,
            },
          },
        },
      };
    });
  },
}));
