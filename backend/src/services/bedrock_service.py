"""
Bedrock service — AI reasoning layer.

Two implementations:
  MockBedrockService  — deterministic, no AWS calls
  AWSBedrockService   — real Bedrock via explicit AWS profile

The rest of the application depends only on BedrockService, never on boto3 directly.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from pydantic import ValidationError

from src.models.agent_memory import AgentMemory, AgentMemoryType
from src.models.ai_result import AIReasoningResult
from src.models.bedrock_output import AIBriefingOutput
from src.models.briefing import Briefing
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings
from src.prompts.reasoning_prompt import build_reasoning_prompt
from src.prompts.reflection_prompt import build_reflection_prompt
from src.utils.ids import new_id
from src.utils.logger import get_logger

logger = get_logger(__name__)

# ── Request types ─────────────────────────────────────────────────────────────

class BedrockRequest:
    """All inputs for one reasoning invocation."""

    def __init__(
        self,
        briefing_id: str,
        context: TomorrowContext,
        findings: DeterministicFindings,
        memories: Optional[list[AgentMemory]] = None,
        previous_briefing: Optional[Briefing] = None,
    ) -> None:
        self.briefing_id = briefing_id
        self.context = context
        self.findings = findings
        self.memories = memories or []
        self.previous_briefing = previous_briefing


class ReflectionRequest:
    """Input for the post-briefing reflection step."""

    def __init__(
        self,
        context: TomorrowContext,
        findings: DeterministicFindings,
        ai_result: AIReasoningResult,
    ) -> None:
        self.context = context
        self.findings = findings
        self.ai_result = ai_result


# ── Exceptions ────────────────────────────────────────────────────────────────

class BedrockServiceError(Exception):
    """Raised when the Bedrock API call fails unrecoverably."""


# ── Abstract service ──────────────────────────────────────────────────────────

class BedrockService(ABC):
    @abstractmethod
    def reason(self, request: BedrockRequest) -> AIReasoningResult: ...

    @abstractmethod
    def reflect(self, request: ReflectionRequest) -> list[AgentMemory]: ...


# ── Mock implementation ───────────────────────────────────────────────────────

class MockBedrockService(BedrockService):
    """
    Deterministic service for local development and tests.
    Derives all content from DeterministicFindings — no LLM, no AWS.
    """

    def reason(self, request: BedrockRequest) -> AIReasoningResult:
        logger.info("MockBedrockService.reason — building deterministic output")
        output = _fallback_from_findings(request.findings, request.context)
        summary = output.to_markdown()
        return AIReasoningResult(
            briefing_id=request.briefing_id,
            model_id="mock",
            output=output,
            summary=summary,
            confidence=output.confidence,
            used_fallback=True,
            raw_response="<mock>",
        )

    def reflect(self, request: ReflectionRequest) -> list[AgentMemory]:
        logger.info("MockBedrockService.reflect — returning empty reflection")
        return []


# ── AWS implementation ────────────────────────────────────────────────────────

class AWSBedrockService(BedrockService):
    """
    Real Bedrock service. Always uses an explicit AWS profile — never the default.

    Args:
        model_id:  Bedrock model ID (from BEDROCK_MODEL_ID config)
        region:    AWS region
        profile:   AWS CLI profile name (e.g. "rashi-personal")
    """

    def __init__(self, model_id: str, region: str, profile: str) -> None:
        self._model_id = model_id
        self._region = region
        self._profile = profile
        self._client = None  # lazy init to avoid import errors when not used

    def _get_client(self):
        if self._client is None:
            import boto3

            logger.info(
                "AWSBedrockService: using profile=%s region=%s model=%s",
                self._profile,
                self._region,
                self._model_id,
            )
            session = boto3.Session(
                profile_name=self._profile,
                region_name=self._region,
            )
            self._client = session.client("bedrock-runtime")
        return self._client

    def reason(self, request: BedrockRequest) -> AIReasoningResult:
        system_prompt, user_message = build_reasoning_prompt(
            ctx=request.context,
            findings=request.findings,
            memories=request.memories,
            previous_briefing=request.previous_briefing,
        )
        raw, prompt_tokens, completion_tokens = self._invoke(
            system_prompt, user_message
        )
        output, retry_count, used_fallback = self._parse_with_retry(
            raw, request.findings, request.context
        )
        summary = output.to_markdown()
        return AIReasoningResult(
            briefing_id=request.briefing_id,
            model_id=self._model_id,
            output=output,
            summary=summary,
            confidence=output.confidence,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            retry_count=retry_count,
            used_fallback=used_fallback,
            raw_response=raw,
        )

    def reflect(self, request: ReflectionRequest) -> list[AgentMemory]:
        system_prompt, user_message = build_reflection_prompt(
            ctx=request.context,
            findings=request.findings,
            ai_result=request.ai_result,
        )
        try:
            raw, _, _ = self._invoke(system_prompt, user_message)
            return self._parse_reflection(raw, request.context.user.user_id)
        except Exception as exc:
            logger.warning("Reflection step failed (%s) — skipping", exc)
            return []

    # ── Private helpers ───────────────────────────────────────────────────────

    def _invoke(
        self, system_prompt: str, user_message: str
    ) -> tuple[str, int, int]:
        """Call Bedrock Converse API. Returns (text, prompt_tokens, completion_tokens)."""
        client = self._get_client()
        try:
            response = client.converse(
                modelId=self._model_id,
                system=[{"text": system_prompt}],
                messages=[{"role": "user", "content": [{"text": user_message}]}],
            )
        except Exception as exc:
            raise BedrockServiceError(
                f"Bedrock API call failed: {type(exc).__name__}: {exc}"
            ) from exc

        text = response["output"]["message"]["content"][0]["text"]
        usage = response.get("usage", {})
        return (
            text,
            usage.get("inputTokens", 0),
            usage.get("outputTokens", 0),
        )

    def _parse_with_retry(
        self,
        raw: str,
        findings: DeterministicFindings,
        ctx: TomorrowContext,
    ) -> tuple[AIBriefingOutput, int, bool]:
        """
        Parse raw JSON. Returns (output, retry_count, used_fallback).
        Strategy: parse → repair → retry-parse → deterministic fallback.
        """
        # Attempt 1 — direct parse
        output = _try_parse(raw)
        if output:
            return output, 0, False

        logger.warning("Bedrock response is not valid JSON — attempting repair")

        # Attempt 2 — JSON extraction/repair + re-parse
        repaired = _repair_json(raw)
        output = _try_parse(repaired)
        if output:
            return output, 1, False

        logger.warning(
            "JSON repair failed — using deterministic fallback for briefing"
        )
        return _fallback_from_findings(findings, ctx), 2, True

    def _parse_reflection(
        self, raw: str, user_id: str
    ) -> list[AgentMemory]:
        """Parse the reflection JSON into AgentMemory objects."""
        repaired = _repair_json(raw)
        try:
            data = json.loads(repaired)
            memories = []
            for item in data.get("memories", []):
                try:
                    memories.append(
                        AgentMemory(
                            memory_id=new_id(),
                            user_id=user_id,
                            memory_type=AgentMemoryType(
                                item.get("memory_type", "context")
                            ),
                            content=item["content"],
                            relevance_score=float(
                                item.get("relevance_score", 0.7)
                            ),
                        )
                    )
                except Exception as exc:
                    logger.debug("Skipping malformed reflection item: %s", exc)
            return memories
        except Exception as exc:
            logger.warning("Failed to parse reflection response: %s", exc)
            return []


# ── Parsing helpers ───────────────────────────────────────────────────────────

def _try_parse(text: str) -> Optional[AIBriefingOutput]:
    """Return AIBriefingOutput if text is valid JSON matching the schema, else None."""
    try:
        data = json.loads(text)
        return AIBriefingOutput.model_validate(data)
    except (json.JSONDecodeError, ValidationError, Exception):
        return None


def _repair_json(raw: str) -> str:
    """
    Try to extract a JSON object from a response that may contain prose or markdown.
    Order of attempts: code fences → raw { ... } extraction.
    """
    for fence in ("```json\n", "```json ", "```\n", "```"):
        if fence in raw:
            start = raw.find(fence) + len(fence)
            end = raw.find("```", start)
            if end > start:
                return raw[start:end].strip()
    start = raw.find("{")
    end = raw.rfind("}") + 1
    if start >= 0 and end > start:
        return raw[start:end]
    return raw


def _fallback_from_findings(
    findings: DeterministicFindings,
    ctx: TomorrowContext,
) -> AIBriefingOutput:
    """
    Build a deterministic AIBriefingOutput from DeterministicFindings.
    Used when Bedrock is unavailable or returns invalid JSON.
    """
    from src.models.task import TaskStatus

    priorities: list[str] = []
    if findings.overdue_tasks:
        priorities.append(
            f"Overdue: {findings.overdue_tasks[0].title}"
            + (f" (due {findings.overdue_tasks[0].due_date})" if findings.overdue_tasks[0].due_date else "")
        )
    for t in findings.high_priority_tasks[:2]:
        label = t.title
        if t.status != TaskStatus.TODO:
            label += f" [{t.status}]"
        if label not in priorities:
            priorities.append(label)
    for t in findings.tasks_due_tomorrow[:2]:
        label = f"Due tomorrow: {t.title}"
        if label not in priorities:
            priorities.append(label)
    if not priorities:
        priorities = ["Review your calendar and tasks for tomorrow"]

    prepare: list[str] = []
    if findings.early_morning_events:
        e = findings.early_morning_events[0]
        prepare.append(
            f"Prepare for early start: {e.title} at {e.start_time[11:16]}"
        )
    if findings.overdue_tasks:
        prepare.append(f"Decide what to do about overdue: {findings.overdue_tasks[0].title}")
    if not prepare:
        prepare = ["Review your schedule for tomorrow before bed"]

    watch: list[str] = []
    if findings.back_to_back_events:
        watch.append(
            f"{len(findings.back_to_back_events)} back-to-back meeting(s) — minimal buffer time"
        )
    if findings.repeatedly_postponed_tasks:
        watch.append(
            f"{len(findings.repeatedly_postponed_tasks)} repeatedly postponed task(s) — worth addressing"
        )
    if findings.overlapping_event_pairs:
        watch.append(
            f"{len(findings.overlapping_event_pairs)} overlapping calendar event(s)"
        )

    n_events = len(ctx.calendar_events)
    n_tasks_due = len(findings.tasks_due_tomorrow)
    n_overdue = len(findings.overdue_tasks)

    headline_parts = []
    if n_overdue:
        headline_parts.append(f"{n_overdue} overdue task{'s' if n_overdue != 1 else ''}")
    if n_events:
        headline_parts.append(f"{n_events} meeting{'s' if n_events != 1 else ''}")
    if n_tasks_due:
        headline_parts.append(f"{n_tasks_due} task{'s' if n_tasks_due != 1 else ''} due")

    headline = (
        "Tomorrow: " + ", ".join(headline_parts)
        if headline_parts
        else "Tomorrow looks manageable — stay on track."
    )

    return AIBriefingOutput(
        headline=headline,
        top_priorities=priorities[:4],
        prepare_tonight=prepare[:3],
        watch_out_for=watch[:3],
        weather_notes=findings.weather_summary,
        main_recommendation=priorities[0] if priorities else "Stay organised and check your calendar.",
        confidence=0.5,
    )


# ── Factory ───────────────────────────────────────────────────────────────────

def get_bedrock_service() -> BedrockService:
    """Return the configured BedrockService. Always explicit about AWS profile."""
    from src.config import get_settings

    s = get_settings()
    if s.bedrock_provider == "aws":
        return AWSBedrockService(
            model_id=s.bedrock_model_id,
            region=s.aws_region,
            profile=s.aws_profile,
        )
    return MockBedrockService()
