"""
Prompt builder for the Bedrock reasoning step.

Design principles:
- Facts come from deterministic analysis; the model synthesises and prioritises.
- The model is told EXACTLY what JSON schema to return.
- Context is structured so the model can skip sections with no data.
- Prompts are kept concise — the model should add insight, not restate facts.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from src.models.agent_memory import AgentMemory
from src.models.briefing import Briefing
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings

# ── JSON schema injected into every system prompt ────────────────────────────
_OUTPUT_SCHEMA = """\
{
  "headline": "<one sentence — the most important thing about tomorrow>",
  "top_priorities": ["<2–4 specific, actionable priorities>"],
  "prepare_tonight": ["<1–3 concrete actions to take before bed>"],
  "watch_out_for": ["<0–3 risks, conflicts, or stress points>"],
  "weather_notes": "<one sentence on weather impact, or empty string>",
  "main_recommendation": "<single most important piece of advice>",
  "confidence": <0.0–1.0>
}"""

SYSTEM_PROMPT = f"""\
You are Tomorrow Me, an AI assistant that helps users prepare for their next day.

Your job is to synthesise the structured data below into a focused, actionable evening briefing.
The facts (meeting counts, task details, weather) have already been calculated by automated tools — \
do not recalculate them. Focus on prioritisation, synthesis, and concrete advice.

Respond with valid JSON only — no prose, no markdown, no explanation outside the JSON.
Your response must EXACTLY match this schema:

{_OUTPUT_SCHEMA}

Rules:
- top_priorities must be specific (include task or meeting names, not generic advice)
- prepare_tonight must be actionable before bed (not "do the work")
- watch_out_for should only list genuine stress points, not obvious things
- weather_notes: empty string if weather is unremarkable
- confidence: your honest assessment of output quality given the data available
"""


def build_reasoning_prompt(
    ctx: TomorrowContext,
    findings: DeterministicFindings,
    memories: Optional[list[AgentMemory]] = None,
    previous_briefing: Optional[Briefing] = None,
) -> tuple[str, str]:
    """
    Return (system_prompt, user_message) for the Bedrock reasoning step.

    Never put raw Python objects in prompts — always serialise to clean text.
    """
    target = date.fromisoformat(ctx.target_date)
    weekday = target.strftime("%A")
    date_str = target.strftime("%d %B %Y")

    # ── Calendar section ──────────────────────────────────────────────────────
    events = ctx.calendar_events
    n_events = len(events)
    meeting_section = f"No meetings scheduled on {weekday}."
    if events:
        event_lines = "\n".join(
            f"  {e.start_time[11:16]}–{e.end_time[11:16]}  {e.title}"
            + (f"  [{e.location}]" if e.location else "")
            for e in sorted(events, key=lambda e: e.start_time)
        )
        notes = []
        if findings.back_to_back_events:
            notes.append(f"{len(findings.back_to_back_events)} back-to-back pair(s)")
        if findings.overlapping_event_pairs:
            notes.append(f"{len(findings.overlapping_event_pairs)} overlapping event(s)")
        if findings.early_morning_events:
            names = ", ".join(e.title for e in findings.early_morning_events)
            notes.append(f"early start: {names}")
        notes_str = "  [" + "; ".join(notes) + "]" if notes else ""
        meeting_section = (
            f"{n_events} events ({findings.total_meeting_minutes} min total){notes_str}:\n"
            f"{event_lines}"
        )

    # ── Task section ──────────────────────────────────────────────────────────
    task_parts: list[str] = []
    if findings.overdue_tasks:
        names = "; ".join(
            f"{t.title} [due {t.due_date}]" for t in findings.overdue_tasks[:3]
        )
        task_parts.append(f"OVERDUE ({len(findings.overdue_tasks)}): {names}")
    if findings.tasks_due_tomorrow:
        names = "; ".join(t.title for t in findings.tasks_due_tomorrow[:4])
        task_parts.append(f"Due {weekday} ({len(findings.tasks_due_tomorrow)}): {names}")
    if findings.high_priority_tasks:
        names = "; ".join(t.title for t in findings.high_priority_tasks[:3])
        task_parts.append(f"High priority: {names}")
    if findings.repeatedly_postponed_tasks:
        names = "; ".join(
            f"{t.title} [×{t.postponed_count}]"
            for t in findings.repeatedly_postponed_tasks[:2]
        )
        task_parts.append(f"Repeatedly postponed: {names}")
    if findings.task_completion_rate is not None:
        task_parts.append(
            f"Completion rate: {findings.task_completion_rate:.0%}"
        )
    task_section = "\n".join(task_parts) if task_parts else "No tasks flagged."

    # ── Weather section ───────────────────────────────────────────────────────
    weather_section = "No weather data."
    if ctx.weather:
        weather_section = findings.weather_summary or (
            f"{ctx.weather.condition}, "
            f"{ctx.weather.temperature_low}–{ctx.weather.temperature_high}"
            f"°{ctx.weather.temperature_unit}"
        )
        if findings.has_weather_warning:
            weather_section += " ⚠ WEATHER WARNING"

    # ── Memory section ────────────────────────────────────────────────────────
    memory_section = "No user preferences on record."
    effective_memories = memories or []
    if effective_memories:
        memory_items = "\n".join(
            f"- [{m.memory_type.upper()}] {m.content}"
            for m in sorted(
                effective_memories,
                key=lambda m: m.relevance_score,
                reverse=True,
            )[:4]
        )
        memory_section = memory_items

    # ── Previous briefing ─────────────────────────────────────────────────────
    prev_section = ""
    if previous_briefing and previous_briefing.summary:
        excerpt = previous_briefing.summary[:400].rstrip()
        prev_section = f"\n### Yesterday's Briefing (excerpt)\n{excerpt}...\n"

    user_message = f"""\
## Evening Briefing Request

**Date:** {weekday}, {date_str}
**Timezone:** {ctx.timezone}

### Calendar
{meeting_section}

### Tasks
{task_section}

### Weather
{weather_section}

### User Memory
{memory_section}
{prev_section}
Generate the JSON briefing now.
"""
    return SYSTEM_PROMPT, user_message
