"""
WebSocket Real-Time Communication
Manages WebSocket connections and broadcasts execution events to subscribers.
"""

import json
import logging
from typing import Dict, Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class SocketManager:
    """
    Manages WebSocket connections grouped by workflow_id.
    Broadcasts execution events to all clients subscribed to a workflow.
    """

    def __init__(self):
        # Dict[workflow_id] -> Set[WebSocket]
        self.active_connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, workflow_id: str):
        """Accept a WebSocket connection and add it to the subscription group."""
        await websocket.accept()

        if workflow_id not in self.active_connections:
            self.active_connections[workflow_id] = set()

        self.active_connections[workflow_id].add(websocket)
        logger.info(
            f"✅ WebSocket connected for workflow {workflow_id}. "
            f"Active connections: {len(self.active_connections[workflow_id])}"
        )

    async def disconnect(self, websocket: WebSocket, workflow_id: str):
        """Remove a WebSocket connection."""
        if workflow_id in self.active_connections:
            self.active_connections[workflow_id].discard(websocket)
            logger.info(
                f"❌ WebSocket disconnected for workflow {workflow_id}. "
                f"Active connections: {len(self.active_connections[workflow_id])}"
            )

            if not self.active_connections[workflow_id]:
                del self.active_connections[workflow_id]

    async def broadcast_event(self, workflow_id: str, event: Dict):
        """
        Broadcast an execution event to all clients subscribed to a workflow.
        This is the key mechanism for real-time UI updates.
        """
        if workflow_id not in self.active_connections:
            logger.debug(f"No active connections for workflow {workflow_id}")
            return

        message = json.dumps(event)
        disconnected = []

        for websocket in self.active_connections[workflow_id]:
            try:
                await websocket.send_text(message)
            except Exception as e:
                logger.error(
                    f"Failed to send message to WebSocket for workflow {workflow_id}: {e}"
                )
                disconnected.append(websocket)

        # Clean up disconnected sockets
        for ws in disconnected:
            await self.disconnect(ws, workflow_id)

    async def broadcast_node_status_update(
        self,
        workflow_id: str,
        execution_run_id: str,
        node_id: str,
        node_execution_id: str,
        status: str,
        output: Dict = None,
        raw_output: str = None,
        errors: list = None,
        resolved_input: Dict = None,
    ):
        """
        Broadcast a node status update event.
        This is the primary real-time update that drives the canvas UI.
        """
        event = {
            "type": "node_status_update",
            "workflow_id": workflow_id,
            "execution_run_id": execution_run_id,
            "node_id": node_id,
            "node_execution_id": node_execution_id,
            "status": status,  # IDLE, RUNNING, SUCCESS, FAILED, RETRYING
            "output": output,
            "raw_output": raw_output,
            "resolved_input": resolved_input,
            "errors": errors or [],
        }
        await self.broadcast_event(workflow_id, event)

    async def broadcast_log_chunk(
        self,
        workflow_id: str,
        execution_run_id: str,
        node_id: str,
        node_execution_id: str,
        chunk: str,
    ):
        """
        Broadcast a log or output chunk for streaming display.
        Used for real-time log display in the inspector panel.
        """
        event = {
            "type": "output_chunk",
            "workflow_id": workflow_id,
            "execution_run_id": execution_run_id,
            "node_id": node_id,
            "node_execution_id": node_execution_id,
            "chunk": chunk,
        }
        await self.broadcast_event(workflow_id, event)

    async def broadcast_validation_error(
        self,
        workflow_id: str,
        execution_run_id: str,
        node_id: str,
        node_execution_id: str,
        errors: list,
        retry_countdown: int = None,
    ):
        """
        Broadcast a validation error with optional retry countdown.
        The frontend shows a live countdown timer for auto-retries.
        """
        event = {
            "type": "validation_error",
            "workflow_id": workflow_id,
            "execution_run_id": execution_run_id,
            "node_id": node_id,
            "node_execution_id": node_execution_id,
            "errors": errors,
            "retry_countdown": retry_countdown,
        }
        await self.broadcast_event(workflow_id, event)
