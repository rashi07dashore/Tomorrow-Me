from datetime import date

from src.agents.briefing_agent import BriefingAgent
from src.models.briefing import Briefing, BriefingStatus
from src.providers.bedrock_provider import MockBedrockProvider
from src.providers.calendar_provider import MockCalendarProvider
from src.providers.weather_provider import MockWeatherProvider
from src.repositories import MockBriefingRepository


def _make_agent():
    repo = MockBriefingRepository()
    agent = BriefingAgent(
        bedrock=MockBedrockProvider(),
        calendar=MockCalendarProvider(),
        weather=MockWeatherProvider(),
        repo=repo,
    )
    return agent, repo


def test_agent_generates_ready_briefing():
    agent, repo = _make_agent()
    briefing = Briefing(briefing_id="b1", user_id="u1", briefing_date="2026-08-23", target_date="2026-08-24")
    repo.save(briefing)

    result = agent.run(briefing)

    assert result.status == BriefingStatus.READY
    assert result.summary != ""
    assert len(result.sections) > 0


def test_agent_persists_result():
    agent, repo = _make_agent()
    briefing = Briefing(briefing_id="b2", user_id="u1", briefing_date="2026-08-23", target_date="2026-08-24")
    repo.save(briefing)
    agent.run(briefing)

    persisted = repo.get("b2")
    assert persisted is not None
    assert persisted.status == BriefingStatus.READY
