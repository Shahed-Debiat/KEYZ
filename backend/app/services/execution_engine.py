"""
Execution Engine: Orchestrates workflow execution, manages node state transitions,
and handles the complete execution lifecycle with retries and error handling.
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ExecutionRun, Node, NodeExecution
from app.models.execution import ExecutionEvent, ExecutionStatus

from .context_resolver import ContextResolver
from .schema_validator import SchemaValidator

logger = logging.getLogger(__name__)


class ExecutionEngine:
    """
    Manages workflow execution orchestration.
    Coordinates node executions, handles retries, and validates outputs.
    """

    def __init__(self, db_session: AsyncSession):
        self.db = db_session
        self.context_resolver = ContextResolver()
        self.schema_validator = SchemaValidator()

    async def create_execution_run(
        self, workflow_id: str, initial_input: Dict[str, Any]
    ) -> ExecutionRun:
        """Create a new execution run for a workflow."""
        run = ExecutionRun(
            workflow_id=workflow_id,
            status=ExecutionStatus.IDLE.value,
            input_payload=initial_input,
        )
        self.db.add(run)
        await self.db.flush()
        return run

    async def create_node_execution(
        self, execution_run_id: str, node_id: str
    ) -> NodeExecution:
        """Create a new node execution within a run."""
        node_exec = NodeExecution(
            execution_run_id=execution_run_id,
            node_id=node_id,
            status=ExecutionStatus.IDLE.value,
        )
        self.db.add(node_exec)
        await self.db.flush()
        return node_exec

    async def transition_node_status(
        self,
        node_execution_id: str,
        new_status: str,
        event_data: Optional[Dict[str, Any]] = None,
    ) -> ExecutionEvent:
        """
        Transition a node's execution status and create an event.
        This is what drives the real-time UI updates via WebSocket.
        """
        from sqlalchemy import select

        # Fetch the node execution
        stmt = select(NodeExecution).where(NodeExecution.id == node_execution_id)
        result = await self.db.execute(stmt)
        node_exec = result.scalar_one_or_none()

        if not node_exec:
            logger.error(f"Node execution not found: {node_execution_id}")
            return None

        # Update status
        old_status = node_exec.status
        node_exec.status = new_status

        if new_status == ExecutionStatus.RUNNING.value:
            node_exec.started_at = datetime.utcnow()
        elif new_status == ExecutionStatus.SUCCESS.value:
            node_exec.completed_at = datetime.utcnow()
        elif new_status == ExecutionStatus.FAILED.value:
            node_exec.completed_at = datetime.utcnow()

        await self.db.flush()

        # Create an event for WebSocket streaming
        event = ExecutionEvent(
            execution_run_id=node_exec.execution_run_id,
            node_execution_id=node_execution_id,
            event_type="status_change",
            data={
                "node_id": node_exec.node_id,
                "old_status": old_status,
                "new_status": new_status,
                "timestamp": datetime.utcnow().isoformat(),
                **(event_data or {}),
            },
        )
        self.db.add(event)
        await self.db.flush()

        logger.info(
            f"Node {node_exec.node_id} transitioned: {old_status} -> {new_status}"
        )
        return event

    async def resolve_node_input(
        self,
        node: Node,
        initial_input: Dict[str, Any],
        execution_history: Dict[str, Any],
    ) -> tuple[Dict[str, Any], List[str]]:
        """
        Resolve input variables for a node execution.
        Traverses the execution history to substitute {{task_N.output.Y}} references.
        """
        if not node.input_variables:
            return {}, []

        resolved = {}
        missing_vars = []

        for var_name in node.input_variables:
            value, missing = self.context_resolver.resolve_context(
                var_name, initial_input, execution_history
            )
            resolved[var_name] = value
            missing_vars.extend(missing)

        return resolved, missing_vars

    async def validate_and_record_output(
        self,
        node_execution: NodeExecution,
        raw_output: str,
        schema: Optional[Dict[str, Any]],
    ) -> tuple[Optional[Dict[str, Any]], List[str]]:
        """
        Validate raw LLM output against schema and record in database.

        Returns:
            (parsed_object, error_messages)
        """
        parsed, validation_errors = self.schema_validator.validate(raw_output, schema)

        # Record raw output and validation errors
        node_execution.raw_output = raw_output
        if validation_errors:
            node_execution.validation_errors = [e.to_dict() for e in validation_errors]
            error_messages = [e.message for e in validation_errors]
        else:
            error_messages = []

        if parsed is not None:
            node_execution.structured_output = parsed

        await self.db.flush()
        return parsed, error_messages

    async def should_retry(self, node_execution: NodeExecution, node: Node) -> bool:
        """Check if a node should be retried based on retry policy."""
        if node_execution.retry_count >= node.max_retries:
            return False
        return True

    async def increment_retry(self, node_execution: NodeExecution) -> None:
        """Increment retry counter and update timestamp."""
        node_execution.retry_count += 1
        node_execution.last_retry_at = datetime.utcnow()
        await self.db.flush()

    async def mark_execution_complete(
        self, execution_run: ExecutionRun, final_output: Optional[Dict[str, Any]] = None
    ) -> None:
        """Mark a workflow execution as complete."""
        execution_run.status = ExecutionStatus.SUCCESS.value
        execution_run.completed_at = datetime.utcnow()
        if final_output:
            execution_run.final_output = final_output
        await self.db.flush()
