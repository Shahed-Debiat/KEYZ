/**
 * API Client for KEYZ Backend
 * Handles all HTTP requests and WebSocket connections
 */
import axios, { AxiosInstance } from 'axios';
import { Workflow, ExecutionRun, NodeExecution } from '../types';

const API_BASE_URL = '/api';

class APIClient {
  private axiosInstance: AxiosInstance;

  constructor() {
    this.axiosInstance = axios.create({
      baseURL: API_BASE_URL,
      headers: {
        'Content-Type': 'application/json',
      },
    });
  }

  // Workflow endpoints
  async createWorkflow(name: string, description?: string) {
    const response = await this.axiosInstance.post('/workflows', {
      name,
      description,
    });
    return response.data;
  }

  async getWorkflow(workflowId: string): Promise<Workflow> {
    const response = await this.axiosInstance.get(`/workflows/${workflowId}`);
    return response.data;
  }

  async listWorkflows(): Promise<Workflow[]> {
    const response = await this.axiosInstance.get('/workflows');
    return response.data;
  }

  async updateWorkflow(workflowId: string, name?: string, description?: string) {
    const response = await this.axiosInstance.put(`/workflows/${workflowId}`, {
      name,
      description,
    });
    return response.data;
  }

  async deleteWorkflow(workflowId: string) {
    await this.axiosInstance.delete(`/workflows/${workflowId}`);
  }

  async generateWorkflow(description: string): Promise<Workflow> {
    const response = await this.axiosInstance.post('/workflows/generate', { description });
    return response.data;
  }

  async generateSchema(workflowId: string, promptTemplate: string) {
    const response = await this.axiosInstance.post(
      `/workflows/${workflowId}/nodes/generate-schema`,
      { prompt_template: promptTemplate }
    );
    return response.data as { output_schema: any; input_variables: string[] };
  }

  // Node endpoints
  async createNode(workflowId: string, nodeData: any) {
    const response = await this.axiosInstance.post(
      `/workflows/${workflowId}/nodes`,
      nodeData
    );
    return response.data;
  }

  async getNode(workflowId: string, nodeId: string) {
    const response = await this.axiosInstance.get(
      `/workflows/${workflowId}/nodes/${nodeId}`
    );
    return response.data;
  }

  async updateNode(workflowId: string, nodeId: string, nodeData: any) {
    const response = await this.axiosInstance.put(
      `/workflows/${workflowId}/nodes/${nodeId}`,
      nodeData
    );
    return response.data;
  }

  async deleteNode(workflowId: string, nodeId: string) {
    await this.axiosInstance.delete(`/workflows/${workflowId}/nodes/${nodeId}`);
  }

  // Edge endpoints
  async createEdge(workflowId: string, edgeData: any) {
    const response = await this.axiosInstance.post(
      `/workflows/${workflowId}/edges`,
      edgeData
    );
    return response.data;
  }

  async deleteEdge(workflowId: string, edgeId: string) {
    await this.axiosInstance.delete(`/workflows/${workflowId}/edges/${edgeId}`);
  }

  // Execution endpoints
  async startExecution(
    workflowId: string,
    inputPayload: Record<string, any>
  ): Promise<ExecutionRun> {
    const response = await this.axiosInstance.post('/executions/start', {
      workflow_id: workflowId,
      input_payload: inputPayload,
    });
    return response.data;
  }

  async getExecution(executionId: string): Promise<ExecutionRun> {
    const response = await this.axiosInstance.get(`/executions/${executionId}`);
    return response.data;
  }

  async getNodeExecution(
    executionId: string,
    nodeExecutionId: string
  ): Promise<NodeExecution> {
    const response = await this.axiosInstance.get(
      `/executions/${executionId}/nodes/${nodeExecutionId}`
    );
    return response.data;
  }

  async getExecutionEvents(executionId: string) {
    const response = await this.axiosInstance.get(`/executions/${executionId}/events`);
    return response.data;
  }

  // Health check
  async healthCheck() {
    const response = await this.axiosInstance.get('/health');
    return response.data;
  }
}

export const apiClient = new APIClient();
