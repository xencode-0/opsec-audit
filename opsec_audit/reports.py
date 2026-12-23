"""Renders an assessment as JSON, Markdown or a self-contained HTML page."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Callable

from jinja2 import Environment, PackageLoader, select_autoescape

from . import __version__
from .scoring import Assessment

_templates = Environment(
    loader=PackageLoader("opsec_audit", "templates"),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


@dataclass(frozen=True)
class ReportFormat:
    extension: str
    mimetype: str
    render: Callable[[Assessment, date], str]


def render_json(assessment: Assessment, day: date) -> str:
    payload = {"tool": "opsec-audit", "version": __version__, "date": day.isoformat(), **assessment.to_dict()}
    return json.dumps(payload, indent=2)


def render_markdown(assessment: Assessment, day: date) -> str:
    score = "Not scored" if assessment.score is None else f"{assessment.score}/100"
    lines = [
        "# OPSEC assessment",
        "",
        f"- **Date:** {day.isoformat()}",
        f"- **Profile:** {assessment.profile_name}",
        f"- **Score:** {score}",
        f"- **Risk level:** {assessment.level}",
        f"- **Answered:** {assessment.answered} of {assessment.total}",
    ]
    if assessment.provisional:
        lines += ["", "> Provisional: answer more questions for a dependable score."]
    if assessment.capped:
        lines += ["", "> The score is capped because a critical control is missing."]

    lines += ["", "## Categories", "", "| Category | Score | Risk | Answered |", "|---|---:|---|---:|"]
    for category in assessment.categories:
        value = "-" if category.score is None else str(category.score)
        lines.append(f"| {category.name} | {value} | {category.level} | {category.answered}/{category.total} |")

    if assessment.attack_paths:
        lines += ["", "## Combined risks", ""]
        lines += [f"- **{p.name}** ({p.severity}): {p.description}" for p in assessment.attack_paths]

    lines += ["", "## Recommendations", ""]
    if not assessment.recommendations:
        lines.append("No weaknesses were identified from the answers given.")
    for number, item in enumerate(assessment.recommendations, start=1):
        lines += [
            f"### {number}. {item.fix}",
            "",
            f"*{item.priority}, about {item.effort} minutes. Weakness: {item.weakness.lower()}.*",
            "",
            item.why,
            "",
            *[f"- [ ] {step}" for step in item.steps],
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"


def render_html(assessment: Assessment, day: date) -> str:
    return _templates.get_template("report.html").render(a=assessment, day=day, version=__version__)


FORMATS: dict[str, ReportFormat] = {
    "html": ReportFormat("html", "text/html", render_html),
    "markdown": ReportFormat("md", "text/markdown", render_markdown),
    "json": ReportFormat("json", "application/json", render_json),
}
