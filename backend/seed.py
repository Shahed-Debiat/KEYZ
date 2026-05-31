"""
Seed demo workflows into the database for testing and demonstration.
Creates multi-step chains that showcase parallel execution, schema validation, and retries.
"""

import asyncio
import logging

from app.database import async_session, init_db
from app.models import Edge, Node, Workflow

logger = logging.getLogger(__name__)

DEMO_WORKFLOWS = [
    # -------------------------------------------------------------------------
    # Workflow 1: Content Pipeline (sequential, 3 nodes)
    # -------------------------------------------------------------------------
    {
        "name": "Chain 1 — Content Pipeline",
        "description": "A 3-step sequential pipeline: Summarize → Classify → Format Report",
        "nodes": [
            {
                "name": "Summarize",
                "prompt_template": "Summarize the following text in 2-3 sentences:\n\n{{input.text}}",
                "input_variables": ["input.text"],
                "output_schema": {
                    "type": "object",
                    "properties": {"summary": {"type": "string"}},
                    "required": ["summary"],
                },
                "position_x": 100,
                "position_y": 200,
            },
            {
                "name": "Classify",
                "prompt_template": (
                    "Classify this summary into exactly one category.\n"
                    "Summary: {{task_1.output.summary}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": ["task_1.output.summary"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "category": {
                            "type": "string",
                            "enum": ["tech", "business", "science", "other"],
                        }
                    },
                    "required": ["category"],
                },
                "position_x": 420,
                "position_y": 200,
            },
            {
                "name": "Format Report",
                "prompt_template": (
                    "Create a final report.\n"
                    "Original text: {{input.text}}\n"
                    "Category: {{task_2.output.category}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": ["input.text", "task_2.output.category"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "report": {"type": "string"},
                        "confidence": {
                            "type": "integer",
                            "minimum": 0,
                            "maximum": 100,
                        },
                    },
                    "required": ["report", "confidence"],
                },
                "position_x": 740,
                "position_y": 200,
            },
        ],
        "edge_pairs": [(0, 1), (1, 2)],
    },
    # -------------------------------------------------------------------------
    # Workflow 2: Bug Report Triage (sequential, 2 nodes, strict enum)
    # -------------------------------------------------------------------------
    {
        "name": "Chain 2 — Bug Report Triage",
        "description": "Triage a bug report then generate an escalation action plan",
        "nodes": [
            {
                "name": "Triage",
                "prompt_template": (
                    "You are a bug triage system. Analyze this bug report and classify its severity.\n\n"
                    "Bug report: {{input.text}}\n\n"
                    "You MUST respond with valid JSON. "
                    'The severity field MUST be one of exactly: "CRITICAL", "HIGH", "MEDIUM", "LOW" (uppercase only).'
                ),
                "input_variables": ["input.text"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "severity": {
                            "type": "string",
                            "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                        },
                        "component": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                    "required": ["severity", "component", "reason"],
                },
                "max_retries": 3,
                "retry_delay": 2,
                "position_x": 100,
                "position_y": 200,
            },
            {
                "name": "Escalate",
                "prompt_template": (
                    "Based on this triage result, generate an escalation action plan.\n"
                    "Severity: {{task_1.output.severity}}\n"
                    "Component: {{task_1.output.component}}\n"
                    "Reason: {{task_1.output.reason}}"
                ),
                "input_variables": [
                    "task_1.output.severity",
                    "task_1.output.component",
                ],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string"},
                        "escalated": {"type": "boolean"},
                        "notify_team": {"type": "string"},
                    },
                    "required": ["action", "escalated"],
                },
                "position_x": 420,
                "position_y": 200,
            },
        ],
        "edge_pairs": [(0, 1)],
    },
    # -------------------------------------------------------------------------
    # Workflow 3: Hospitality Review Analysis (sequential, 3 nodes)
    # -------------------------------------------------------------------------
    {
        "name": "Chain 3 — Hospitality Review Analysis",
        "description": "Analyze a hotel review: Extract Sentiment → Identify Issues → Generate Response",
        "nodes": [
            {
                "name": "Extract Sentiment",
                "prompt_template": (
                    "Analyze this hotel review and extract sentiment data.\n\n"
                    "Review: {{input.text}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": ["input.text"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "overall_sentiment": {
                            "type": "string",
                            "enum": ["positive", "neutral", "negative"],
                        },
                        "score": {"type": "integer", "minimum": 1, "maximum": 10},
                        "key_themes": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                    "required": ["overall_sentiment", "score", "key_themes"],
                },
                "position_x": 100,
                "position_y": 200,
            },
            {
                "name": "Identify Issues",
                "prompt_template": (
                    "Based on this sentiment analysis, identify specific operational issues.\n"
                    "Sentiment: {{task_1.output.overall_sentiment}}\n"
                    "Score: {{task_1.output.score}}\n"
                    "Themes: {{task_1.output.key_themes}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": [
                    "task_1.output.overall_sentiment",
                    "task_1.output.key_themes",
                ],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "issues": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "priority": {
                            "type": "string",
                            "enum": ["urgent", "normal", "low"],
                        },
                    },
                    "required": ["issues", "priority"],
                },
                "position_x": 420,
                "position_y": 200,
            },
            {
                "name": "Generate Response",
                "prompt_template": (
                    "Draft a professional hotel management response to this review.\n"
                    "Original review: {{input.text}}\n"
                    "Issues identified: {{task_2.output.issues}}\n"
                    "Priority: {{task_2.output.priority}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": ["input.text", "task_2.output.issues"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "response_draft": {"type": "string"},
                        "follow_up_required": {"type": "boolean"},
                    },
                    "required": ["response_draft", "follow_up_required"],
                },
                "position_x": 740,
                "position_y": 200,
            },
        ],
        "edge_pairs": [(0, 1), (1, 2)],
    },
    # -------------------------------------------------------------------------
    # Workflow 4: Competitive Feature Analysis (parallel fan-in, 3 nodes)
    # -------------------------------------------------------------------------
    {
        "name": "Chain 4 — Competitive Feature Analysis",
        "description": "Analyze two products in parallel then merge into a competitive summary",
        "nodes": [
            {
                "name": "Analyze Product A",
                "prompt_template": (
                    "Analyze the features and strengths of Product A described below.\n\n"
                    "Product A description: {{input.text}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": ["input.text"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "features": {"type": "array", "items": {"type": "string"}},
                        "strengths": {"type": "array", "items": {"type": "string"}},
                        "market_position": {"type": "string"},
                    },
                    "required": ["features", "strengths", "market_position"],
                },
                "position_x": 100,
                "position_y": 80,
            },
            {
                "name": "Analyze Product B",
                "prompt_template": (
                    "Analyze the features and strengths of Product B described below.\n\n"
                    "Product B description: {{input.text}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": ["input.text"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "features": {"type": "array", "items": {"type": "string"}},
                        "strengths": {"type": "array", "items": {"type": "string"}},
                        "market_position": {"type": "string"},
                    },
                    "required": ["features", "strengths", "market_position"],
                },
                "position_x": 100,
                "position_y": 380,
            },
            {
                "name": "Merge & Compare",
                "prompt_template": (
                    "Compare these two product analyses and produce a competitive summary.\n\n"
                    "Product A analysis:\n"
                    "- Features: {{task_1.output.features}}\n"
                    "- Strengths: {{task_1.output.strengths}}\n"
                    "- Position: {{task_1.output.market_position}}\n\n"
                    "Product B analysis:\n"
                    "- Features: {{task_2.output.features}}\n"
                    "- Strengths: {{task_2.output.strengths}}\n"
                    "- Position: {{task_2.output.market_position}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": [
                    "task_1.output.features",
                    "task_2.output.features",
                ],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "winner": {"type": "string"},
                        "comparison_summary": {"type": "string"},
                        "recommendation": {"type": "string"},
                    },
                    "required": ["winner", "comparison_summary", "recommendation"],
                },
                "position_x": 500,
                "position_y": 230,
            },
        ],
        # Parallel fan-in: Node1 → Node3, Node2 → Node3
        "edge_pairs": [(0, 2), (1, 2)],
    },
    # -------------------------------------------------------------------------
    # Workflow 5: Multi-Hop Context Test (4 nodes)
    # -------------------------------------------------------------------------
    {
        "name": "Chain 5 — Multi-Hop Context Test",
        "description": "4-node chain that tests multi-hop context chaining across all steps",
        "nodes": [
            {
                "name": "Extract Data",
                "prompt_template": (
                    "Extract structured data from this text.\n\n"
                    "Text: {{input.text}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": ["input.text"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "entities": {"type": "array", "items": {"type": "string"}},
                        "decisions": {"type": "array", "items": {"type": "string"}},
                        "date": {"type": "string"},
                    },
                    "required": ["entities", "decisions"],
                },
                "position_x": 80,
                "position_y": 200,
            },
            {
                "name": "Validate Data",
                "prompt_template": (
                    "Validate and clean this extracted data.\n"
                    "Entities: {{task_1.output.entities}}\n"
                    "Decisions: {{task_1.output.decisions}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": [
                    "task_1.output.entities",
                    "task_1.output.decisions",
                ],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "valid": {"type": "boolean"},
                        "cleaned_entities": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "cleaned_decisions": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                    "required": ["valid", "cleaned_entities", "cleaned_decisions"],
                },
                "position_x": 340,
                "position_y": 200,
            },
            {
                "name": "Summarize Decisions",
                "prompt_template": (
                    "Summarize the validated decisions.\n"
                    "Decisions: {{task_2.output.cleaned_decisions}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": ["task_2.output.cleaned_decisions"],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "summary": {"type": "string"},
                        "count": {"type": "integer"},
                    },
                    "required": ["summary", "count"],
                },
                "position_x": 600,
                "position_y": 200,
            },
            {
                "name": "Final Report",
                "prompt_template": (
                    "Generate a final report using data from all previous steps.\n"
                    "Original entities (from step 1): {{task_1.output.entities}}\n"
                    "Validation passed: {{task_2.output.valid}}\n"
                    "Decision summary: {{task_3.output.summary}}\n"
                    "Decision count: {{task_3.output.count}}\n\n"
                    "Respond with JSON only."
                ),
                "input_variables": [
                    "task_1.output.entities",
                    "task_2.output.valid",
                    "task_3.output.summary",
                ],
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "final_report": {"type": "string"},
                        "total_entities": {"type": "integer"},
                        "total_decisions": {"type": "integer"},
                    },
                    "required": [
                        "final_report",
                        "total_entities",
                        "total_decisions",
                    ],
                },
                "position_x": 860,
                "position_y": 200,
            },
        ],
        "edge_pairs": [(0, 1), (1, 2), (2, 3)],
    },
]


