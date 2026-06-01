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


class GenerateWorkflowRequest(BaseModel):
    description: str
    model: str = "gpt-4o"


@router.post("/generate", status_code=201)
async def generate_workflow(
    data: GenerateWorkflowRequest, db: AsyncSession = Depends(get_db)
):
    """Generate a complete workflow (nodes + edges) from a natural language description using AI."""
    import json
    import os

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY is not set. Set it as an environment variable and restart the backend.",
        )

    meta_prompt = f"""You are a workflow architect for an LLM pipeline orchestration system.
Design a multi-step sequential LLM workflow based on the user description below.

RULES:
- Nodes execute sequentially (node 1 first, then node 2 uses node 1's output, etc.)
- Use {{{{input.text}}}} to reference the user's initial text input
- Use {{{{task_N.output}}}} to reference the full JSON output of node N (1-indexed)
- Use {{{{task_N.output.fieldname}}}} to access a specific field from node N's output
- Every prompt must end with: "Return ONLY valid JSON matching the schema. No markdown, no extra text."
- output_schema must be a valid JSON Schema object with "type": "object"
- Include "required" array in each output_schema
- Position nodes 320px apart horizontally starting at x=100, all at y=200

Return ONLY a valid JSON object — no markdown fences, no explanation:
{{
  "name": "Workflow name",
  "nodes": [
    {{
      "name": "Step name",
      "prompt_template": "...",
      "output_schema": {{"type": "object", "required": ["field"], "properties": {{"field": {{"type": "string"}}}}}},
      "position_x": 100,
      "position_y": 200
    }}
  ],
  "edges": [[0, 1], [1, 2]]
}}

USER DESCRIPTION: {data.description}"""

    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=api_key)
        response = await client.chat.completions.create(
            model=data.model,
            messages=[{"role": "user", "content": meta_prompt}],
            temperature=0.3,
        )
        raw = response.choices[0].message.content or ""
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {e}")

    # Strip markdown fences if the model wrapped the JSON
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
        if cleaned.rstrip().endswith("```"):
            cleaned = cleaned.rstrip()[:-3]

    try:
        wf_def = json.loads(cleaned)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Could not parse AI response as JSON: {e}\n\nRaw response:\n{raw[:500]}",
        )

    # Create workflow
    workflow = Workflow(
        name=wf_def.get("name", "AI Generated Workflow"),
        description=f"Generated from: {data.description}",
        definition={},
    )
    db.add(workflow)
    await db.flush()

    # Create nodes
    node_objs: List[Node] = []
    for node_def in wf_def.get("nodes", []):
        node = Node(
            workflow_id=workflow.id,
            name=node_def.get("name", "Node"),
            prompt_template=node_def.get("prompt_template", ""),
            output_schema=node_def.get("output_schema"),
            input_variables=[],
            position_x=int(node_def.get("position_x", 100 + len(node_objs) * 320)),
            position_y=int(node_def.get("position_y", 200)),
        )
        db.add(node)
        node_objs.append(node)
    await db.flush()

    # Create edges
    for pair in wf_def.get("edges", []):
        from_idx, to_idx = int(pair[0]), int(pair[1])
        if 0 <= from_idx < len(node_objs) and 0 <= to_idx < len(node_objs):
            edge = Edge(
                workflow_id=workflow.id,
                from_node_id=node_objs[from_idx].id,
                to_node_id=node_objs[to_idx].id,
            )
            db.add(edge)

    await db.commit()

    # Return full workflow with nodes + edges (same shape as GET /{workflow_id})
    from sqlalchemy.orm import selectinload

    stmt = (
        select(Workflow)
        .where(Workflow.id == workflow.id)
        .options(selectinload(Workflow.nodes), selectinload(Workflow.edges))
    )
    result = await db.execute(stmt)
    wf = result.scalar_one()
    return {
        **wf.to_dict(),
        "nodes": [n.to_dict() for n in wf.nodes],
        "edges": [e.to_dict() for e in wf.edges],
    }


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


# ── Schema generation ────────────────────────────────────────────────────────

class GenerateSchemaRequest(BaseModel):
    prompt_template: str

@router.post("/{workflow_id}/nodes/generate-schema")
async def generate_node_schema(workflow_id: str, data: GenerateSchemaRequest):
    """
    Given a prompt template, use AI to infer the output JSON schema and
    extract input_variables automatically.
    """
    import json, os, re
    from app.services.context_resolver import ContextResolver

    # Auto-extract variables from template
    input_variables = ContextResolver.extract_variables(data.prompt_template)

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        # Return empty schema so UI still works without API key
        return {"output_schema": None, "input_variables": input_variables}

    meta_prompt = f"""You are a JSON Schema expert for an LLM workflow orchestration system.

A user has written the following prompt template for one node in a pipeline:

---
{data.prompt_template}
---

Your job: infer the exact JSON Schema that the LLM response should conform to.

Rules:
- Root type must always be "object"
- Every field the prompt asks the LLM to return must appear in "properties" AND "required"
- Use "type": "string" for any text output (summaries, descriptions, answers, songs, reports, etc.) — NEVER use array for text output
- Use "type": "array" ONLY when the prompt explicitly asks for a LIST of items (e.g. "return a list of...")
- Use "type": "number" or "integer" for numeric fields, "type": "boolean" for yes/no fields
- Do NOT add "minLength", "minimum", "maximum", or other validation constraints
- Do NOT add "$schema", "title", "description", or "default" keys
- Do NOT add fields not explicitly mentioned in the prompt
- Keep the schema as simple as possible

Return ONLY a valid JSON Schema object — no markdown fences, no explanation."""

    try:
        from openai import AsyncOpenAI
        base_url = os.getenv("OPENAI_BASE_URL", "")
        if not base_url and api_key.startswith("sk-or-"):
            base_url = "https://openrouter.ai/api/v1"
        kwargs = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        client = AsyncOpenAI(**kwargs)

        resp = await client.chat.completions.create(
            model="openai/gpt-4o-mini" if base_url else "gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a JSON Schema expert. Return only raw JSON."},
                {"role": "user", "content": meta_prompt},
            ],
            temperature=0,
            max_tokens=1000,
        )
        raw = resp.choices[0].message.content or ""
        # Strip fences
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
            if raw.rstrip().endswith("```"):
                raw = raw.rstrip()[:-3]
        schema = json.loads(raw.strip())
    except Exception as e:
        schema = None

    return {"output_schema": schema, "input_variables": input_variables}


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
