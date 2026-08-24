"""
Agent orchestration service.

Phase 4 flow:
  Observe  → collect and normalise all provider data into TomorrowContext
  Analyse  → run the deterministic AnalysisEngine (no LLM)

Phase 5+ will add:
  Reason   → call Bedrock with context + findings → AIReasoningResult
  Persist  → save Briefing to DynamoDB
"""
from __future__ import annotations

import time
from datetime import date, datetime

from src.models.agent_run import AgentRunResult, AgentRunStage
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings
from src.providers.calendar_provider import CalendarProvider
from src.providers.memory_provider import MemoryProvider
from src.providers.task_provider import TaskProvider
from src.providers.user_provider import UserProvider
from src.providers.weather_provider import WeatherProvider
from src.services.analysis_engine import AnalysisEngine
from src.utils.ids import new_id
from src.utils.logger import get_logger

logger = get_logger(__name__)


class AgentOrchestrator:
    """
    Coordinates providers → context assembly → deterministic analysis.
    Each stage is independently callable to support testing and future extension.
    """

    def __init__(
        self,
        user_provider: UserProvider,
        calendar_provider: CalendarProvider,
        task_provider: TaskProvider,
        weather_provider: WeatherProvider,
        memory_provider: MemoryProvider,
        analysis_engine: AnalysisEngine | None = None,
    ) -> None:
        self._user_provider = user_provider
        self._calendar_provider = calendar_provider
        self._task_provider = task_provider
        self._weather_provider = weather_provider
        self._memory_provider = memory_provider
        self._engine = analysis_engine or AnalysisEngine()

    # ── Public entry point ────────────────────────────────────────────────────

    def run(self, user_id: str, target_date: date | None = None) -> AgentRunResult:
        """
        Execute the full Observe → Analyse pipeline and return a structured result.
        """
        from datetime import timedelta
        today = date.today()
        if target_date is None:
            target_date = today + timedelta(days=1)

        run_id = new_id()
        start_ms = time.monotonic()
        logger.info("Agent run %s started — user=%s target=%s", run_id, user_id, target_date)

        try:
            ctx = self.observe(user_id, target_date)
            findings = self.analyse(ctx)
            stage = AgentRunStage.COMPLETE
            error = ""
        except Exception as exc:
            logger.exception("Agent run %s failed: %s", run_id, exc)
            # Return a minimal result so callers can inspect the failure
            raise

        duration_ms = int((time.monotonic() - start_ms) * 1000)
        logger.info(
            "Agent run %s complete in %d ms — %d events, %d tasks",
            run_id,
            duration_ms,
            len(ctx.calendar_events),
            len(ctx.tasks),
        )

        return AgentRunResult(
            run_id=run_id,
            user_id=user_id,
            briefing_date=today.isoformat(),
            target_date=target_date.isoformat(),
            stage=stage,
            context=ctx,
            findings=findings,
            run_at=datetime.utcnow(),
            duration_ms=duration_ms,
            error=error,
        )

    # ── Stage 1: Observe ──────────────────────────────────────────────────────

    def observe(self, user_id: str, target_date: date) -> TomorrowContext:
        """
        Collect data from all providers and normalise into a TomorrowContext.
        Providers are called sequentially; weather failure is non-fatal.
        """
        today = date.today()

        logger.info("Observe: fetching user %s", user_id)
        user = self._user_provider.get_user(user_id)
        timezone = user.preferences.timezone

        logger.info("Observe: fetching calendar events for %s", target_date)
        events = self._calendar_provider.get_events(user_id, target_date)

        logger.info("Observe: fetching tasks")
        tasks = self._task_provider.get_tasks(user_id)

        logger.info("Observe: fetching weather for tz=%s", timezone)
        try:
            weather = self._weather_provider.get_forecast(timezone, target_date)
        except Exception as exc:
            logger.warning("Weather provider failed (%s) — continuing without weather", exc)
            weather = None

        logger.info("Observe: fetching agent memory")
        memories = self._memory_provider.get_memories(user_id)

        return TomorrowContext(
            user=user,
            timezone=timezone,
            briefing_date=today.isoformat(),
            target_date=target_date.isoformat(),
            calendar_events=events,
            tasks=tasks,
            weather=weather,
            agent_memory=memories,
        )

    # ── Stage 2: Analyse ──────────────────────────────────────────────────────

    def analyse(self, ctx: TomorrowContext) -> DeterministicFindings:
        """Run the deterministic analysis engine against the assembled context."""
        logger.info(
            "Analyse: %d events, %d tasks, weather=%s",
            len(ctx.calendar_events),
            len(ctx.tasks),
            ctx.weather is not None,
        )
        return self._engine.analyse(ctx)
