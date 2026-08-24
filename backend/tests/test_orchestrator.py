"""
Tests for the AgentOrchestrator — observe stage, analyse stage, and full run.
"""
from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from src.agents.orchestrator import AgentOrchestrator
from src.models.agent_run import AgentRunResult, AgentRunStage
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings
from src.providers.calendar_provider import MockCalendarProvider
from src.providers.memory_provider import MockMemoryProvider
from src.providers.task_provider import MockTaskProvider
from src.providers.user_provider import MockUserProvider
from src.providers.weather_provider import MockWeatherProvider
from src.services.analysis_engine import AnalysisEngine

USER_ID = "orch-test-user"
# Always use tomorrow so mock task due dates align with the target date
TARGET = date.today() + timedelta(days=1)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

def make_orchestrator(**overrides) -> AgentOrchestrator:
    defaults = dict(
        user_provider=MockUserProvider(),
        calendar_provider=MockCalendarProvider(),
        task_provider=MockTaskProvider(),
        weather_provider=MockWeatherProvider(),
        memory_provider=MockMemoryProvider(),
    )
    defaults.update(overrides)
    return AgentOrchestrator(**defaults)


# ─────────────────────────────────────────────────────────────────────────────
# Observe stage
# ─────────────────────────────────────────────────────────────────────────────

