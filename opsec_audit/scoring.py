"""Turns checklist answers into scores, weaknesses and recommendations.

Everything here is a pure function of the answers: nothing is stored or sent.
The scoring rules are described in docs/scoring.md.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from .catalog import AttackPath, Catalog, Question

ANSWER_RISK: dict[str, float | None] = {"yes": 0.0, "partial": 0.5, "no": 1.0, "na": None}
"""Risk contributed by each answer. ``None`` leaves the question out of the score."""

CRITICAL_WEIGHT = 5
CRITICAL_CAP = 69
"""A 'no' on a critical control stops the overall score from rising above this."""

PROVISIONAL_BELOW = 0.6
"""Results are marked provisional until this share of questions is answered."""

RISK_LEVELS = ((85, "Low", "good"), (70, "Moderate", "warning"), (45, "High", "serious"), (0, "Severe", "critical"))
PRIORITIES = ((3.5, "Do first"), (2.0, "Do next"), (0.0, "When you can"))


class AnswerError(ValueError):
    """The submitted answers cannot be scored."""


@dataclass(frozen=True)
class CategoryResult:
    id: str
    name: str
    score: int | None
    answered: int
    total: int
    level: str
    status: str


@dataclass(frozen=True)
class Recommendation:
    question_id: str
    category: str
    weakness: str
    why: str
    fix: str
    steps: tuple[str, ...]
    effort: int
    answer: str
    impact: float
    priority: str


@dataclass(frozen=True)
class PathResult:
    id: str
    name: str
    severity: str
    description: str
    contributing: tuple[str, ...]


@dataclass(frozen=True)
class Assessment:
    profile: str
    profile_name: str
    score: int | None
    level: str
    status: str
    capped: bool
    provisional: bool
    answered: int
    total: int
    strengths: int
    categories: tuple[CategoryResult, ...]
    attack_paths: tuple[PathResult, ...]
    recommendations: tuple[Recommendation, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_answers(catalog: Catalog, answers: Any) -> dict[str, str]:
    """Return clean answers, or raise :class:`AnswerError`."""
    if not isinstance(answers, Mapping):
        raise AnswerError("Answers must be an object of question id to answer")
    clean: dict[str, str] = {}
    for question_id, answer in answers.items():
        if question_id not in catalog.questions:
            raise AnswerError("Answers include an unknown question")
        if not isinstance(answer, str) or answer not in ANSWER_RISK:
            raise AnswerError(f"Answer for {question_id} must be yes, partial, no or na")
        clean[question_id] = answer
    return clean


def risk_level(score: int | None) -> tuple[str, str]:
    """Return the label and status colour name for a score."""
    if score is None:
        return "Not scored", "none"
    return next((label, status) for floor, label, status in RISK_LEVELS if score >= floor)


def _weighted_score(items: list[tuple[float, float]]) -> int | None:
    """Score (weight, risk) pairs from 0, all risk, to 100, no risk."""
    total = sum(weight for weight, _ in items)
    if not total:
        return None
    return round(100 * (1 - sum(weight * risk for weight, risk in items) / total))


def _match_path(path: AttackPath, risks: Mapping[str, float]) -> tuple[str, ...] | None:
    """Return the contributing questions when every condition of the path is met."""
    weak = {qid for qid, risk in risks.items() if risk > 0}
    if not weak.issuperset(path.all):
        return None
    matched_any = [qid for qid in path.any if qid in weak]
    if path.any and not matched_any:
        return None
    return (*path.all, *matched_any)


def _recommend(question: Question, answer: str, risk: float, emphasis: float) -> Recommendation:
    impact = round(question.weight * risk * emphasis, 2)
    priority = next(label for floor, label in PRIORITIES if impact >= floor)
    return Recommendation(
        question_id=question.id,
        category=question.category,
        weakness=question.weakness,
        why=question.why,
        fix=question.fix,
        steps=question.steps,
        effort=question.effort,
        answer=answer,
        impact=impact,
        priority=priority,
    )


def assess(catalog: Catalog, answers: Any, profile_id: str = "everyday") -> Assessment:
    """Score a set of answers for the given profile."""
    profile = catalog.profiles.get(profile_id) if isinstance(profile_id, str) else None
    if profile is None:
        raise AnswerError("Unknown profile")
    clean = validate_answers(catalog, answers)
    risks = {qid: risk for qid, answer in clean.items() if (risk := ANSWER_RISK[answer]) is not None}

    def weight_of(question: Question) -> float:
        return question.weight * profile.emphasis.get(question.category, 1.0)

    categories = []
    for category in catalog.categories.values():
        questions = [q for q in catalog.questions.values() if q.category == category.id]
        score = _weighted_score([(weight_of(q), risks[q.id]) for q in questions if q.id in risks])
        level, status = risk_level(score)
        categories.append(
            CategoryResult(
                id=category.id,
                name=category.name,
                score=score,
                answered=sum(q.id in clean for q in questions),
                total=len(questions),
                level=level,
                status=status,
            )
        )

    overall = _weighted_score([(weight_of(catalog.questions[qid]), risk) for qid, risk in risks.items()])
    has_critical_gap = any(
        risk == 1.0 and catalog.questions[qid].weight == CRITICAL_WEIGHT for qid, risk in risks.items()
    )
    capped = overall is not None and has_critical_gap and overall > CRITICAL_CAP
    if capped:
        overall = CRITICAL_CAP
    level, status = risk_level(overall)

    recommendations = [
        _recommend(
            catalog.questions[qid],
            clean[qid],
            risk,
            profile.emphasis.get(catalog.questions[qid].category, 1.0),
        )
        for qid, risk in risks.items()
        if risk > 0
    ]
    recommendations.sort(key=lambda r: (-r.impact, r.effort, r.question_id))

    paths = [
        PathResult(path.id, path.name, path.severity, path.description, contributing)
        for path in catalog.attack_paths
        if (contributing := _match_path(path, risks))
    ]
    severity_order = {"critical": 0, "serious": 1, "warning": 2}
    paths.sort(key=lambda p: severity_order.get(p.severity, 3))

    return Assessment(
        profile=profile.id,
        profile_name=profile.name,
        score=overall,
        level=level,
        status=status,
        capped=capped,
        provisional=len(clean) < PROVISIONAL_BELOW * len(catalog.questions),
        answered=len(clean),
        total=len(catalog.questions),
        strengths=sum(risk == 0 for risk in risks.values()),
        categories=tuple(categories),
        attack_paths=tuple(paths),
        recommendations=tuple(recommendations),
    )