async def seed():
    """Create demo workflows in the database."""
    await init_db()

    async with async_session() as session:
        for wf_data in DEMO_WORKFLOWS:
            # Create workflow
            wf = Workflow(
                name=wf_data["name"],
                description=wf_data["description"],
                definition={"nodes": [], "edges": []},
            )
            session.add(wf)
            await session.flush()

            # Create nodes
            saved_nodes = []
            for node_data in wf_data["nodes"]:
                node = Node(
                    workflow_id=wf.id,
                    name=node_data["name"],
                    node_type="prompt",
                    prompt_template=node_data["prompt_template"],
                    input_variables=node_data.get("input_variables", []),
                    output_schema=node_data.get("output_schema"),
                    model=node_data.get("model", "gpt-4"),
                    temperature=node_data.get("temperature", 70),
                    max_tokens=node_data.get("max_tokens", 2000),
                    max_retries=node_data.get("max_retries", 3),
                    retry_delay=node_data.get("retry_delay", 5),
                    position_x=node_data["position_x"],
                    position_y=node_data["position_y"],
                )
                session.add(node)
                await session.flush()
                saved_nodes.append(node)

            # Create edges
            for from_idx, to_idx in wf_data["edge_pairs"]:
                edge = Edge(
                    workflow_id=wf.id,
                    from_node_id=saved_nodes[from_idx].id,
                    to_node_id=saved_nodes[to_idx].id,
                )
                session.add(edge)

            logger.info(
                f"✅ Created workflow: {wf.name} "
                f"({len(saved_nodes)} nodes, {len(wf_data['edge_pairs'])} edges)"
            )

        await session.commit()

    print(f"Seeded {len(DEMO_WORKFLOWS)} demo workflows")
    logger.info(f"🌱 Seeded {len(DEMO_WORKFLOWS)} demo workflows")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(seed())