class TestObserveStage:
    def test_returns_tomorrow_context(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        assert isinstance(ctx, TomorrowContext)

    def test_user_id_propagated(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        assert ctx.user.user_id == USER_ID

    def test_target_date_set(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        assert ctx.target_date == TARGET.isoformat()

    def test_briefing_date_is_today(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        assert ctx.briefing_date == date.today().isoformat()

    def test_timezone_from_user_preferences(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        user = MockUserProvider().get_user(USER_ID)
        assert ctx.timezone == user.preferences.timezone

    def test_calendar_events_populated(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        assert len(ctx.calendar_events) > 0

    def test_tasks_populated(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        assert len(ctx.tasks) > 0

    def test_weather_populated(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        assert ctx.weather is not None

    def test_agent_memory_populated(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        assert len(ctx.agent_memory) > 0

    def test_weather_failure_is_non_fatal(self):
        """If the weather provider raises, observe should still return a valid context."""
        failing_weather = MagicMock()
        failing_weather.get_forecast.side_effect = RuntimeError("API down")
        orch = make_orchestrator(weather_provider=failing_weather)
        ctx = orch.observe(USER_ID, TARGET)
        assert ctx.weather is None
        assert len(ctx.calendar_events) > 0  # rest of context intact


# ─────────────────────────────────────────────────────────────────────────────
# Analyse stage
# ─────────────────────────────────────────────────────────────────────────────

class TestAnalyseStage:
    def test_returns_deterministic_findings(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        findings = orch.analyse(ctx)
        assert isinstance(findings, DeterministicFindings)

    def test_findings_reflect_context_events(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        findings = orch.analyse(ctx)
        # MockCalendarProvider has back-to-back events → expect at least 1 btb pair
        assert len(findings.back_to_back_events) >= 1

    def test_findings_reflect_context_tasks(self):
        orch = make_orchestrator()
        ctx = orch.observe(USER_ID, TARGET)
        findings = orch.analyse(ctx)
        assert len(findings.overdue_tasks) >= 1
        assert len(findings.tasks_due_tomorrow) >= 1
        assert len(findings.repeatedly_postponed_tasks) >= 1

    def test_analyse_accepts_any_valid_context(self):
        from src.models.user import User
        from src.models.context import TomorrowContext
        minimal_ctx = TomorrowContext(
            user=User(user_id="x", email="x@x.com"),
            timezone="UTC",
            briefing_date=date.today().isoformat(),
            target_date=TARGET.isoformat(),
        )
        orch = make_orchestrator()
        findings = orch.analyse(minimal_ctx)
        assert isinstance(findings, DeterministicFindings)


# ─────────────────────────────────────────────────────────────────────────────
# Full run
# ─────────────────────────────────────────────────────────────────────────────

class TestFullRun:
    def test_run_returns_agent_run_result(self):
        orch = make_orchestrator()
        result = orch.run(USER_ID, TARGET)
        assert isinstance(result, AgentRunResult)

    def test_run_result_has_correct_stage(self):
        orch = make_orchestrator()
        result = orch.run(USER_ID, TARGET)
        assert result.stage == AgentRunStage.COMPLETE

    def test_run_result_ids_match(self):
        orch = make_orchestrator()
        result = orch.run(USER_ID, TARGET)
        assert result.user_id == USER_ID
        assert result.target_date == TARGET.isoformat()

    def test_run_populates_context_and_findings(self):
        orch = make_orchestrator()
        result = orch.run(USER_ID, TARGET)
        assert isinstance(result.context, TomorrowContext)
        assert isinstance(result.findings, DeterministicFindings)

    def test_run_records_duration(self):
        orch = make_orchestrator()
        result = orch.run(USER_ID, TARGET)
        assert result.duration_ms >= 0

    def test_run_assigns_unique_run_ids(self):
        orch = make_orchestrator()
        r1 = orch.run(USER_ID, TARGET)
        r2 = orch.run(USER_ID, TARGET)
        assert r1.run_id != r2.run_id

    def test_run_defaults_to_tomorrow(self):
        orch = make_orchestrator()
        result = orch.run(USER_ID)  # no target_date
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        assert result.target_date == tomorrow

    def test_run_can_target_specific_date(self):
        orch = make_orchestrator()
        specific = date(2026, 9, 15)
        result = orch.run(USER_ID, target_date=specific)
        assert result.target_date == specific.isoformat()

    def test_run_with_mock_data_requires_no_aws_credentials(self):
        """
        The entire flow must complete without any AWS SDK calls.
        If any provider accidentally touches boto3, this test will raise.
        """
        import os
        # Temporarily unset AWS credentials to be sure
        saved = {k: os.environ.pop(k, None) for k in (
            "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_PROFILE"
        )}
        try:
            orch = make_orchestrator()
            result = orch.run(USER_ID, TARGET)
            assert result.stage == AgentRunStage.COMPLETE
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v

    def test_run_result_is_serialisable(self):
        import json
        orch = make_orchestrator()
        result = orch.run(USER_ID, TARGET)
        d = result.to_dict()
        # Must not raise during JSON serialisation
        json.dumps(d, default=str)
        assert "run_id" in d
        assert "context" in d
        assert "findings" in d


# ─────────────────────────────────────────────────────────────────────────────
# Data richness assertions (integration-style)
# ─────────────────────────────────────────────────────────────────────────────

class TestDataRichness:
    """Verify the full mock pipeline surfaces all required signals."""

    def setup_method(self):
        orch = make_orchestrator()
        result = orch.run(USER_ID, TARGET)
        self.ctx = result.context
        self.f = result.findings

    def test_context_has_several_events(self):
        assert len(self.ctx.calendar_events) >= 3

    def test_context_has_several_tasks(self):
        assert len(self.ctx.tasks) >= 5

    def test_context_has_weather(self):
        assert self.ctx.weather is not None

    def test_context_has_agent_memory(self):
        assert len(self.ctx.agent_memory) >= 2

    def test_findings_has_busy_periods(self):
        assert len(self.f.busy_periods) >= 1

    def test_findings_has_back_to_back(self):
        assert len(self.f.back_to_back_events) >= 1

    def test_findings_has_preparation_windows(self):
        assert len(self.f.preparation_windows) >= 1

    def test_findings_has_overdue_tasks(self):
        assert len(self.f.overdue_tasks) >= 1

    def test_findings_has_tasks_due_tomorrow(self):
        assert len(self.f.tasks_due_tomorrow) >= 1

    def test_findings_has_repeatedly_postponed(self):
        assert len(self.f.repeatedly_postponed_tasks) >= 1

    def test_findings_has_high_priority_tasks(self):
        assert len(self.f.high_priority_tasks) >= 1

    def test_findings_has_weather_summary(self):
        assert self.f.weather_summary != ""

    def test_task_completion_rate_is_computed(self):
        assert self.f.task_completion_rate is not None
