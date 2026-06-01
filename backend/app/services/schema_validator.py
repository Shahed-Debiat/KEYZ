"""
Schema Validator: Validates LLM outputs against JSON schemas and provides error feedback.
Handles schema mismatches and generates corrective prompts for retries.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

try:
    from jsonschema import ValidationError, validate
except ImportError:
    raise ImportError(
        "jsonschema required for schema validation. Install with: pip install jsonschema"
    )

logger = logging.getLogger(__name__)


class ValidationErrorDetail:
    """Details about a single schema validation error."""

    def __init__(self, path: List[str], message: str, validator: str, value: Any):
        self.path = path
        self.message = message
        self.validator = validator
        self.value = value

    def to_dict(self):
        return {
            "path": ".".join(self.path),
            "message": self.message,
            "validator": self.validator,
            "value": str(self.value)[:100],  # Truncate for display
        }


class SchemaValidator:
    """
    Validates structured outputs against JSON schemas.
    Supports self-healing by generating corrective prompts.
    """

    @staticmethod
    def _strip_fences(raw: str) -> str:
        """Strip markdown code fences (```json ... ```) from LLM output."""
        s = raw.strip()
        if s.startswith("```"):
            # Remove the opening fence line (```json or ```)
            s = s.split("\n", 1)[1] if "\n" in s else s[3:]
            # Remove the closing fence
            if s.rstrip().endswith("```"):
                s = s.rstrip()[:-3]
        return s.strip()

    @staticmethod
    def validate(
        raw_output: str, schema: Optional[Dict[str, Any]]
    ) -> Tuple[Optional[Dict[str, Any]], List[ValidationErrorDetail]]:
        """
        Validate raw LLM output against a schema.

        Args:
            raw_output: Raw string output from LLM
            schema: JSON schema for validation (if None, no validation)

        Returns:
            (parsed_object, validation_errors)
            - parsed_object: Parsed JSON if valid, None if parsing fails
            - validation_errors: List of ValidationErrorDetail
        """
        # Strip markdown fences before JSON parsing
        cleaned = SchemaValidator._strip_fences(raw_output)

        if schema is None:
            # No schema — accept output as-is (plain text or JSON, doesn't matter)
            try:
                obj = json.loads(cleaned)
                return obj, []
            except json.JSONDecodeError:
                # Plain text output is perfectly valid when there's no schema
                return {"text": raw_output}, []

        # Attempt to parse JSON
        try:
            obj = json.loads(cleaned)
        except json.JSONDecodeError as e:
            logger.error(f"JSON parsing error: {e}")
            return None, [
                ValidationErrorDetail(
                    path=[],
                    message=f"Invalid JSON: {str(e)}",
                    validator="json_parse",
                    value=raw_output[:100],
                )
            ]

        # Validate against schema
        errors = []
        try:
            validate(instance=obj, schema=schema)
        except ValidationError as e:
            # Collect all validation errors
            errors = SchemaValidator._collect_validation_errors(e)

        if errors:
            logger.warning(f"Schema validation failed with {len(errors)} error(s)")
            return None, errors
        else:
            logger.info("Schema validation passed")
            return obj, []

    @staticmethod
    def _collect_validation_errors(exc: ValidationError) -> List[ValidationErrorDetail]:
        """Recursively collect validation errors from jsonschema exceptions."""
        errors = []
        path = list(exc.path)
        errors.append(
            ValidationErrorDetail(
                path=path,
                message=exc.message,
                validator=exc.validator,
                value=exc.instance,
            )
        )

        # Process sub-errors
        for suberror in exc.context:
            errors.extend(SchemaValidator._collect_validation_errors(suberror))

        return errors

    @staticmethod
    def generate_corrective_prompt(
        original_prompt: str,
        raw_output: str,
        validation_errors: List[ValidationErrorDetail],
        schema: Optional[Dict[str, Any]],
    ) -> str:
        """
        Generate a corrective prompt to fix validation failures.
        Provides the LLM with specific error information to retry.

        Args:
            original_prompt: The original prompt that was used
            raw_output: The raw output that failed validation
            validation_errors: List of validation errors
            schema: The schema that was violated

        Returns:
            A prompt instructing the LLM to fix the output
        """
        error_summary = "\n".join(
            [f"- {e.message} (at {e.path or 'root'})" for e in validation_errors]
        )

        corrective_prompt = f"""RETRY: The previous response did not match the required output format.

ORIGINAL PROMPT:
{original_prompt}

YOUR PREVIOUS RESPONSE (which was invalid):
{raw_output}

ERRORS WITH YOUR RESPONSE:
{error_summary}

REQUIRED FORMAT (JSON Schema):
{json.dumps(schema, indent=2)}

INSTRUCTIONS:
1. Analyze the errors above carefully
2. Ensure your response is valid JSON
3. Match ALL requirements of the schema
4. Return ONLY the JSON object, no additional text
5. Use exact enum values where specified

Try again and return a corrected JSON response:"""

        return corrective_prompt

    @staticmethod
    def is_recoverable(validation_errors: List[ValidationErrorDetail]) -> bool:
        """
        Determine if validation errors are recoverable (can retry).
        Non-recoverable might be things like schema mismatch or fundamental issues.
        """
        # Most validation errors are recoverable by retrying with corrective prompt
        return len(validation_errors) > 0
