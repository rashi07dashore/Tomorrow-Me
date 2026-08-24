"""
Tests for BedrockService implementations.
All AWS calls are mocked — no real Bedrock invocations.
"""
from __future__ import annotations

import json
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from src.models.agent_memory import AgentMemoryType
from src.models.bedrock_output import AIBriefingOutput
from src.models.briefing import Briefing
from src.models.calendar_event import CalendarEvent
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings
from src.models.task import Task, TaskPriority, TaskStatus
from src.models.user import User
from src.services.bedrock_service import (
    AWSBedrockService,
    BedrockRequest,
    BedrockServiceError,
    MockBedrockService,
    ReflectionRequest,
    _fallback_from_findings,
    _repair_json,
    _try_parse,
    get_bedrock_service,
)

TARGET = date(2026, 8, 25)
USER_ID = "test-user-001"


def _ctx(tasks=None, events=None) -> TomorrowContext:
    return TomorrowContext(
        user=User(user_id=USER_ID, email="t@t.com"),
        timezone="UTC",
        briefing_date="2026-08-24",
        target_date="2026-08-25",
        tasks=tasks or [],
        calendar_events=events or [],
    )


def _findings(**kwargs) -> DeterministicFindings:
    return DeterministicFindings(**kwargs)


def _valid_output_json() -> str:
    return json.dumps({
        "headline": "Big day ahead with 3 meetings",
        "top_priorities": ["Prepare for design review", "Fix overdue report"],
        "prepare_tonight": ["Review meeting agenda", "Set early alarm"],
        "watch_out_for": ["Back-to-back meetings 09:00-11:00"],
        "weather_notes": "Partly cloudy, 22°C",
        "main_recommendation": "Prepare the design review materials tonight.",
        "confidence": 0.88,
    })


def _make_request(findings=None) -> BedrockRequest:
    ctx = _ctx()
    f = findings or _findings()
    return BedrockRequest(
        briefing_id="b1",
        context=ctx,
        findings=f,
    )


# ─────────────────────────────────────────────────────────────────────────────
# MockBedrockService
# ─────────────────────────────────────────────────────────────────────────────

class TestMockBedrockService:
    def test_reason_returns_ai_reasoning_result(self):
        svc = MockBedrockService()
        req = _make_request()
        result = svc.reason(req)
        assert result.briefing_id == "b1"
        assert result.model_id == "mock"
        assert result.output is not None
        assert result.used_fallback is True

    def test_reason_output_has_required_fields(self):
        svc = MockBedrockService()
        result = svc.reason(_make_request())
        assert result.output.headline
        assert result.output.main_recommendation
        assert isinstance(result.output.top_priorities, list)

    def test_reason_summary_is_markdown(self):
        svc = MockBedrockService()
        result = svc.reason(_make_request())
        assert result.summary.startswith("#")

    def test_reflect_returns_empty_list(self):
        svc = MockBedrockService()
        from src.models.ai_result import AIReasoningResult
        ai = AIReasoningResult(briefing_id="b1", model_id="mock", summary="x")
        req = ReflectionRequest(context=_ctx(), findings=_findings(), ai_result=ai)
        assert svc.reflect(req) == []

    def test_reason_incorporates_findings(self):
        overdue = Task(task_id="t1", user_id=USER_ID, title="Fix critical bug",
                       due_date="2026-08-01", priority=TaskPriority.HIGH)
        findings = _findings(overdue_tasks=[overdue])
        svc = MockBedrockService()
        result = svc.reason(_make_request(findings=findings))
        assert result.output is not None
        combined = str(result.output.top_priorities) + result.output.headline
        assert "Fix critical bug" in combined or "overdue" in combined.lower()


# ─────────────────────────────────────────────────────────────────────────────
# AWSBedrockService — mocked API
# ─────────────────────────────────────────────────────────────────────────────

def _make_aws_service() -> AWSBedrockService:
    return AWSBedrockService(
        model_id="anthropic.claude-3-5-sonnet-20241022-v2:0",
        region="us-east-1",
        profile="rashi-personal",
    )


