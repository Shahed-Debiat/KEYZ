"""
Execution API Routes
Start executions, retrieve execution history, and get live execution state.
"""

import asyncio
import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import ExecutionEvent, ExecutionRun, NodeExecution
from app.realtime import SocketManager
from app.services import ExecutionEngine

logger = logging.getLogger(__name__)

router = APIRouter()

# Will be set from main.py after app initialization
_router_socket_manager: SocketManager = None


def set_socket_manager(sm: SocketManager):
    """Set the global socket manager for route access."""
    global _router_socket_manager
    _router_socket_manager = sm


class ExecutionStartRequest(BaseModel):
    workflow_id: str
    input_payload: Dict[str, Any]


class ExecutionStartResponse(BaseModel):
    id: str
    workflow_id: str
    status: str
    input_payload: Dict[str, Any]


@router.post("/start", status_code=201)
async def start_execution(
    data: ExecutionStartRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Start a new execution of a workflow.
    Creates the ExecutionRun and launches the async workflow runner.
    """
    engine = ExecutionEngine(db)

    # Create execution run
    run = await engine.create_execution_run(data.workflow_id, data.input_payload)
    await db.commit()

    # Launch the workflow runner as an asyncio background task.
    # It runs asynchronously, streaming events via WebSocket in real-time.
    # We use asyncio.create_task (not BackgroundTasks) because the runner
    # needs to live in the same event loop with SQLAlchemy async sessions.
    if _router_socket_manager:
        from workers.runner import launch_workflow_run

        task = asyncio.create_task(launch_workflow_run(run.id, _router_socket_manager))

        def _on_task_done(t: asyncio.Task):
            if t.exception():
                logger.error(
                    f"Workflow run {run.id} failed with unhandled exception: {t.exception()}"
                )

        task.add_done_callback(_on_task_done)
        logger.info(f"Launched background workflow run: {run.id}")
    else:
        logger.warning(
            f"No socket manager available for run {run.id}. "
            "Real-time updates will not be broadcast."
        )

    return {
        "id": run.id,
        "workflow_id": run.workflow_id,
        "status": run.status,
        "input_payload": run.input_payload,
    }


@router.get("/{execution_id}")
async def get_execution(execution_id: str, db: AsyncSession = Depends(get_db)):
    """Get execution details with eager-loaded node executions."""
    from sqlalchemy.orm import selectinload

    stmt = (
        select(ExecutionRun)
        .where(ExecutionRun.id == execution_id)
        .options(selectinload(ExecutionRun.node_executions))
    )
    result = await db.execute(stmt)
    run = result.scalar_one_or_none()

    if not run:
        raise HTTPException(status_code=404, detail="Execution not found")

    return {
        **run.to_dict(),
        "node_executions": [ne.to_dict() for ne in run.node_executions],
    }


@router.get("/{execution_id}/nodes/{node_execution_id}")
async def get_node_execution(
    execution_id: str, node_execution_id: str, db: AsyncSession = Depends(get_db)
):
    """Get a specific node execution."""
    stmt = select(NodeExecution).where(
        (NodeExecution.id == node_execution_id)
        & (NodeExecution.execution_run_id == execution_id)
    )
    result = await db.execute(stmt)
    node_exec = result.scalar_one_or_none()

    if not node_exec:
        raise HTTPException(status_code=404, detail="Node execution not found")

    return node_exec.to_dict()


@router.get("/{execution_id}/events")
async def get_execution_events(execution_id: str, db: AsyncSession = Depends(get_db)):
    """Get all events for an execution (for debugging/inspection)."""
    stmt = select(ExecutionEvent).where(ExecutionEvent.execution_run_id == execution_id)
    result = await db.execute(stmt)
    events = result.scalars().all()

    return [e.to_dict() for e in events]
