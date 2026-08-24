"""
Agent orchestration service — the complete Tomorrow Me pipeline.

Full flow (enable_reasoning=True):
  Observe  → collect all provider data into TomorrowContext
  Analyse  → deterministic AnalysisEngine (no LLM)
  Reason   → BedrockService: structured AI output
  Generate → build Briefing from AI result
  Reflect  → BedrockService: identify learnings from this run
  Store    → persist memories + briefing to repositories

Partial flow (enable_reasoning=False, default):
  Observe → Analyse → Complete

Failure isolation:
  - Weather failure is non-fatal (ctx.weather = None)
  - Reflect failure is non-fatal (logged and skipped)
  - Bedrock failure re-raises (briefing cannot be generated)
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from typing import Optional

from src.models.agent_run import AgentRunResult, AgentRunStage
from src.models.ai_result import AIReasoningResult
from src.models.briefing import Briefing, BriefingSection, BriefingStatus
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings
from src.providers.calendar_provider import CalendarProvider
from src.providers.memory_provider import MemoryProvider
from src.providers.task_provider import TaskProvider
from src.providers.user_provider import UserProvider
from src.providers.weather_provider import WeatherProvider
from src.repositories.briefing_repository import BriefingRepository
from src.services.analysis_engine import AnalysisEngine
from src.services.bedrock_service import (
    BedrockRequest,
    BedrockService,
    ReflectionRequest,
)
from src.utils.ids import new_id
from src.utils.logger import get_logger

logger = get_logger(__name__)


class AgentOrchestrator:
    """
    Coordinates all stages of the Tomorrow Me agent pipeline.
    Each stage is independently callable to support testing.
    """

    def __init__(
        self,
        user_provider: UserProvider,
        calendar_provider: CalendarProvider,
        task_provider: TaskProvider,
        weather_provider: WeatherProvider,
        memory_provider: MemoryProvider,
        analysis_engine: Optional[AnalysisEngine] = None,
        bedrock_service: Optional[BedrockService] = None,
        briefing_repo: Optional[BriefingRepository] = None,
    ) -> None:
        self._user_provider = user_provider
        self._calendar_provider = calendar_provider
        self._task_provider = task_provider
        self._weather_provider = weather_provider
        self._memory_provider = memory_provider
        self._engine = analysis_engine or AnalysisEngine()
        self._bedrock_service = bedrock_service
        self._briefing_repo = briefing_repo

    # ── Public entry point ────────────────────────────────────────────────────

    def run(
        self,
        user_id: str,
        target_date: Optional[date] = None,
        enable_reasoning: bool = False,
    ) -> AgentRunResult:
        """
        Execute the pipeline and return a structured result.

        enable_reasoning=False (default): Observe + Analyse only
        enable_reasoning=True:            Full 6-stage pipeline
        """
        today = date.today()
        if target_date is None:
            target_date = today + timedelta(days=1)

        run_id = new_id()
        start_ms = time.monotonic()
        stage = AgentRunStage.OBSERVE
        logger.info(
            "Agent run %s started | user=%s target=%s reasoning=%s",
            run_id[:8], user_id, target_date, enable_reasoning,
        )

        try:
            # Stage 1: Observe
            ctx = self.observe(user_id, target_date)
            stage = AgentRunStage.ANALYSE

            # Stage 2: Analyse
            findings = self.analyse(ctx)

            ai_result: Optional[AIReasoningResult] = None
            briefing: Optional[Briefing] = None

            if enable_reasoning:
                briefing_id = new_id()

                # Stage 3: Reason
                stage = AgentRunStage.REASON
                ai_result = self.reason(ctx, findings, briefing_id)

                # Stage 4: Generate
                stage = AgentRunStage.GENERATE
                briefing = self._build_briefing(
                    briefing_id=briefing_id,
                    user_id=user_id,
                    ctx=ctx,
                    findings=findings,
                    ai_result=ai_result,
                )

                # Stage 5: Reflect (non-fatal)
                stage = AgentRunStage.REFLECT
                self._reflect_and_store(ctx, findings, ai_result)

                # Stage 6: Store briefing
                self._persist_briefing(briefing)

            stage = AgentRunStage.COMPLETE

        except Exception as exc:
            logger.exception("Agent run %s failed at stage=%s: %s", run_id[:8], stage, exc)
            raise

        duration_ms = int((time.monotonic() - start_ms) * 1000)
        logger.info(
            "Agent run %s complete in %d ms | stage=%s events=%d tasks=%d",
            run_id[:8], duration_ms, stage,
            len(ctx.calendar_events), len(ctx.tasks),
        )

        return AgentRunResult(
            run_id=run_id,
            user_id=user_id,
            briefing_date=today.isoformat(),
            target_date=target_date.isoformat(),
            stage=stage,
            context=ctx,
            findings=findings,
            ai_result=ai_result,
            briefing=briefing,
            run_at=datetime.utcnow(),
            duration_ms=duration_ms,
        )

    # ── Stage 1: Observe ──────────────────────────────────────────────────────

    def observe(self, user_id: str, target_date: date) -> TomorrowContext:
        """Collect data from all providers. Weather failure is non-fatal."""
        today = date.today()

        user = self._user_provider.get_user(user_id)
        timezone = user.preferences.timezone

        events = self._calendar_provider.get_events(user_id, target_date)
        tasks = self._task_provider.get_tasks(user_id)

        weather = None
        try:
            weather = self._weather_provider.get_forecast(timezone, target_date)
        except Exception as exc:
            logger.warning("Weather provider failed (%s) — continuing without weather", exc)

        memories = self._memory_provider.get_memories(user_id)

        # Fetch most recent previous briefing (if repo available)
        previous_briefing: Optional[Briefing] = None
        if self._briefing_repo:
            history = self._briefing_repo.list_for_user(user_id, limit=1)
            if history:
                previous_briefing = history[0]

        logger.info(
            "Observe complete | %d events, %d tasks, weather=%s, %d memories",
            len(events), len(tasks), weather is not None, len(memories),
        )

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
        """Run deterministic analysis. No LLM calls."""
        logger.info(
            "Analyse | %d events, %d tasks, weather=%s",
            len(ctx.calendar_events), len(ctx.tasks), ctx.weather is not None,
        )
        return self._engine.analyse(ctx)

    # ── Stage 3: Reason ───────────────────────────────────────────────────────

    def reason(
        self,
        ctx: TomorrowContext,
        findings: DeterministicFindings,
        briefing_id: str,
    ) -> AIReasoningResult:
        """Call Bedrock to generate structured AI output."""
        if self._bedrock_service is None:
            from src.services.bedrock_service import MockBedrockService
            service = MockBedrockService()
        else:
            service = self._bedrock_service

        request = BedrockRequest(
            briefing_id=briefing_id,
            context=ctx,
            findings=findings,
            memories=ctx.agent_memory,
        )
        result = service.reason(request)
        logger.info(
            "Reason complete | model=%s tokens=%d retry=%d fallback=%s",
            result.model_id, result.total_tokens, result.retry_count, result.used_fallback,
        )
        return result

    # ── Stage 4: Generate ─────────────────────────────────────────────────────

    def _build_briefing(
        self,
        briefing_id: str,
        user_id: str,
        ctx: TomorrowContext,
        findings: DeterministicFindings,
        ai_result: AIReasoningResult,
    ) -> Briefing:
        """Compose the Briefing domain object from AI result."""
        output = ai_result.output
        sections = []
        if output:
            if output.top_priorities:
                sections.append(BriefingSection(
                    title="Top Priorities",
                    content="\n".join(f"- {p}" for p in output.top_priorities),
                    source="ai",
                ))
            if output.prepare_tonight:
                sections.append(BriefingSection(
                    title="Prepare Tonight",
                    content="\n".join(f"- {a}" for a in output.prepare_tonight),
                    source="ai",
                ))
            if output.watch_out_for:
                sections.append(BriefingSection(
                    title="Watch Out For",
                    content="\n".join(f"- {w}" for w in output.watch_out_for),
                    source="ai",
                ))
            if output.weather_notes:
                sections.append(BriefingSection(
                    title="Weather",
                    content=output.weather_notes,
                    source="weather",
                ))

        return Briefing(
            briefing_id=briefing_id,
            user_id=user_id,
            briefing_date=ctx.briefing_date,
            target_date=ctx.target_date,
            status=BriefingStatus.READY,
            sections=sections,
            summary=ai_result.summary,
            model_id=ai_result.model_id,
            prompt_tokens=ai_result.prompt_tokens,
            completion_tokens=ai_result.completion_tokens,
        )

    # ── Stage 5: Reflect + Store Memory ──────────────────────────────────────

    def _reflect_and_store(
        self,
        ctx: TomorrowContext,
        findings: DeterministicFindings,
        ai_result: AIReasoningResult,
    ) -> None:
        """Reflect on the run and persist any useful memories. Non-fatal."""
        if self._bedrock_service is None:
            return

        try:
            request = ReflectionRequest(
                context=ctx,
                findings=findings,
                ai_result=ai_result,
            )
            memories = self._bedrock_service.reflect(request)
            for memory in memories:
                self._memory_provider.save_memory(memory)
            logger.info("Reflect + Store | %d memories persisted", len(memories))
        except Exception as exc:
            logger.warning("Reflect step failed (%s) — skipping", exc)

    # ── Stage 6: Persist briefing ─────────────────────────────────────────────

    def _persist_briefing(self, briefing: Briefing) -> None:
        if self._briefing_repo:
            self._briefing_repo.save(briefing)
            logger.info("Briefing %s persisted", briefing.briefing_id[:8])
