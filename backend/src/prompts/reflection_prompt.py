"""
Prompt builder for the post-briefing reflection step.

After a briefing is generated, the reflection step asks the model to identify
which insights are worth persisting as agent memory for future runs.

Rules:
- Reflect ONLY on observable patterns, not on one-off events.
- Never persist calendar event details (they're date-specific).
- Focus on user behaviour patterns, preferences, and structural observations.
- Each memory item must be independently useful in future briefings.
"""
from __future__ import annotations

from src.models.ai_result import AIReasoningResult
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings

_REFLECTION_SCHEMA = """\
{
  "memories": [
    {
      "memory_type": "preference|pattern|feedback|context",
      "content": "<concise, standalone statement about the user>",
      "relevance_score": <0.0–1.0>
    }
  ]
}"""

REFLECTION_SYSTEM_PROMPT = f"""\
You are the memory manager for Tomorrow Me, an AI briefing assistant.

Your task: review the briefing just generated and identify observations that are \
worth remembering for FUTURE runs. Only persist insights that will genuinely help \
future briefings — not one-time facts.

Respond with valid JSON only:

{_REFLECTION_SCHEMA}

Guidelines:
- "preference": what the user prefers (communication style, section ordering, detail level)
- "pattern": recurring behaviour (e.g. "always has back-to-back meetings on Mondays")
- "context": a current situational fact that will remain relevant for days/weeks
- "feedback": implied feedback from how the briefing was received
- Return an empty memories list if nothing meaningful is worth persisting.
- maximum 3 memory items per reflection.
- relevance_score: 1.0 = always applicable, 0.5 = sometimes useful, below 0.3 = skip
"""


def build_reflection_prompt(
    ctx: TomorrowContext,
    findings: DeterministicFindings,
    ai_result: AIReasoningResult,
) -> tuple[str, str]:
    """
    Return (system_prompt, user_message) for the post-briefing reflection step.
    """
    output = ai_result.output
    briefing_summary = ""
    if output:
        briefing_summary = (
            f"Headline: {output.headline}\n"
            f"Top priorities: {'; '.join(output.top_priorities)}\n"
            f"Main recommendation: {output.main_recommendation}"
        )
    else:
        briefing_summary = ai_result.summary[:300] if ai_result.summary else "(no summary)"

    postponed_note = ""
    if findings.repeatedly_postponed_tasks:
        names = ", ".join(
            f"{t.title} (×{t.postponed_count})"
            for t in findings.repeatedly_postponed_tasks
        )
        postponed_note = f"\nRepeatedly postponed tasks detected: {names}"

    user_message = f"""\
## Reflection Request

**Target date:** {ctx.target_date} ({ctx.timezone})

### Briefing just generated
{briefing_summary}

### Signals from analysis
- Overdue tasks: {len(findings.overdue_tasks)}
- Repeatedly postponed tasks: {len(findings.repeatedly_postponed_tasks)}{postponed_note}
- Back-to-back meetings: {len(findings.back_to_back_events)}
- Total meeting minutes: {findings.total_meeting_minutes}

Identify 0–3 observations worth persisting as agent memory.
"""
    return REFLECTION_SYSTEM_PROMPT, user_message
