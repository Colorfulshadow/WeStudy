"""Evidence-generation contract and validators extracted from WeStudy."""
from __future__ import annotations

import re
import unicodedata
from typing import Annotated, Any, Literal, get_args, get_origin

from pydantic import BaseModel, ConfigDict, Field

Text = Annotated[str, Field(min_length=1, max_length=8000)]


Short = Annotated[str, Field(min_length=1, max_length=600)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Hint(StrictModel):
    level: Literal[0, 1, 2, 3, 4, 5]
    kind: Literal["clarification", "calculation", "concept", "method", "answer_exposure"]
    content_md: Text


class Criterion(StrictModel):
    id: Short
    dimension: Literal["method", "condition", "calculation"]
    description: Short
    pass_condition: Short


class Rubric(StrictModel):
    version: Short
    required_conditions: Annotated[list[Short], Field(min_length=1, max_length=12)]
    acceptable_methods: Annotated[list[Short], Field(min_length=1, max_length=10)]
    method_constraints: Annotated[list[Short], Field(max_length=10)]
    criteria: Annotated[list[Criterion], Field(min_length=1, max_length=12)]
    solution_md: Text
    verification_notes: Text


class ExerciseProposal(StrictModel):
    schema_version: Literal["1.1"]
    public_problem_md: Text
    source_type: Literal["original", "adapted", "course"]
    source_evidence_ids: Annotated[list[Short], Field(min_length=1, max_length=100)]
    target_method_ids: Annotated[list[Short], Field(min_length=1, max_length=1)]
    private_rubric: Rubric
    hints: Annotated[list[Hint], Field(min_length=1, max_length=6)]
    conditions_complete: bool
    needs_review: bool


class SourceObservation(StrictModel):
    evidence_id: Short
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    text: Text
    uncertain: bool


class EvidenceExerciseProposal(StrictModel):
    schema_version: Literal["1.0"]
    status: Literal["ready", "blocked"]
    observations: Annotated[list[SourceObservation], Field(min_length=1, max_length=100)]
    reason: Short
    exercise: ExerciseProposal | None


def _models(annotation: Any) -> list[type[BaseModel]]:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return [m for arg in get_args(annotation) for m in _models(arg)]


def _element(annotation: Any) -> Any:
    """The item annotation of a list field (inside Optional/Annotated), else None."""
    if get_origin(annotation) in (list, tuple):
        args = get_args(annotation)
        return args[0] if args else None
    for arg in get_args(annotation):
        found = _element(arg)
        if found is not None:
            return found
    return None


def prune_extra(model: type[BaseModel], value: Any) -> Any:
    """Drop *empty* keys a model reply adds that the contract does not define (D99).

    Models occasionally add a harmless empty field such as
    `private_rubric.verification_notes_extra: ""`; the strict contract would reject the
    whole paid reply. Only undeclared keys with an empty value ("", null, [], {}) are
    removed, at every nested model level. An undeclared key with content (for example a
    claimed `verified: true` or `mark_mastered: true`) is kept so validation still rejects
    the reply; declared values are never changed.
    """
    if not isinstance(value, dict):
        return value
    declared = {field.alias or name for name, field in model.model_fields.items()}
    result: dict[str, Any] = {
        key: item
        for key, item in value.items()
        if key not in declared and item not in ("", None, [], {})
    }
    for name, field in model.model_fields.items():
        key = field.alias or name
        if key not in value:
            continue
        item = value[key]
        nested = _models(field.annotation)
        if isinstance(item, dict) and len(nested) == 1:
            item = prune_extra(nested[0], item)
        elif isinstance(item, list):
            element = _models(_element(field.annotation))
            if len(element) == 1:
                item = [prune_extra(element[0], entry) for entry in item]
        result[key] = item
    return result


_DASHES = str.maketrans(dict.fromkeys("‐‑‒–—−﹣", "-"))


def _comparable(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).translate(_DASHES))


def quoted(excerpt: str, source: str) -> bool:
    """Whether `excerpt` is quoted from `source`, ignoring whitespace, Unicode
    compatibility forms and minus/dash variants (D112).

    Models copy a step with its line break turned into a space, spaces dropped, `u2`
    written as `u₂`, `，` as `,` or `−` as `-`. Those quotes carry the same characters and
    were wrongly rejected as invented. Any differing digit, letter or operator is still
    rejected.
    """
    return _comparable(excerpt) in _comparable(source)


def validate_exercise(
    raw: dict[str, Any], source_ids: set[str], method_id: str
) -> ExerciseProposal:
    doc = ExerciseProposal.model_validate(prune_extra(ExerciseProposal, raw))
    rubric = doc.private_rubric
    if doc.needs_review or not doc.conditions_complete:
        raise ValueError("exercise_needs_review")
    if doc.target_method_ids != [method_id] or not set(doc.source_evidence_ids) <= source_ids:
        raise ValueError("exercise_scope")
    if any(
        not quoted(condition, doc.public_problem_md) for condition in rubric.required_conditions
    ):
        raise ValueError("missing_public_condition")
    if len({c.id for c in rubric.criteria}) != len(rubric.criteria) or not any(
        c.dimension == "method" for c in rubric.criteria
    ):
        raise ValueError("invalid_criteria")
    if rubric.solution_md in doc.public_problem_md or re.search(
        r"<!--|<\s*(?:script|details|div|span|style|input)\b", doc.public_problem_md, re.I
    ):
        raise ValueError("public_answer")
    levels = [h.level for h in doc.hints]
    if levels != sorted(set(levels)) or any(
        (h.level == 5) != (h.kind == "answer_exposure") for h in doc.hints
    ):
        raise ValueError("hint_order")
    if any(rubric.solution_md in h.content_md for h in doc.hints if h.level < 5):
        raise ValueError("hint_answer")
    return doc


def validate_evidence_exercise(
    raw: dict[str, Any],
    sources: list[dict[str, Any]],
    visuals: list[dict[str, Any]],
    method_id: str,
) -> EvidenceExerciseProposal:
    result = EvidenceExerciseProposal.model_validate(prune_extra(EvidenceExerciseProposal, raw))
    expected = {s["id"]: s["sha256"] for s in visuals}
    if (
        len(result.observations) != len(expected)
        or {o.evidence_id: o.sha256 for o in result.observations} != expected
    ):
        raise ValueError("exercise_visual_scope")
    if (
        result.status == "blocked"
        or any(o.uncertain for o in result.observations)
        or result.exercise is None
        or result.exercise.needs_review
        or not result.exercise.conditions_complete
    ):
        raise ValueError("exercise_evidence_unclear")
    doc = validate_exercise(
        result.exercise.model_dump(), {s["id"] for s in sources} | expected.keys(), method_id
    )
    if not expected.keys() <= set(doc.source_evidence_ids):
        raise ValueError("exercise_visual_omitted")
    if len(doc.source_evidence_ids) != len(set(doc.source_evidence_ids)):
        raise ValueError("exercise_duplicate_source")
    if re.search(
        r"<!--|<\s*/?\s*[a-z][^>]*>|!\[|\]\s*\(|\]\s*\[|(?m:^\s*\[[^\]]+\]:)|(?:https?|data|file):",
        doc.public_problem_md,
        re.I,
    ):
        raise ValueError("exercise_embedded_content")
    return result
