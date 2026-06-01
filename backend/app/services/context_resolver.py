"""
Context Resolver: Evaluates template variables and resolves execution context.
Handles {{input.X}} and {{task_N.output.Y}} variable substitution.
"""

import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class ContextResolver:
    """
    Resolves execution context by substituting template variables.
    Supports:
    - {{input.X}} references to initial workflow inputs
    - {{task_N.output.Y}} references to outputs from prior node executions
    """

    VARIABLE_PATTERN = re.compile(r"\{\{([^}]+)\}\}")

    @staticmethod
    def extract_variables(template: str) -> List[str]:
        """Extract all variable references from a template string."""
        matches = ContextResolver.VARIABLE_PATTERN.findall(template)
        return matches

    @staticmethod
    def resolve_context(
        template: str,
        initial_input: Dict[str, Any],
        execution_history: Dict[str, Any],
    ) -> tuple[str, List[str]]:
        """
        Resolve all variables in a template using execution history.

        Args:
            template: Template string with {{variable}} placeholders
            initial_input: Initial workflow input payload
            execution_history: Dict of node_id -> output from prior executions

        Returns:
            (resolved_template, missing_variables)
        """
        variables = ContextResolver.extract_variables(template)
        resolved = template
        missing_vars = []

        for var in variables:
            value = ContextResolver._resolve_variable(
                var, initial_input, execution_history
            )

            if value is None:
                missing_vars.append(var)
                logger.warning(f"Variable not resolved: {var}")
            else:
                placeholder = "{{" + var + "}}"
                # Unwrap {"text": "..."} wrapper — always inject plain text into prompts
                if isinstance(value, dict) and set(value.keys()) <= {"text"}:
                    serialized = str(value.get("text", ""))
                elif isinstance(value, dict):
                    # For richer dicts, join all string values as plain text
                    parts = [str(v) for v in value.values() if isinstance(v, str)]
                    serialized = "\n".join(parts) if parts else str(value)
                elif isinstance(value, list):
                    serialized = "\n".join(str(i) for i in value)
                else:
                    serialized = str(value)
                resolved = resolved.replace(placeholder, serialized)

        return resolved, missing_vars

    @staticmethod
    def _resolve_variable(
        var: str, initial_input: Dict[str, Any], execution_history: Dict[str, Any]
    ) -> Optional[Any]:
        """
        Resolve a single variable reference.
        Supports:
        - input.X -> initial_input['X']
        - task_N.output.X -> execution_history['task_N']['output']['X']
        """
        parts = var.strip().split(".")

        if parts[0] == "input":
            # {{input.X}} -> initial_input['X']
            current = initial_input
            for part in parts[1:]:
                if isinstance(current, dict):
                    current = current.get(part)
                else:
                    return None
            return current

        # Try execution_history with the first part as key (task_N, slug, or UUID)
        key = parts[0]
        if key in execution_history:
            current = execution_history[key]
            for part in parts[1:]:
                if isinstance(current, dict):
                    # If asking for {{task_N.output}} and the value is {"text": "..."},
                    # return the plain text directly instead of the dict
                    val = current.get(part)
                    if part == "output" and isinstance(val, dict) and list(val.keys()) == ["text"]:
                        return val["text"]
                    current = val
                else:
                    return None
            # If result is {"text": "..."}, unwrap to plain text
            if isinstance(current, dict) and list(current.keys()) == ["text"]:
                return current["text"]
            return current

        return None

    @staticmethod
    def build_resolved_input(
        node_input_variables: List[str],
        initial_input: Dict[str, Any],
        execution_history: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Build a resolved input payload for a node execution.
        Each key in input_variables is resolved independently.
        """
        resolved = {}
        for var_name in node_input_variables:
            # Resolve each variable
            resolved_value = ContextResolver._resolve_variable(
                var_name, initial_input, execution_history
            )
            resolved[var_name] = resolved_value

        return resolved
