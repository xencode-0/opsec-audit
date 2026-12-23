from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from opsec_audit.__main__ import main
from opsec_audit.app import create_app
from opsec_audit.catalog import CatalogError, load_catalog, parse_catalog
from opsec_audit.reports import FORMATS
from opsec_audit.scoring import AnswerError, assess

CATALOG = load_catalog()
ALL_YES = {qid: "yes" for qid in CATALOG.questions}
ALL_NO = {qid: "no" for qid in CATALOG.questions}
SAMPLE = Path(__file__).parents[1] / "examples" / "sample-answers.json"


@pytest.fixture
def client():
    return create_app().test_client()


# Scoring

def test_perfect_and_worst_scores():
    best, worst = assess(CATALOG, ALL_YES), assess(CATALOG, ALL_NO)
    assert (best.score, best.level, best.recommendations) == (100, "Low", ())
    assert (worst.score, worst.level) == (0, "Severe")
    assert len(worst.recommendations) == len(CATALOG.questions)
    assert len(worst.attack_paths) == len(CATALOG.attack_paths)


def test_no_answers_gives_no_score():
    result = assess(CATALOG, {})
    assert result.score is None and result.provisional
    assert all(c.score is None for c in result.categories)


def test_weighted_score_by_hand():
    # weights 5 and 4: risk = 0.5*5 of 9 -> 100 * (1 - 2.5/9) = 72
    assert assess(CATALOG, {"acc-unique": "partial", "acc-manager": "yes"}).score == 72


def test_not_applicable_is_left_out():
    result = assess(CATALOG, {"acc-manager": "yes", "net-guest": "na"})
    assert result.score == 100
    assert result.answered == 2
    assert next(c for c in result.categories if c.id == "network").score is None


def test_missing_critical_control_caps_the_score():
    result = assess(CATALOG, {**ALL_YES, "acc-unique": "no"})
    assert (result.score, result.capped) == (69, True)
    assert not assess(CATALOG, {**ALL_YES, "acc-unused": "no"}).capped


def test_profile_changes_priorities():
    answers = {"foot-search": "no", "acc-mfa-other": "no"}
    everyday = assess(CATALOG, answers, "everyday").recommendations
    public = assess(CATALOG, answers, "public").recommendations
    assert everyday[0].question_id == "acc-mfa-other"
    assert public[0].question_id == "foot-search"


def test_attack_path_needs_every_condition():
    def ids(answers):
        return {p.id for p in assess(CATALOG, answers).attack_paths}

    assert ids({"acc-unique": "no", "acc-mfa-email": "yes"}) == set()
    assert ids({"acc-unique": "no", "acc-mfa-email": "partial"}) == {"takeover"}
    assert ids({"dat-backup": "no"}) == set()
    assert ids({"dat-backup": "no", "dev-updates": "no"}) == {"ransom"}


@pytest.mark.parametrize("answers, profile", [
    ({"unknown": "yes"}, "everyday"), ({"acc-unique": "maybe"}, "everyday"),
    ({"acc-unique": 1}, "everyday"), (["yes"], "everyday"), ({}, "nobody"), ({}, ["everyday"]),
])
def test_bad_input_is_rejected(answers, profile):
    with pytest.raises(AnswerError):
        assess(CATALOG, answers, profile)


# Catalog

def test_catalog_rejects_broken_references():
    question = {"id": "a", "category": "missing", "weight": 1, "effort": 1, "text": "", "weakness": "",
                "why": "", "fix": "", "steps": []}
    raw = {"version": "1", "profiles": [], "categories": [], "questions": [question], "attack_paths": []}
    with pytest.raises(CatalogError, match="unknown category"):
        parse_catalog(raw)
    with pytest.raises(CatalogError, match="incomplete"):
        parse_catalog({"version": "1"})


def test_every_question_has_guidance():
    for question in CATALOG.questions.values():
        assert question.steps and question.why and question.fix and question.weakness


# Reports

@pytest.mark.parametrize("name", FORMATS)
def test_reports_contain_the_findings(name):
    result = assess(CATALOG, {"acc-unique": "no", "acc-mfa-email": "no"})
    text = FORMATS[name].render(result, date(2026, 1, 2))
    for expected in ("2026-01-02", "Full account takeover", "Give every important account its own password"):
        assert expected in text


def test_json_report_round_trips():
    data = json.loads(FORMATS["json"].render(assess(CATALOG, ALL_NO), date(2026, 1, 2)))
    assert data["score"] == 0 and len(data["categories"]) == len(CATALOG.categories)


# Web interface

def test_page_and_security_headers(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"
    assert "Set-Cookie" not in response.headers


def test_api_checklist_and_assess(client):
    assert len(client.get("/api/checklist").json["questions"]) == len(CATALOG.questions)
    response = client.post("/api/assess", json={"answers": ALL_YES, "profile": "developer"})
    assert response.json["score"] == 100


def test_api_errors(client):
    assert client.post("/api/assess", data="not json").status_code == 400
    assert client.post("/api/assess", json={"answers": {"x": "yes"}}).status_code == 400
    assert client.post("/api/report/pdf", json={"answers": {}}).status_code == 404
    assert client.post("/api/assess", json={"answers": {"x" * 70000: "yes"}}).status_code == 413


@pytest.mark.parametrize("name, extension", [("html", "html"), ("markdown", "md"), ("json", "json")])
def test_api_report_download(client, name, extension):
    response = client.post(f"/api/report/{name}", json={"answers": ALL_NO})
    assert response.status_code == 200
    assert response.headers["Content-Disposition"].endswith(f'.{extension}"')


# Command line

def test_cli_report(tmp_path, capsys):
    output = tmp_path / "report.html"
    assert main(["report", str(SAMPLE), "--format", "html", "--output", str(output)]) == 0
    assert "OPSEC assessment" in output.read_text("utf-8")
    assert main(["report", str(SAMPLE)]) == 0
    assert "## Recommendations" in capsys.readouterr().out


def test_cli_reports_bad_files(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]")
    assert main(["report", str(bad)]) == 1
    assert main(["report", str(tmp_path / "missing.json")]) == 1
    assert "error:" in capsys.readouterr().err
