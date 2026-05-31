"""
Workflow Execution Runner
Async orchestrator that executes workflow DAGs, calls LLMs,
handles parallel paths, retries with self-healing, and streams live updates.

This is the "Brain & Queue" layer that ties together the execution engine,
schema validation, and real-time WebSocket broadcasting.
"""

import asyncio
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from app.database import async_session
from app.models import Edge as EdgeModel
from app.models import Node as NodeModel
from app.models import Workflow as WorkflowModel
from app.models.execution import (
    ExecutionEvent,
    ExecutionRun,
    ExecutionStatus,
    NodeExecution,
)
from app.realtime import SocketManager
from app.services.context_resolver import ContextResolver
from app.services.schema_validator import SchemaValidator
from sqlalchemy import select
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)


class WorkflowRunner:
    """
    Executes a workflow DAG asynchronously.

    Features:
    - Topological sort with parallel execution of independent nodes
    - Live WebSocket streaming of status, outputs, and logs
    - JSON schema validation with self-healing retries
    - LLM integration via OpenAI
    - Full error tracking and recovery

    Works with plain dict representations of nodes, edges, and run data
    to avoid SQLAlchemy session lifecycle issues in async background tasks.
    """

    @classmethod
    def from_data(
        cls,
        run_data: Dict[str, Any],
        wf_data: Dict[str, Any],
        socket_manager: SocketManager,
    ) -> "WorkflowRunner":
        """Factory: create runner from plain dicts loaded inside a session."""
        instance = cls.__new__(cls)
        instance.run_id = run_data["id"]
        instance.workflow_id = run_data["workflow_id"]
        instance.input_payload = run_data["input_payload"] or {}
        instance.nodes: List[Dict[str, Any]] = wf_data["nodes"]
        instance.edges: List[Dict[str, Any]] = wf_data["edges"]
        instance.socket_manager = socket_manager
        instance.context_resolver = ContextResolver()
        instance.schema_validator = SchemaValidator()
        instance.node_executions: Dict[str, NodeExecution] = {}
        instance.completed_outputs: Dict[str, Dict[str, Any]] = {}
        instance.node_to_execution: Dict[str, str] = {}
        # Mutable run-level state
        instance.run_status = ExecutionStatus.IDLE.value
        instance.run_error = None
        instance.run_output = None
        return instance

    async def run(self) -> None:
        """
        Execute the entire workflow DAG.

        Steps:
        1. Topological sort nodes into execution layers
        2. Execute each layer: nodes within a layer run in parallel
        3. Nodes wait for all upstream dependencies before executing
        4. Handle retries with corrective prompts
        5. Broadcast all state transitions via WebSocket
        """
        try:
            logger.info(f"🚀 Starting workflow execution: {self.run_id}")

            # Mark run as started in DB
            self.run_status = ExecutionStatus.RUNNING.value
            await self._db_update_run(ExecutionStatus.RUNNING.value, started=True)

            # Topological sort into layers
            layers = self._topological_sort_layers()

            if not layers:
                logger.warning("No nodes to execute")
                self.run_status = ExecutionStatus.SUCCESS.value
                await self._db_update_run(ExecutionStatus.SUCCESS.value, completed=True)
                return

            # Execute layer by layer
            all_success = True
            for layer_idx, layer in enumerate(layers):
                logger.info(
                    f"Executing layer {layer_idx + 1}/{len(layers)}: "
                    f"{[n['name'] for n in layer]}"
                )

                if len(layer) == 1:
                    node = layer[0]
                    success = await self._execute_node(node)
                    if not success:
                        all_success = False
                        break
                else:
                    # Multiple independent nodes - execute in parallel
                    results = await asyncio.gather(
                        *[self._execute_node(node) for node in layer],
                        return_exceptions=True,
                    )
                    for result in results:
                        if isinstance(result, Exception):
                            logger.error(f"Node execution exception: {result}")
                            all_success = False
                        elif not result:
                            all_success = False
                    if not all_success:
                        break

            # Finalize
            if all_success:
                self.run_status = ExecutionStatus.SUCCESS.value
                final_output = self._collect_final_output()
                self.run_output = final_output
                await self._db_update_run(
                    ExecutionStatus.SUCCESS.value, completed=True, output=final_output
                )
                logger.info(f"✅ Workflow execution complete: {self.run_id}")
            else:
                self.run_status = ExecutionStatus.FAILED.value
                self.run_error = "One or more nodes failed execution"
                await self._db_update_run(
                    ExecutionStatus.FAILED.value,
                    completed=True,
                    error=self.run_error,
                )
                logger.error(f"❌ Workflow execution failed: {self.run_id}")

        except Exception as e:
            logger.exception(f"Fatal error in workflow execution: {e}")
            self.run_status = ExecutionStatus.FAILED.value
            self.run_error = str(e)
            await self._db_update_run(
                ExecutionStatus.FAILED.value, completed=True, error=str(e)
            )

    def _topological_sort_layers(self) -> List[List[Dict[str, Any]]]:
        """
        Topologically sort nodes into execution layers.

        Each layer contains nodes whose all upstream dependencies
        are in previous layers. Nodes within a layer can run in parallel.
        """
        nodes = self.nodes
        if not nodes:
            return []

        edges = self.edges or []

        # Build dependency graph
        in_degree: Dict[str, int] = {n["id"]: 0 for n in nodes}
        adjacency: Dict[str, List[str]] = {n["id"]: [] for n in nodes}
        node_map: Dict[str, Dict[str, Any]] = {n["id"]: n for n in nodes}

        for edge in edges:
            from_id = edge["from_node_id"]
            to_id = edge["to_node_id"]
            if from_id in in_degree and to_id in in_degree:
                adjacency[from_id].append(to_id)
                in_degree[to_id] += 1

        # BFS topological sort into layers
        layers = []
        current_layer = [node_map[nid] for nid, deg in in_degree.items() if deg == 0]

        while current_layer:
            layers.append(current_layer)
            next_layer = []
            for node in current_layer:
                for downstream_id in adjacency[node["id"]]:
                    in_degree[downstream_id] -= 1
                    if in_degree[downstream_id] == 0:
                        next_layer.append(node_map[downstream_id])
            current_layer = next_layer

        return layers

    async def _execute_node(self, node: Dict[str, Any]) -> bool:
        """
        Execute a single node: resolve inputs, call LLM, validate, handle retries.

        Returns:
            True if the node executed successfully, False otherwise.
        """
        node_id = node["id"]
        node_name = node["name"]
        prompt_template = node["prompt_template"]
        max_retries = node.get("max_retries", 3)
        retry_delay = node.get("retry_delay", 5)
        output_schema = node.get("output_schema")
        model = node.get("model", "gpt-4")
        temperature = node.get("temperature", 70)
        max_tokens = node.get("max_tokens", 2000)
        input_variables = node.get("input_variables") or []

        # Create or retrieve node execution record
        node_exec = await self._get_or_create_node_execution(node_id)

        # Build execution history from completed upstream nodes
        execution_history = await self._build_execution_history(node_id)

        # Resolve input variables
        resolved_input, missing_vars = await self._resolve_inputs(
            input_variables, execution_history
        )

        if missing_vars:
            logger.warning(f"Missing variables for node '{node_name}': {missing_vars}")

        # Record resolved input
        node_exec.resolved_input = resolved_input
        await self._save_node_execution(node_exec)

        # Build final prompt by substituting variables
        final_prompt, _ = self.context_resolver.resolve_context(
            prompt_template,
            self.input_payload,
            execution_history,
        )

        # Execute with retry loop
        for attempt in range(max_retries + 1):
            if attempt > 0:
                logger.info(f"Retry {attempt}/{max_retries} for node '{node_name}'")
                await self._broadcast_node_status(
                    node_exec, ExecutionStatus.RETRYING.value
                )

            # Transition to RUNNING
            await self._broadcast_node_status(node_exec, ExecutionStatus.RUNNING.value)

            # Call the LLM
            raw_output, log_chunks = await self._call_llm(
                prompt=final_prompt,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                output_schema=output_schema,
                node_name=node_name,
            )

            # Broadcast log chunks
            for chunk in log_chunks:
                await self._broadcast_log_chunk(node_exec, chunk)

            # Record raw output
            node_exec.raw_output = raw_output
            await self._save_node_execution(node_exec)

            # Schema validation
            parsed_output, validation_errors = self._validate_output(
                raw_output, output_schema
            )

            if not validation_errors:
                # Success!
                node_exec.structured_output = parsed_output
                node_exec.status = ExecutionStatus.SUCCESS.value
                node_exec.completed_at = datetime.utcnow()
                await self._save_node_execution(node_exec)

                self.completed_outputs[node_id] = parsed_output or {}

                await self._broadcast_node_status(
                    node_exec, ExecutionStatus.SUCCESS.value, output=parsed_output
                )
                logger.info(f"✅ Node '{node_name}' completed successfully")
                return True

            # Validation failed
            node_exec.validation_errors = [e.to_dict() for e in validation_errors]
            node_exec.retry_count = attempt
            node_exec.last_retry_at = datetime.utcnow()
            await self._save_node_execution(node_exec)

            error_messages = [e.message for e in validation_errors]

            if attempt < max_retries:
                await self._broadcast_validation_error(
                    node_exec, error_messages, retry_countdown=retry_delay
                )

                corrective_prompt = self.schema_validator.generate_corrective_prompt(
                    original_prompt=final_prompt,
                    raw_output=raw_output,
                    validation_errors=validation_errors,
                    schema=output_schema,
                )

                final_prompt = corrective_prompt
                await self._broadcast_log_chunk(
                    node_exec,
                    f"\n[RETRY] Corrective prompt generated. Retrying in {retry_delay}s...\n",
                )

                await asyncio.sleep(retry_delay)
            else:
                node_exec.status = ExecutionStatus.FAILED.value
                node_exec.error_logs = error_messages
                node_exec.completed_at = datetime.utcnow()
                await self._save_node_execution(node_exec)

                await self._broadcast_node_status(
                    node_exec, ExecutionStatus.FAILED.value, errors=error_messages
                )
                logger.error(
                    f"❌ Node '{node_name}' failed after {attempt + 1} attempts"
                )
                return False

        return False

    async def _get_or_create_node_execution(self, node_id: str) -> NodeExecution:
        """Get existing node execution or create a new one."""
        if node_id in self.node_executions:
            return self.node_executions[node_id]

        async with async_session() as session:
            stmt = select(NodeExecution).where(
                (NodeExecution.execution_run_id == self.run_id)
                & (NodeExecution.node_id == node_id)
            )
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                session.expunge(existing)
                self.node_executions[node_id] = existing
                self.node_to_execution[node_id] = existing.id
                return existing

            node_exec = NodeExecution(
                execution_run_id=self.run_id,
                node_id=node_id,
                status=ExecutionStatus.IDLE.value,
            )
            session.add(node_exec)
            await session.commit()
            session.expunge(node_exec)

        self.node_executions[node_id] = node_exec
        self.node_to_execution[node_id] = node_exec.id
        return node_exec

    async def _build_execution_history(self, node_id: str) -> Dict[str, Any]:
        """
        Build execution history for a node, keyed multiple ways so templates work:
        - by raw node UUID: {{3f2a1b....output.key}}
        - by position index: {{task_1.output.key}}, {{task_2.output.key}}
        - by slugified name: {{summarize.output.key}}
        """
        history: Dict[str, Any] = {}
        incoming_edges = [e for e in (self.edges or []) if e["to_node_id"] == node_id]
        # Build a position map: node_id -> 1-based index in self.nodes
        node_index = {n["id"]: i + 1 for i, n in enumerate(self.nodes)}

        for edge in incoming_edges:
            upstream_id = edge["from_node_id"]
            if upstream_id not in self.completed_outputs:
                continue
            output = self.completed_outputs[upstream_id]
            entry = {"output": output}

            # Key 1: raw UUID
            history[upstream_id] = entry

            # Key 2: task_N positional key
            idx = node_index.get(upstream_id)
            if idx is not None:
                history[f"task_{idx}"] = entry

            # Key 3: slugified node name
            upstream_node = next(
                (n for n in self.nodes if n["id"] == upstream_id), None
            )
            if upstream_node:
                slug = upstream_node["name"].lower().replace(" ", "_").replace("-", "_")
                history[slug] = entry

        return history

    async def _resolve_inputs(
        self,
        input_variables: List[str],
        execution_history: Dict[str, Any],
    ):
        """Resolve input variables using execution history."""
        if not input_variables:
            return {}, []

        resolved = {}
        missing_vars = []

        for var_name in input_variables:
            value = self.context_resolver._resolve_variable(
                var_name, self.input_payload, execution_history
            )
            if value is None:
                missing_vars.append(var_name)
                logger.warning(f"Variable not resolved: {var_name}")
            else:
                resolved[var_name] = value

        return resolved, missing_vars

    async def _call_llm(
        self,
        prompt: str,
        model: str,
        temperature: int,
        max_tokens: int,
        output_schema: Optional[Dict],
        node_name: str,
    ) -> tuple[str, List[str]]:
        """Call the LLM with the resolved prompt."""
        log_chunks = [f"[LLM] Calling {model} ({len(prompt)} chars)...\n"]
        api_key = os.getenv("OPENAI_API_KEY", "")

        if api_key:
            try:
                from openai import AsyncOpenAI

                client = AsyncOpenAI(api_key=api_key)
                temp = temperature / 100.0

                response = await client.chat.completions.create(
                    model=model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are a workflow automation assistant. "
                                "Respond with ONLY valid JSON matching the "
                                "requested schema. No markdown, no extra text."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    temperature=temp,
                    max_tokens=max_tokens,
                )
                raw = response.choices[0].message.content or ""
                log_chunks.append(f"[LLM] Response ({len(raw)} chars)\n")
                return raw, log_chunks
            except Exception as e:
                logger.error(f"LLM API error: {e}")
                log_chunks.append(f"[LLM] API error: {e}\n")
                raise

        # Simulated response for development
        log_chunks.append("[LLM] No API key — using simulated response\n")
        simulated = await self._simulate_llm_response(
            output_schema=output_schema,
            node_name=node_name,
            prompt_len=len(prompt),
        )
        log_chunks.append("[SIMULATED] Generated\n")
        return simulated, log_chunks

    async def _simulate_llm_response(
        self,
        output_schema: Optional[Dict],
        node_name: str,
        prompt_len: int,
    ) -> str:
        """Simulate an LLM response for development/testing."""
        import json
        import random

        await asyncio.sleep(random.uniform(0.5, 2.0))

        if not output_schema:
            return json.dumps(
                {
                    "result": f"Simulated output for '{node_name}'",
                    "input_processed": prompt_len,
                }
            )
        return self._generate_schema_sample(output_schema)

    def _generate_schema_sample(self, schema: Dict[str, Any]) -> str:
        """Generate a sample JSON that matches a given JSON schema."""
        import json

        schema_type = schema.get("type", "object")
        if schema_type == "object":
            result = {}
            for prop_name, prop_schema in schema.get("properties", {}).items():
                result[prop_name] = self._sample_value(prop_schema)
            return json.dumps(result)
        elif schema_type == "array":
            items_schema = schema.get("items", {})
            return json.dumps([self._sample_value(items_schema) for _ in range(2)])
        return json.dumps({"result": "ok"})

    def _sample_value(self, schema: Dict[str, Any]) -> Any:
        """Generate a sample value matching a schema type."""
        import random

        st = schema.get("type", "string")
        if st == "string":
            if "enum" in schema:
                return random.choice(schema["enum"])
            return "sample_value"
        elif st in ("integer", "number"):
            return random.randint(schema.get("minimum", 0), schema.get("maximum", 100))
        elif st == "boolean":
            return random.choice([True, False])
        elif st == "array":
            return []
        elif st == "object":
            return {}
        return "sample"

    def _validate_output(self, raw_output: str, output_schema: Optional[Dict]):
        """Validate raw LLM output against the node's schema."""
        from app.services.schema_validator import SchemaValidator as SV

        return SV.validate(raw_output, output_schema)

    async def _broadcast_node_status(
        self,
        node_exec: NodeExecution,
        status: str,
        output: Optional[Dict] = None,
        errors: Optional[List] = None,
    ):
        """Broadcast a node status change via WebSocket."""
        node_exec.status = status
        await self._save_node_execution(node_exec)
        await self.socket_manager.broadcast_node_status_update(
            workflow_id=self.workflow_id,
            execution_run_id=self.run_id,
            node_id=node_exec.node_id,
            node_execution_id=node_exec.id,
            status=status,
            output=output,
            errors=errors,
        )

    async def _broadcast_log_chunk(self, node_exec: NodeExecution, chunk: str):
        """Broadcast an output/log chunk via WebSocket."""
        await self.socket_manager.broadcast_log_chunk(
            workflow_id=self.workflow_id,
            execution_run_id=self.run_id,
            node_id=node_exec.node_id,
            node_execution_id=node_exec.id,
            chunk=chunk,
        )

    async def _broadcast_validation_error(
        self,
        node_exec: NodeExecution,
        errors: List[str],
        retry_countdown: int = 5,
    ):
        """Broadcast a validation error with retry countdown."""
        await self.socket_manager.broadcast_validation_error(
            workflow_id=self.workflow_id,
            execution_run_id=self.run_id,
            node_id=node_exec.node_id,
            node_execution_id=node_exec.id,
            errors=errors,
            retry_countdown=retry_countdown,
        )

    def _collect_final_output(self) -> Dict[str, Any]:
        """Collect outputs from terminal nodes."""
        nodes = self.nodes
        edges = self.edges or []
        nodes_with_outputs = {e["from_node_id"] for e in edges}
        terminal_ids = {n["id"] for n in nodes if n["id"] not in nodes_with_outputs}

        final_output = {}
        for node_id in terminal_ids:
            if node_id in self.completed_outputs:
                node = next((n for n in nodes if n["id"] == node_id), None)
                key = node["name"] if node else node_id
                final_output[key] = self.completed_outputs[node_id]

        if not final_output and self.completed_outputs:
            last_key = list(self.completed_outputs.keys())[-1]
            final_output = self.completed_outputs[last_key]

        return final_output

    async def _save_node_execution(self, node_exec: NodeExecution):
        """Persist node execution changes to DB."""
        async with async_session() as session:
            merged = await session.merge(node_exec)
            await session.commit()
            node_exec.status = merged.status
            node_exec.raw_output = merged.raw_output
            node_exec.structured_output = merged.structured_output
            node_exec.validation_errors = merged.validation_errors
            node_exec.error_logs = merged.error_logs
            node_exec.retry_count = merged.retry_count
            node_exec.last_retry_at = merged.last_retry_at
            node_exec.completed_at = merged.completed_at
            node_exec.started_at = merged.started_at

    async def _db_update_run(
        self,
        status: str,
        started: bool = False,
        completed: bool = False,
        output: Optional[Dict] = None,
        error: Optional[str] = None,
    ):
        """Persist execution run state to DB."""
        async with async_session() as session:
            stmt = select(ExecutionRun).where(ExecutionRun.id == self.run_id)
            result = await session.execute(stmt)
            run = result.scalar_one_or_none()
            if run:
                run.status = status
                if started:
                    run.started_at = datetime.utcnow()
                if completed:
                    run.completed_at = datetime.utcnow()
                if output is not None:
                    run.final_output = output
                if error is not None:
                    run.error_message = error
                await session.commit()


