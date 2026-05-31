"""
Workflow, Node, and Edge database models.
These define the structure of the workflow DAG and metadata.
"""

import uuid
from datetime import datetime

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


class Workflow(Base):
    """
    Represents a complete workflow DAG.
    Contains multiple nodes and edges that form the execution graph.
    """

    __tablename__ = "workflows"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)

    # Workflow definition as JSON
    definition = Column(JSON, nullable=False)  # Serialized graph structure

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = Column(String(255), nullable=True)

    # Relationships
    nodes = relationship(
        "Node", back_populates="workflow", cascade="all, delete-orphan"
    )
    edges = relationship(
        "Edge", back_populates="workflow", cascade="all, delete-orphan"
    )
    execution_runs = relationship(
        "ExecutionRun", back_populates="workflow", cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "definition": self.definition,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "created_by": self.created_by,
        }


class Node(Base):
    """
    Represents a single execution node (prompt step) in the workflow.
    Tracks the prompt template, output schema, and all configuration.
    """

    __tablename__ = "nodes"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_id = Column(String(36), ForeignKey("workflows.id"), nullable=False)

    # Node metadata
    name = Column(String(255), nullable=False)
    node_type = Column(
        String(50), default="prompt"
    )  # "prompt", "input", "output", etc.

    # Execution configuration
    prompt_template = Column(Text, nullable=False)
    input_variables = Column(JSON, nullable=True)  # List of variable names expected
    output_schema = Column(JSON, nullable=True)  # JSON Schema for output validation

    # LLM configuration
    model = Column(String(255), default="gpt-4")
    temperature = Column(Integer, default=70)  # 0-100 scale
    max_tokens = Column(Integer, default=2000)

    # Retry configuration
    max_retries = Column(Integer, default=3)
    retry_delay = Column(Integer, default=5)  # seconds

    # Positional metadata for UI rendering
    position_x = Column(Integer, default=0)
    position_y = Column(Integer, default=0)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    workflow = relationship("Workflow", back_populates="nodes")
    input_edges = relationship(
        "Edge", foreign_keys="Edge.to_node_id", back_populates="to_node"
    )
    output_edges = relationship(
        "Edge", foreign_keys="Edge.from_node_id", back_populates="from_node"
    )
    executions = relationship(
        "NodeExecution", back_populates="node", cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "workflow_id": self.workflow_id,
            "name": self.name,
            "node_type": self.node_type,
            "prompt_template": self.prompt_template,
            "input_variables": self.input_variables or [],
            "output_schema": self.output_schema,
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "max_retries": self.max_retries,
            "retry_delay": self.retry_delay,
            "position": {"x": self.position_x, "y": self.position_y},
            "created_at": self.created_at.isoformat(),
        }


class Edge(Base):
    """
    Represents a directed edge connecting two nodes.
    Maps output from one node to input of another.
    """

    __tablename__ = "edges"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_id = Column(String(36), ForeignKey("workflows.id"), nullable=False)

    # Connection definition
    from_node_id = Column(String(36), ForeignKey("nodes.id"), nullable=False)
    to_node_id = Column(String(36), ForeignKey("nodes.id"), nullable=False)

    # Port mapping (which output/input port)
    from_port = Column(String(100), default="output")
    to_port = Column(String(100), default="input")

    # Data path mapping (e.g., "task_1.output.decisions" -> "task_2_input.data")
    data_mapping = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    workflow = relationship("Workflow", back_populates="edges")
    from_node = relationship(
        "Node", foreign_keys=[from_node_id], back_populates="output_edges"
    )
    to_node = relationship(
        "Node", foreign_keys=[to_node_id], back_populates="input_edges"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "workflow_id": self.workflow_id,
            "from_node_id": self.from_node_id,
            "to_node_id": self.to_node_id,
            "from_port": self.from_port,
            "to_port": self.to_port,
            "data_mapping": self.data_mapping,
        }
