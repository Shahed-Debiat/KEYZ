"""
Workflow API Routes
CRUD operations for workflows and nodes.
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Edge, Node, Workflow

router = APIRouter()


class NodeCreate(BaseModel):
    name: str
    prompt_template: str
    input_variables: Optional[List[str]] = []
    output_schema: Optional[Dict[str, Any]] = None
    model: str = "gpt-4"
    temperature: int = 70
    max_tokens: int = 2000
    max_retries: int = 3
    retry_delay: int = 5
    position_x: int = 0
    position_y: int = 0


class EdgeCreate(BaseModel):
    from_node_id: str
    to_node_id: str
    from_port: str = "output"
    to_port: str = "input"
    data_mapping: Optional[Dict[str, Any]] = None


class WorkflowCreate(BaseModel):
    name: str
    description: Optional[str] = None
    created_by: Optional[str] = None


class WorkflowUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


@router.post("/", status_code=201)
async def create_workflow(data: WorkflowCreate, db: AsyncSession = Depends(get_db)):
    """Create a new workflow."""
    workflow = Workflow(
        name=data.name,
        description=data.description,
        created_by=data.created_by,
        definition={"nodes": [], "edges": []},
    )
    db.add(workflow)
    await db.commit()
    await db.refresh(workflow)
    return workflow.to_dict()


@router.get("/{workflow_id}")
async def get_workflow(workflow_id: str, db: AsyncSession = Depends(get_db)):
    """Get a workflow by ID with eagerly loaded nodes and edges."""
    from sqlalchemy.orm import selectinload

    stmt = (
        select(Workflow)
        .where(Workflow.id == workflow_id)
        .options(selectinload(Workflow.nodes), selectinload(Workflow.edges))
    )
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()

    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    return {
        **workflow.to_dict(),
        "nodes": [node.to_dict() for node in workflow.nodes],
        "edges": [edge.to_dict() for edge in workflow.edges],
    }


@router.get("/")
async def list_workflows(db: AsyncSession = Depends(get_db)):
    """List all workflows."""
    stmt = select(Workflow)
    result = await db.execute(stmt)
    workflows = result.scalars().all()
    return [w.to_dict() for w in workflows]


@router.put("/{workflow_id}")
async def update_workflow(
    workflow_id: str, data: WorkflowUpdate, db: AsyncSession = Depends(get_db)
):
    """Update a workflow."""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()

    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    if data.name:
        workflow.name = data.name
    if data.description is not None:
        workflow.description = data.description

    await db.commit()
    await db.refresh(workflow)
    return workflow.to_dict()


@router.delete("/{workflow_id}", status_code=204)
async def delete_workflow(workflow_id: str, db: AsyncSession = Depends(get_db)):
    """Delete a workflow."""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()

    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    await db.delete(workflow)
    await db.commit()


# Node routes


@router.post("/{workflow_id}/nodes", status_code=201)
async def create_node(
    workflow_id: str, data: NodeCreate, db: AsyncSession = Depends(get_db)
):
    """Create a new node in a workflow."""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()

    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    node = Node(
        workflow_id=workflow_id,
        name=data.name,
        node_type="prompt",
        prompt_template=data.prompt_template,
        input_variables=data.input_variables,
        output_schema=data.output_schema,
        model=data.model,
        temperature=data.temperature,
        max_tokens=data.max_tokens,
        max_retries=data.max_retries,
        retry_delay=data.retry_delay,
        position_x=data.position_x,
        position_y=data.position_y,
    )
    db.add(node)
    await db.commit()
    await db.refresh(node)
    return node.to_dict()


@router.get("/{workflow_id}/nodes/{node_id}")
async def get_node(workflow_id: str, node_id: str, db: AsyncSession = Depends(get_db)):
    """Get a node by ID."""
    stmt = select(Node).where((Node.id == node_id) & (Node.workflow_id == workflow_id))
    result = await db.execute(stmt)
    node = result.scalar_one_or_none()

    if not node:
        raise HTTPException(status_code=404, detail="Node not found")

    return node.to_dict()


@router.put("/{workflow_id}/nodes/{node_id}")
async def update_node(
    workflow_id: str, node_id: str, data: NodeCreate, db: AsyncSession = Depends(get_db)
):
    """Update a node."""
    stmt = select(Node).where((Node.id == node_id) & (Node.workflow_id == workflow_id))
    result = await db.execute(stmt)
    node = result.scalar_one_or_none()

    if not node:
        raise HTTPException(status_code=404, detail="Node not found")

    node.name = data.name
    node.prompt_template = data.prompt_template
    node.input_variables = data.input_variables
    node.output_schema = data.output_schema
    node.model = data.model
    node.temperature = data.temperature
    node.max_tokens = data.max_tokens
    node.max_retries = data.max_retries
    node.retry_delay = data.retry_delay
    node.position_x = data.position_x
    node.position_y = data.position_y

    await db.commit()
    await db.refresh(node)
    return node.to_dict()


@router.delete("/{workflow_id}/nodes/{node_id}", status_code=204)
async def delete_node(
    workflow_id: str, node_id: str, db: AsyncSession = Depends(get_db)
):
    """Delete a node and its connected edges."""
    stmt = select(Node).where((Node.id == node_id) & (Node.workflow_id == workflow_id))
    result = await db.execute(stmt)
    node = result.scalar_one_or_none()

    if not node:
        raise HTTPException(status_code=404, detail="Node not found")

    # Delete all edges connected to this node first (avoids FK constraint errors)
    edge_stmt = select(Edge).where(
        (Edge.from_node_id == node_id) | (Edge.to_node_id == node_id)
    )
    edges_result = await db.execute(edge_stmt)
    for edge in edges_result.scalars().all():
        await db.delete(edge)

    await db.delete(node)
    await db.commit()


# Edge routes


@router.post("/{workflow_id}/edges", status_code=201)
async def create_edge(
    workflow_id: str, data: EdgeCreate, db: AsyncSession = Depends(get_db)
):
    """Create an edge between two nodes."""
    stmt = select(Workflow).where(Workflow.id == workflow_id)
    result = await db.execute(stmt)
    workflow = result.scalar_one_or_none()

    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    edge = Edge(
        workflow_id=workflow_id,
        from_node_id=data.from_node_id,
        to_node_id=data.to_node_id,
        from_port=data.from_port,
        to_port=data.to_port,
        data_mapping=data.data_mapping,
    )
    db.add(edge)
    await db.commit()
    await db.refresh(edge)
    return edge.to_dict()


@router.delete("/{workflow_id}/edges/{edge_id}", status_code=204)
async def delete_edge(
    workflow_id: str, edge_id: str, db: AsyncSession = Depends(get_db)
):
    """Delete an edge."""
    stmt = select(Edge).where((Edge.id == edge_id) & (Edge.workflow_id == workflow_id))
    result = await db.execute(stmt)
    edge = result.scalar_one_or_none()

    if not edge:
        raise HTTPException(status_code=404, detail="Edge not found")

    await db.delete(edge)
    await db.commit()