def _mock_boto3_session(response_text: str, input_tokens=100, output_tokens=50):
    mock_client = MagicMock()
    mock_client.converse.return_value = {
        "output": {"message": {"content": [{"text": response_text}]}},
        "usage": {"inputTokens": input_tokens, "outputTokens": output_tokens},
    }
    mock_session = MagicMock()
    mock_session.client.return_value = mock_client
    return mock_session, mock_client


class TestAWSBedrockService:
    def test_reason_success(self):
        svc = _make_aws_service()
        session, client = _mock_boto3_session(_valid_output_json())
        with patch("src.services.bedrock_service.boto3.Session", return_value=session):
            result = svc.reason(_make_request())
        assert result.output is not None
        assert result.output.headline == "Big day ahead with 3 meetings"
        assert result.model_id == "anthropic.claude-3-5-sonnet-20241022-v2:0"
        assert result.prompt_tokens == 100
        assert result.completion_tokens == 50
        assert result.retry_count == 0
        assert result.used_fallback is False

    def test_reason_explicit_profile_used(self):
        svc = _make_aws_service()
        session, client = _mock_boto3_session(_valid_output_json())
        with patch("src.services.bedrock_service.boto3.Session", return_value=session) as mock_session_cls:
            svc.reason(_make_request())
        mock_session_cls.assert_called_once_with(
            profile_name="rashi-personal",
            region_name="us-east-1",
        )

    def test_reason_malformed_json_retries_and_repairs(self):
        prose_with_json = (
            'Here is your briefing:\n\n'
            '```json\n'
            + _valid_output_json()
            + '\n```'
        )
        svc = _make_aws_service()
        session, client = _mock_boto3_session(prose_with_json)
        with patch("src.services.bedrock_service.boto3.Session", return_value=session):
            result = svc.reason(_make_request())
        assert result.output is not None
        assert result.retry_count == 1
        assert result.used_fallback is False

    def test_reason_completely_invalid_json_uses_fallback(self):
        svc = _make_aws_service()
        session, client = _mock_boto3_session("Sorry, I can't process that request.")
        with patch("src.services.bedrock_service.boto3.Session", return_value=session):
            result = svc.reason(_make_request())
        assert result.output is not None  # fallback always produces output
        assert result.used_fallback is True
        assert result.retry_count == 2

    def test_reason_boto3_error_raises_bedrock_service_error(self):
        from botocore.exceptions import ClientError
        svc = _make_aws_service()
        mock_client = MagicMock()
        mock_client.converse.side_effect = Exception("Connection timeout")
        mock_session = MagicMock()
        mock_session.client.return_value = mock_client
        with patch("src.services.bedrock_service.boto3.Session", return_value=mock_session):
            with pytest.raises(BedrockServiceError):
                svc.reason(_make_request())

    def test_reflect_parses_memories(self):
        reflection_json = json.dumps({
            "memories": [
                {
                    "memory_type": "preference",
                    "content": "User prefers bullet points",
                    "relevance_score": 0.9,
                }
            ]
        })
        from src.models.ai_result import AIReasoningResult
        svc = _make_aws_service()
        session, _ = _mock_boto3_session(reflection_json)
        ai = AIReasoningResult(briefing_id="b1", model_id="m", summary="x")
        req = ReflectionRequest(context=_ctx(), findings=_findings(), ai_result=ai)
        with patch("src.services.bedrock_service.boto3.Session", return_value=session):
            memories = svc.reflect(req)
        assert len(memories) == 1
        assert memories[0].memory_type == AgentMemoryType.PREFERENCE
        assert "bullet points" in memories[0].content

    def test_reflect_failure_returns_empty_list(self):
        from src.models.ai_result import AIReasoningResult
        svc = _make_aws_service()
        mock_client = MagicMock()
        mock_client.converse.side_effect = Exception("timeout")
        mock_session = MagicMock()
        mock_session.client.return_value = mock_client
        ai = AIReasoningResult(briefing_id="b1", model_id="m", summary="x")
        req = ReflectionRequest(context=_ctx(), findings=_findings(), ai_result=ai)
        with patch("src.services.bedrock_service.boto3.Session", return_value=mock_session):
            memories = svc.reflect(req)
        assert memories == []

    def test_reason_token_counts_recorded(self):
        svc = _make_aws_service()
        session, _ = _mock_boto3_session(_valid_output_json(), input_tokens=500, output_tokens=150)
        with patch("src.services.bedrock_service.boto3.Session", return_value=session):
            result = svc.reason(_make_request())
        assert result.prompt_tokens == 500
        assert result.completion_tokens == 150
        assert result.total_tokens == 650


