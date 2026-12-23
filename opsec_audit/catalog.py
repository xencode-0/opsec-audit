"""Loads and validates the checklist that drives the assessment."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any


class CatalogError(ValueError):
    """The checklist file is malformed or refers to something that does not exist."""


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    summary: str
    emphasis: dict[str, float]


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    summary: str


@dataclass(frozen=True)
class Question:
    id: str
    category: str
    weight: int
    effort: int
    text: str
    weakness: str
    why: str
    fix: str
    steps: tuple[str, ...]


@dataclass(frozen=True)
class AttackPath:
    """A combination of weaknesses that is worse than its parts."""

    id: str
    name: str
    severity: str
    all: tuple[str, ...]
    any: tuple[str, ...]
    description: str


@dataclass(frozen=True)
class Catalog:
    version: str
    profiles: dict[str, Profile]
    categories: dict[str, Category]
    questions: dict[str, Question]
    attack_paths: tuple[AttackPath, ...]


def parse_catalog(raw: dict[str, Any]) -> Catalog:
    """Build a catalog from decoded JSON, rejecting broken cross-references."""
    try:
        profiles = {p["id"]: Profile(**p) for p in raw["profiles"]}
        categories = {c["id"]: Category(**c) for c in raw["categories"]}
        questions = {
            q["id"]: Question(**{**q, "steps": tuple(q["steps"])}) for q in raw["questions"]
        }
        paths = tuple(
            AttackPath(**{**p, "all": tuple(p["all"]), "any": tuple(p["any"])})
            for p in raw["attack_paths"]
        )
        version = str(raw["version"])
    except (KeyError, TypeError) as exc:
        raise CatalogError(f"Checklist entry is incomplete: {exc}") from exc

    if len(questions) != len(raw["questions"]):
        raise CatalogError("Question ids must be unique")
    for question in questions.values():
        if question.category not in categories:
            raise CatalogError(f"{question.id} uses unknown category {question.category!r}")
        if not 1 <= question.weight <= 5:
            raise CatalogError(f"{question.id} needs a weight between 1 and 5")
    for profile in profiles.values():
        if unknown := set(profile.emphasis) - set(categories):
            raise CatalogError(f"Profile {profile.id} emphasises unknown {sorted(unknown)}")
    for path in paths:
        if unknown := set(path.all + path.any) - set(questions):
            raise CatalogError(f"Attack path {path.id} uses unknown {sorted(unknown)}")
    return Catalog(version, profiles, categories, questions, paths)


@lru_cache(maxsize=1)
def load_catalog() -> Catalog:
    """Return the checklist bundled with the package."""
    text = resources.files("opsec_audit").joinpath("data/checklist.json").read_text("utf-8")
    return parse_catalog(json.loads(text))
