/**
 * Core Type Definitions
 */

export type NodeStatus =
  | "IDLE"
  | "QUEUED"
  | "RUNNING"
  | "SUCCESS"
  | "FAILED"
  | "RETRYING";

export interface WorkflowNode {
  id: string;
  workflow_id: string;
  name: string;
  node_type: string;
  prompt_template: string;
  input_variables: string[];
  output_schema?: Record<string, any>;
  model: string;
  temperature: number;
  max_tokens: number;
  max_retries: number;
  retry_delay: number;
  position: {
    x: number;
    y: number;
  };
  created_at: string;
}

export interface WorkflowEdge {
  id: string;
  workflow_id: string;
  from_node_id: string;
  to_node_id: string;
  from_port: string;
  to_port: string;
  data_mapping?: Record<string, any>;
}

export interface Workflow {
  id: string;
  name: string;
  description?: string;
  definition: {
    nodes: any[];
    edges: any[];
  };
  created_at: string;
  updated_at: string;
  created_by?: string;
  nodes?: WorkflowNode[];
  edges?: WorkflowEdge[];
}

export interface ExecutionRun {
  id: string;
  workflow_id: string;
  status: string;
  input_payload: Record<string, any>;
  final_output?: Record<string, any>;
  error_message?: string;
  created_at: string;
  started_at?: string;
  completed_at?: string;
  node_executions?: NodeExecution[];
}

export interface NodeExecution {
  id: string;
  execution_run_id: string;
  node_id: string;
  status: NodeStatus;
  resolved_input?: Record<string, any>;
  raw_output?: string;
  structured_output?: Record<string, any>;
  retry_count: number;
  validation_errors: Array<{
    path: string;
    message: string;
    validator: string;
    value: string;
  }>;
  error_logs: string[];
  created_at: string;
  started_at?: string;
  completed_at?: string;
}

export interface WebSocketEvent {
  type: "node_status_update" | "output_chunk" | "validation_error";
  workflow_id: string;
  execution_run_id: string;
  node_id?: string;
  node_execution_id: string;
  status?: NodeStatus;
  output?: Record<string, any>;
  raw_output?: string;
  resolved_input?: Record<string, any>;
  errors?: Array<any>;
  chunk?: string;
  retry_countdown?: number;
}

export interface RetryAttempt {
  attempt: number;
  errors: Array<any>;
  raw_output?: string;
}

export interface NodeUIState {
  id: string;
  status: NodeStatus;
  output?: Record<string, any>;
  structured_output?: Record<string, any>;
  raw_output?: string;
  resolved_input?: Record<string, any>;
  errors?: Array<any>;
  retry_count?: number;
  validation_history: RetryAttempt[];
  logs: string[];
}

export interface ExecutionState {
  workflow_id: string;
  execution_id: string;
  status: "IDLE" | "RUNNING" | "SUCCESS" | "FAILED";
  nodes: Record<string, NodeUIState>;
  input_payload: Record<string, any>;
  final_output?: Record<string, any>;
  error_message?: string;
}
