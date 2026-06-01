"""
KEYZ Backend Orchestrator
The REST API and WebSocket server for workflow execution and live state streaming.
"""

import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / ".env")

# Add project root to Python path so workers package is importable
_project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_project_root))

from app.database import async_session, init_db
from app.models import ExecutionEvent, ExecutionRun, NodeExecution
from app.realtime import SocketManager
from app.routes import executions, workflows
from fastapi import Depends, FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize socket manager (WebSocket handler)
socket_manager = SocketManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown event handlers."""
    logger.info("🚀 KEYZ Backend starting up...")
    await init_db()
    yield
    logger.info("🛑 KEYZ Backend shutting down...")


app = FastAPI(
    title="KEYZ Backend Orchestrator",
    description="Real-time workflow execution engine",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routes
app.include_router(workflows.router, prefix="/api/workflows", tags=["workflows"])
app.include_router(executions.router, prefix="/api/executions", tags=["executions"])

# Wire the socket manager into execution routes for real-time streaming
executions.set_socket_manager(socket_manager)


# WebSocket endpoint for live state streaming
@app.websocket("/ws/workflow/{workflow_id}")
async def websocket_endpoint(websocket: WebSocket, workflow_id: str):
    """
    WebSocket endpoint for subscribing to workflow execution updates.
    Clients connect with workflow_id and receive real-time state events.
    """
    await socket_manager.connect(websocket, workflow_id)
    try:
        while True:
            # Keep connection alive and listen for client messages
            data = await websocket.receive_text()
            # Could handle ping/pong or control messages here
    except Exception as e:
        logger.error(f"WebSocket error for workflow {workflow_id}: {e}")
        await socket_manager.disconnect(websocket, workflow_id)


@app.post("/api/reset", status_code=200)
async def reset_runs():
    """Reset all execution runs for testing."""
    from sqlalchemy import delete

    async with async_session() as session:
        await session.execute(delete(ExecutionEvent))
        await session.execute(delete(NodeExecution))
        await session.execute(delete(ExecutionRun))
        await session.commit()
    return {"status": "ok", "message": "All executions reset"}


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "keyz-backend"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
