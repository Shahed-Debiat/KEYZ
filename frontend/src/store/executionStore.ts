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
  handleRunComplete: (event: any) => void;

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
  validation_history: [],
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
              structured_output: event.output,
              raw_output: event.raw_output,
              // Only overwrite errors on failure; preserve history on success
              errors: (event.errors && event.errors.length > 0) ? event.errors : (state.execution!.nodes[nodeId]?.errors ?? []),
              resolved_input: event.resolved_input ?? state.execution!.nodes[nodeId]?.resolved_input,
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

      const currentRetry = (existingNode.validation_history?.length ?? 0) + 1;
      return {
        execution: {
          ...state.execution,
          nodes: {
            ...state.execution.nodes,
            [nodeId]: {
              ...existingNode,
              status: "RETRYING" as NodeStatus,
              errors: event.errors,
              retry_count: currentRetry,
              validation_history: [
                ...(existingNode.validation_history ?? []),
                { attempt: currentRetry, errors: event.errors ?? [], raw_output: existingNode.raw_output },
              ],
            },
          },
        },
      };
    });
  },

  handleRunComplete: (event) => {
    set((state) => {
      if (!state.execution) return state;
      return {
        execution: {
          ...state.execution,
          status: event.status,
          final_output: event.output,
          error_message: event.error,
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
