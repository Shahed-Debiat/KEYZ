"""
Execution history models.
Tracks the state and outputs of workflow and node executions.
"""

import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


class ExecutionStatus(str, Enum):
    """Node execution status enumeration."""

    IDLE = "IDLE"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    RETRYING = "RETRYING"


class ExecutionRun(Base):
    """
    Represents a single execution of an entire workflow.
    Contains the initial input payload and orchestrates all node executions.
    """

    __tablename__ = "execution_runs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_id = Column(String(36), ForeignKey("workflows.id"), nullable=False)

    # Overall execution state
    status = Column(String(20), default="IDLE")  # IDLE, RUNNING, SUCCESS, FAILED

    # Initial input payload
    input_payload = Column(JSON, nullable=False)

    # Final result (if successful)
    final_output = Column(JSON, nullable=True)

    # Error tracking
    error_message = Column(Text, nullable=True)
    error_log = Column(JSON, nullable=True)  # List of error objects

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # Relationships
    workflow = relationship("Workflow", back_populates="execution_runs")
    node_executions = relationship(
        "NodeExecution", back_populates="execution_run", cascade="all, delete-orphan"
    )
    events = relationship(
        "ExecutionEvent", back_populates="execution_run", cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "workflow_id": self.workflow_id,
            "status": self.status,
            "input_payload": self.input_payload,
            "final_output": self.final_output,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat()
            if self.completed_at
            else None,
        }


class NodeExecution(Base):
    """
    Represents the execution state of a single node within a workflow run.
    Tracks status, outputs, retry count, and all logs.
    """

    __tablename__ = "node_executions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    execution_run_id = Column(
        String(36), ForeignKey("execution_runs.id"), nullable=False
    )
    node_id = Column(String(36), ForeignKey("nodes.id"), nullable=False)

    # Execution state
    status = Column(
        String(20), default="IDLE"
    )  # Enum-like string: IDLE, RUNNING, SUCCESS, FAILED, RETRYING

    # Resolved input and output
    resolved_input = Column(JSON, nullable=True)  # After variable substitution
    raw_output = Column(
        Text, nullable=True
    )  # Raw LLM response (may be streaming chunks)
    structured_output = Column(JSON, nullable=True)  # After schema validation

    # Retry tracking
    retry_count = Column(Integer, default=0)
    last_retry_at = Column(DateTime, nullable=True)

    # Error information
    validation_errors = Column(JSON, nullable=True)  # Array of validation errors
    error_logs = Column(JSON, nullable=True)  # Array of error messages

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # Relationships
    execution_run = relationship("ExecutionRun", back_populates="node_executions")
    node = relationship("Node", back_populates="executions")
    events = relationship(
        "ExecutionEvent", back_populates="node_execution", cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "execution_run_id": self.execution_run_id,
            "node_id": self.node_id,
            "status": self.status,
            "resolved_input": self.resolved_input,
            "raw_output": self.raw_output,
            "structured_output": self.structured_output,
            "retry_count": self.retry_count,
            "validation_errors": self.validation_errors or [],
            "error_logs": self.error_logs or [],
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat()
            if self.completed_at
            else None,
        }


class ExecutionEvent(Base):
    """
    Represents a state change event during execution.
    Used for the WebSocket stream to the frontend.
    """

    __tablename__ = "execution_events"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    execution_run_id = Column(
        String(36), ForeignKey("execution_runs.id"), nullable=False
    )
    node_execution_id = Column(
        String(36), ForeignKey("node_executions.id"), nullable=True
    )

    # Event type
    event_type = Column(
        String(50), nullable=False
    )  # "status_change", "output_chunk", "validation_error", etc.

    # Event payload
    data = Column(JSON, nullable=False)

    # Timestamp
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    execution_run = relationship("ExecutionRun", back_populates="events")
    node_execution = relationship("NodeExecution", back_populates="events")

    def to_dict(self):
        return {
            "id": self.id,
            "execution_run_id": self.execution_run_id,
            "node_execution_id": self.node_execution_id,
            "event_type": self.event_type,
            "data": self.data,
            "created_at": self.created_at.isoformat(),
        }
