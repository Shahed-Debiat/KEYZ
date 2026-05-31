/**
 * Workflow Store
 * Zustand-based state management for workflow definition
 */
import { create } from "zustand";
import { Workflow, WorkflowNode, WorkflowEdge } from "../types";

interface WorkflowStore {
  workflow: Workflow | null;
  loading: boolean;
  error: string | null;

  setWorkflow: (workflow: Workflow | null) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;

  updateNode: (nodeId: string, updates: Partial<WorkflowNode>) => void;
  addNode: (node: WorkflowNode) => void;
  removeNode: (nodeId: string) => void;

  addEdge: (edge: WorkflowEdge) => void;
  removeEdge: (edgeId: string) => void;
}

export const useWorkflowStore = create<WorkflowStore>((set) => ({
  workflow: null,
  loading: false,
  error: null,

  setWorkflow: (workflow) => set({ workflow: workflow ?? null }),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),

  updateNode: (nodeId, updates) => {
    set((state) => {
      if (!state.workflow?.nodes) return state;

      const nodeIndex = state.workflow.nodes.findIndex((n) => n.id === nodeId);
      if (nodeIndex === -1) return state;

      const updatedNodes = [...state.workflow.nodes];
      updatedNodes[nodeIndex] = { ...updatedNodes[nodeIndex], ...updates };

      return {
        workflow: {
          ...state.workflow,
          nodes: updatedNodes,
        },
      };
    });
  },

  addNode: (node) => {
    set((state) => {
      if (!state.workflow) return state;

      return {
        workflow: {
          ...state.workflow,
          nodes: [...(state.workflow.nodes || []), node],
        },
      };
    });
  },

  removeNode: (nodeId) => {
    set((state) => {
      if (!state.workflow?.nodes) return state;

      return {
        workflow: {
          ...state.workflow,
          nodes: state.workflow.nodes.filter((n) => n.id !== nodeId),
          edges: state.workflow.edges?.filter(
            (e) => e.from_node_id !== nodeId && e.to_node_id !== nodeId,
          ),
        },
      };
    });
  },

  addEdge: (edge) => {
    set((state) => {
      if (!state.workflow) return state;

      return {
        workflow: {
          ...state.workflow,
          edges: [...(state.workflow.edges || []), edge],
        },
      };
    });
  },

  removeEdge: (edgeId) => {
    set((state) => {
      if (!state.workflow?.edges) return state;

      return {
        workflow: {
          ...state.workflow,
          edges: state.workflow.edges.filter((e) => e.id !== edgeId),
        },
      };
    });
  },
}));