async def launch_workflow_run(
    execution_run_id: str,
    socket_manager: SocketManager,
) -> None:
    """
    Entry point: Load a workflow execution run and launch the async runner.

    This is called from the API layer after creating a new execution run.
    It runs as a background asyncio task so the API can respond immediately.
    """
    try:
        async with async_session() as session:
            stmt = select(ExecutionRun).where(ExecutionRun.id == execution_run_id)
            result = await session.execute(stmt)
            run = result.scalar_one_or_none()

            if not run:
                logger.error(f"Execution run not found: {execution_run_id}")
                return

            wf_stmt = (
                select(WorkflowModel)
                .where(WorkflowModel.id == run.workflow_id)
                .options(
                    selectinload(WorkflowModel.nodes),
                    selectinload(WorkflowModel.edges),
                )
            )
            wf_result = await session.execute(wf_stmt)
            workflow = wf_result.scalar_one_or_none()

            if not workflow:
                logger.error(f"Workflow not found: {run.workflow_id}")
                return

            run_data = {
                "id": run.id,
                "workflow_id": run.workflow_id,
                "input_payload": run.input_payload,
            }
            wf_data = {
                "id": workflow.id,
                "nodes": [n.to_dict() for n in workflow.nodes],
                "edges": [e.to_dict() for e in workflow.edges],
            }

        runner = WorkflowRunner.from_data(
            run_data=run_data,
            wf_data=wf_data,
            socket_manager=socket_manager,
        )
        await runner.run()

    except Exception as e:
        logger.exception(f"Fatal error launching workflow run: {e}")
