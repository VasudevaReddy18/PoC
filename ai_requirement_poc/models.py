"""Data models for the AI Requirement & Test Document Generator.

Defines the typed structure that mirrors the JSON contract the LLM must
return (see prompts.py for the exact schema instructions), plus a validation
helper that turns raw LLM text into a trusted `AnalysisResult` object.

The LLM output is never trusted blindly - `parse_llm_response()` defensively
extracts JSON and validates every required field before the rest of the app
(pdf_generator.py, app.py) is allowed to use it.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List

from pydantic import BaseModel, Field, ValidationError


class ModelValidationError(Exception):
    """Raised when raw LLM text cannot be parsed/validated into the expected
    structure (invalid JSON, missing required fields, wrong types, etc.)."""


class Project(BaseModel):
    """Section 1: Project Information."""

    name: str = "Not specified"
    description: str = "Not specified"
    objective: str = "Not specified"


class Requirement(BaseModel):
    """A single LH requirement with its acceptance criteria."""

    id: str
    type: str
    description: str
    priority: str = "Not specified"
    source: str = "Not specified"
    acceptance_criteria: List[str] = Field(default_factory=list)


class ImpactItem(BaseModel):
    """A single impact analysis entry."""

    id: str
    area: str
    description: str
    impact_type: str = "Not specified"
    risk: str = "Not specified"
    recommended_action: str = "Not specified"


class TestCase(BaseModel):
    """A single test case, traceable to a requirement."""

    id: str
    requirement_id: str
    feature: str = "Not specified"
    scenario: str
    preconditions: List[str] = Field(default_factory=list)
    steps: List[str] = Field(default_factory=list)
    expected_result: str = "Not specified"
    test_type: str = "Not specified"


class AnalysisResult(BaseModel):
    """Top-level structure returned by the LLM.

    All four sections are required keys (they must be present in the JSON),
    though their lists may legitimately be empty when the user's input does
    not support that section (e.g. no impact could be determined).
    """

    project: Project
    requirements: List[Requirement]
    impact_analysis: List[ImpactItem]
    test_cases: List[TestCase]


def _extract_json(raw_text: str) -> str:
    """Best-effort extraction of a JSON object from raw LLM text.

    The LLM is instructed to return ONLY JSON, but this defensively strips
    markdown code fences or stray text the model may still add.
    """
    text = raw_text.strip()

    fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]

    return text


def parse_llm_response(raw_text: str) -> AnalysisResult:
    """Parse and validate raw LLM text into a trusted `AnalysisResult`.

    Raises:
        ModelValidationError: if the text is empty, not valid JSON, or the
            JSON does not match the required structure.
    """
    if not raw_text or not raw_text.strip():
        raise ModelValidationError("The LLM returned an empty response.")

    json_str = _extract_json(raw_text)

    try:
        # strict=False allows literal control characters (e.g. raw newlines)
        # inside JSON string values. Small local LLMs frequently forget to
        # escape multi-line text as \n, which would otherwise be rejected.
        data = json.loads(json_str, strict=False)
    except json.JSONDecodeError as exc:
        raise ModelValidationError(
            f"The LLM response was not valid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ModelValidationError("The LLM response JSON must be an object.")

    try:
        return AnalysisResult.model_validate(data)
    except ValidationError as exc:
        raise ModelValidationError(
            "The LLM response JSON is missing required fields or has the "
            f"wrong structure: {exc}"
        ) from exc
