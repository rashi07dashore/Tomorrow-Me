"""Tests for AIReasoningResult."""
import pytest

from src.models.ai_result import AIReasoningResult
from src.models.briefing import BriefingSection


def _result(**kwargs) -> AIReasoningResult:
    defaults = dict(
        briefing_id="b1",
        model_id="anthropic.claude-3-5-sonnet-20241022-v2:0",
        summary="# Tomorrow\n\nYou have two meetings.",
    )
    defaults.update(kwargs)
    return AIReasoningResult(**defaults)


def test_defaults():
    r = _result()
    assert r.confidence == 1.0
    assert r.prompt_tokens == 0
    assert r.completion_tokens == 0
    assert r.sections == []
    assert r.reasoning_notes == ""


def test_empty_summary_is_allowed():
    # summary is now optional — populated from output.to_markdown()
    r = _result(summary="")
    assert r.summary == ""


def test_confidence_out_of_range_high():
    with pytest.raises(Exception):
        _result(confidence=1.1)


def test_confidence_out_of_range_low():
    with pytest.raises(Exception):
        _result(confidence=-0.1)


def test_confidence_boundary_values():
    r0 = _result(confidence=0.0)
    r1 = _result(confidence=1.0)
    assert r0.confidence == 0.0
    assert r1.confidence == 1.0


def test_total_tokens():
    r = _result(prompt_tokens=1200, completion_tokens=350)
    assert r.total_tokens == 1550


def test_sections_stored():
    sections = [
        BriefingSection(title="Calendar", content="9am standup", source="calendar"),
        BriefingSection(title="Weather", content="Sunny 20°C", source="weather"),
    ]
    r = _result(sections=sections)
    assert len(r.sections) == 2
    assert r.sections[0].source == "calendar"


def test_dynamo_roundtrip():
    r = _result(
        confidence=0.92,
        prompt_tokens=800,
        completion_tokens=250,
        model_id="custom-model",
        reasoning_notes="Step 1: Analyse tasks. Step 2: …",
    )
    item = r.to_dynamo()
    restored = AIReasoningResult.from_dynamo(item)
    assert restored.briefing_id == "b1"
    assert restored.confidence == 0.92
    assert restored.model_id == "custom-model"
    assert restored.prompt_tokens == 800