# ─────────────────────────────────────────────────────────────────────────────
# JSON parsing helpers
# ─────────────────────────────────────────────────────────────────────────────

class TestJsonHelpers:
    def test_try_parse_valid(self):
        out = _try_parse(_valid_output_json())
        assert out is not None
        assert out.headline == "Big day ahead with 3 meetings"
        assert out.confidence == 0.88

    def test_try_parse_invalid_json(self):
        assert _try_parse("not json") is None

    def test_try_parse_wrong_schema(self):
        assert _try_parse('{"foo": "bar"}') is None

    def test_repair_json_code_fence(self):
        wrapped = "Here's the output:\n```json\n" + _valid_output_json() + "\n```"
        repaired = _repair_json(wrapped)
        out = _try_parse(repaired)
        assert out is not None

    def test_repair_json_braces(self):
        wrapped = "Sure! Here you go: " + _valid_output_json() + " Hope that helps."
        repaired = _repair_json(wrapped)
        out = _try_parse(repaired)
        assert out is not None

    def test_repair_json_no_json_returns_original(self):
        text = "No JSON here at all"
        assert _repair_json(text) == text


# ─────────────────────────────────────────────────────────────────────────────
# Deterministic fallback
# ─────────────────────────────────────────────────────────────────────────────

class TestFallback:
    def test_fallback_produces_valid_output(self):
        output = _fallback_from_findings(_findings(), _ctx())
        assert isinstance(output, AIBriefingOutput)
        assert output.headline
        assert output.main_recommendation
        assert output.confidence == 0.5

    def test_fallback_includes_overdue_tasks(self):
        t = Task(task_id="t1", user_id=USER_ID, title="Submit report",
                 due_date="2026-08-01")
        findings = _findings(overdue_tasks=[t])
        output = _fallback_from_findings(findings, _ctx())
        combined = " ".join(output.top_priorities) + output.headline
        assert "Submit report" in combined or "overdue" in combined.lower()

    def test_fallback_includes_weather(self):
        findings = _findings(weather_summary="Partly cloudy, 22°C")
        output = _fallback_from_findings(findings, _ctx())
        assert output.weather_notes == "Partly cloudy, 22°C"

    def test_fallback_includes_early_morning_events(self):
        e = CalendarEvent(
            event_id="e1", title="Dawn call",
            start_time="2026-08-25T07:00:00",
            end_time="2026-08-25T07:30:00",
        )
        from src.models.findings import DeterministicFindings
        findings = DeterministicFindings(early_morning_events=[e])
        output = _fallback_from_findings(findings, _ctx())
        combined = " ".join(output.prepare_tonight)
        assert "Dawn call" in combined or "early" in combined.lower()

    def test_fallback_empty_findings_graceful(self):
        output = _fallback_from_findings(_findings(), _ctx())
        assert output.top_priorities  # at least one default priority


# ─────────────────────────────────────────────────────────────────────────────
# Factory
# ─────────────────────────────────────────────────────────────────────────────

class TestBedrockServiceFactory:
    def test_default_is_mock(self):
        svc = get_bedrock_service()
        assert isinstance(svc, MockBedrockService)

    def test_aws_selected_via_setting(self, monkeypatch):
        monkeypatch.setenv("BEDROCK_PROVIDER", "aws")
        from src.config import get_settings
        get_settings.cache_clear()
        svc = get_bedrock_service()
        assert isinstance(svc, AWSBedrockService)

    def test_aws_service_uses_configured_profile(self, monkeypatch):
        monkeypatch.setenv("BEDROCK_PROVIDER", "aws")
        monkeypatch.setenv("AWS_PROFILE", "rashi-personal")
        from src.config import get_settings
        get_settings.cache_clear()
        svc = get_bedrock_service()
        assert svc._profile == "rashi-personal"
