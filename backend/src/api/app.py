"""
Tomorrow Me REST API — Flask application factory.

Design principles:
  - No business logic in handlers — all work done by services/orchestrator
  - Request validation via Pydantic schemas
  - Consistent JSON error responses
  - Never expose credentials, tokens, or stack traces in responses
  - Every run has a run_id for correlation

Usage:
    from src.api.app import create_app
    app = create_app()
    app.run(port=8080)
"""
from __future__ import annotations

import traceback
from datetime import date, datetime
from typing import Any, Optional

from flask import Flask, Response, jsonify, request

from src.api.schemas import (
    BriefingResponse,
    CreateFeedbackRequest,
    CreateTaskRequest,
    ErrorResponse,
    RunAgentRequest,
    RunAgentResponse,
    SettingsResponse,
    TaskResponse,
    UpdateSettingsRequest,
    UpdateTaskRequest,
)
from src.config import Settings, get_settings
from src.models.feedback import Feedback
from src.models.task import Task, TaskStatus
from src.utils.ids import new_id
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _err(message: str, detail: str = "", status: int = 400) -> tuple[Response, int]:
    return jsonify({"error": message, "detail": detail}), status


def _validate(schema_cls, data: dict) -> tuple[Any, Optional[tuple[Response, int]]]:
    """Parse and validate a request dict. Returns (model, None) or (None, error_response)."""
    try:
        return schema_cls.model_validate(data), None
    except Exception as exc:
        return None, _err("Invalid request body", str(exc))


def create_app(
    settings: Optional[Settings] = None,
    db_path: Optional[str] = None,
) -> Flask:
    """
    Flask application factory.

    Args:
        settings: optional Settings override (used in tests)
        db_path:  optional database path override (used in tests)
    """
    app = Flask(__name__)
    cfg = settings or get_settings()
    _db = db_path or cfg.database_path

    # ── Dependency helpers ────────────────────────────────────────────────────

    def _task_repo():
        from src.repositories.sqlite.task_repository import SQLiteTaskRepository
        return SQLiteTaskRepository(_db)

    def _briefing_repo():
        from src.repositories.sqlite.briefing_repository import SQLiteBriefingRepository
        return SQLiteBriefingRepository(_db)

    def _memory_repo():
        from src.repositories.sqlite.memory_repository import SQLiteAgentMemoryRepository
        return SQLiteAgentMemoryRepository(_db)

    def _feedback_repo():
        from src.repositories.sqlite.feedback_repository import SQLiteFeedbackRepository
        return SQLiteFeedbackRepository(_db)

    def _build_orchestrator(enable_reasoning: bool = False):
        from src.agents.orchestrator import AgentOrchestrator
        from src.providers.calendar_provider import get_calendar_provider
        from src.providers.memory_provider import MockMemoryProvider
        from src.providers.sqlite_memory_provider import SQLiteMemoryProvider
        from src.providers.sqlite_task_provider import SQLiteTaskProvider
        from src.providers.user_provider import MockUserProvider
        from src.providers.weather_provider import get_weather_provider
        from src.repositories.sqlite.memory_repository import SQLiteAgentMemoryRepository
        from src.repositories.sqlite.task_repository import SQLiteTaskRepository

        mem_repo = SQLiteAgentMemoryRepository(_db)
        task_repo = SQLiteTaskRepository(_db)

        bedrock = None
        if enable_reasoning:
            from src.services.bedrock_service import get_bedrock_service
            bedrock = get_bedrock_service()

        return AgentOrchestrator(
            user_provider=MockUserProvider(),
            calendar_provider=get_calendar_provider(),
            task_provider=SQLiteTaskProvider(task_repo),
            weather_provider=get_weather_provider(),
            memory_provider=SQLiteMemoryProvider(mem_repo),
            bedrock_service=bedrock,
            briefing_repo=_briefing_repo(),
        )

    # ── Routes ────────────────────────────────────────────────────────────────

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({
            "status": "ok",
            "environment": cfg.environment,
            "bedrock_provider": cfg.bedrock_provider,
            "calendar_provider": cfg.calendar_provider,
        })

    # ── Briefings ─────────────────────────────────────────────────────────────

    @app.route("/briefings/tomorrow", methods=["GET"])
    def briefings_tomorrow():
        """Run Observe+Analyse for tomorrow and return deterministic findings."""
        user_id = request.args.get("user_id", "local-user-001")
        try:
            orch = _build_orchestrator(enable_reasoning=False)
            tomorrow = date.today().replace(day=date.today().day + 1)
            result = orch.run(user_id=user_id, enable_reasoning=False)
            return jsonify({
                "run_id": result.run_id,
                "target_date": result.target_date,
                "stage": result.stage,
                "duration_ms": result.duration_ms,
                "findings": _summarise_findings(result.findings),
            })
        except Exception as exc:
            logger.exception("briefings/tomorrow failed")
            return _err("Agent run failed", _safe_error(exc), 500)

    @app.route("/briefings/history", methods=["GET"])
    def briefings_history():
        user_id = request.args.get("user_id", "local-user-001")
        limit = min(int(request.args.get("limit", 10)), 50)
        repo = _briefing_repo()
        briefings = repo.list_for_user(user_id, limit=limit)
        return jsonify([_briefing_to_dict(b) for b in briefings])

    # ── Tasks ─────────────────────────────────────────────────────────────────

    @app.route("/tasks", methods=["GET"])
    def list_tasks():
        user_id = request.args.get("user_id", "local-user-001")
        repo = _task_repo()
        tasks = repo.list_for_user(user_id)
        return jsonify([_task_to_dict(t) for t in tasks])

    @app.route("/tasks", methods=["POST"])
    def create_task():
        req, err = _validate(CreateTaskRequest, request.get_json(silent=True) or {})
        if err:
            return err
        task = Task(
            task_id=new_id(),
            user_id=req.user_id,
            title=req.title,
            description=req.description,
            priority=req.priority,
            due_date=req.due_date or None,
            due_time=req.due_time or None,
            tags=req.tags,
        )
        _task_repo().save(task)
        return jsonify(_task_to_dict(task)), 201

    @app.route("/tasks/<task_id>", methods=["PUT"])
    def update_task(task_id: str):
        req, err = _validate(UpdateTaskRequest, request.get_json(silent=True) or {})
        if err:
            return err
        repo = _task_repo()
        task = repo.get(task_id)
        if task is None:
            return _err("Task not found", f"task_id={task_id}", 404)
        updates: dict = {"updated_at": datetime.utcnow()}
        if req.title is not None:
            updates["title"] = req.title
        if req.description is not None:
            updates["description"] = req.description
        if req.priority is not None:
            updates["priority"] = req.priority
        if req.status is not None:
            updates["status"] = req.status
            if req.status == TaskStatus.DONE:
                updates["completed_at"] = datetime.utcnow()
        if req.due_date is not None:
            updates["due_date"] = req.due_date or None
        if req.due_time is not None:
            updates["due_time"] = req.due_time or None
        if req.tags is not None:
            updates["tags"] = req.tags
        updated = task.model_copy(update=updates)
        repo.save(updated)
        return jsonify(_task_to_dict(updated))

    @app.route("/tasks/<task_id>", methods=["DELETE"])
    def delete_task(task_id: str):
        repo = _task_repo()
        task = repo.get(task_id)
        if task is None:
            return _err("Task not found", f"task_id={task_id}", 404)
        repo.delete(task_id)
        return jsonify({"deleted": task_id})

    # ── Feedback ──────────────────────────────────────────────────────────────

    @app.route("/feedback", methods=["POST"])
    def create_feedback():
        req, err = _validate(CreateFeedbackRequest, request.get_json(silent=True) or {})
        if err:
            return err
        from src.models.feedback import FeedbackCategory
        cats = []
        for c in req.categories:
            try:
                cats.append(FeedbackCategory(c))
            except ValueError:
                pass
        fb = Feedback(
            feedback_id=new_id(),
            briefing_id=req.briefing_id,
            user_id=req.user_id,
            rating=req.rating,
            comment=req.comment,
            was_accurate=req.was_accurate,
            was_useful=req.was_useful,
            was_well_timed=req.was_well_timed,
            categories=cats,
        )
        _feedback_repo().save(fb)
        return jsonify({"feedback_id": fb.feedback_id}), 201

    # ── Run agent ─────────────────────────────────────────────────────────────

    @app.route("/run-agent", methods=["POST"])
    def run_agent():
        """Full agent run. Uses BedrockService if enable_reasoning=True."""
        req, err = _validate(RunAgentRequest, request.get_json(silent=True) or {})
        if err:
            return err

        target: Optional[date] = None
        if req.target_date:
            try:
                target = date.fromisoformat(req.target_date)
            except ValueError:
                return _err("Invalid target_date", "Expected YYYY-MM-DD")

        try:
            orch = _build_orchestrator(enable_reasoning=req.enable_reasoning)
            result = orch.run(
                user_id=req.user_id,
                target_date=target,
                enable_reasoning=req.enable_reasoning,
            )
            return jsonify({
                "run_id": result.run_id,
                "user_id": result.user_id,
                "briefing_date": result.briefing_date,
                "target_date": result.target_date,
                "stage": result.stage,
                "duration_ms": result.duration_ms,
                "findings_summary": _summarise_findings(result.findings),
                "briefing": _briefing_to_dict(result.briefing) if result.briefing else None,
                "error": result.error,
            })
        except Exception as exc:
            logger.exception("run-agent failed")
            return _err("Agent run failed", _safe_error(exc), 500)

    # ── Settings ──────────────────────────────────────────────────────────────

    @app.route("/settings", methods=["GET"])
    def get_settings_endpoint():
        return jsonify({
            "environment": cfg.environment,
            "calendar_provider": cfg.calendar_provider,
            "task_provider": cfg.task_provider,
            "memory_provider": cfg.memory_provider,
            "weather_provider": cfg.weather_provider,
            "weather_location": cfg.weather_location,
            "bedrock_provider": cfg.bedrock_provider,
            "bedrock_model_id": cfg.bedrock_model_id,
            "aws_region": cfg.aws_region,
        })

    @app.route("/settings", methods=["PUT"])
    def update_settings_endpoint():
        req, err = _validate(UpdateSettingsRequest, request.get_json(silent=True) or {})
        if err:
            return err
        # Settings are immutable in-process (lru_cache).
        # Return what WOULD change so callers can update their .env.
        proposed = {}
        for field in ("weather_location", "weather_provider", "calendar_provider",
                      "task_provider", "memory_provider"):
            val = getattr(req, field)
            if val is not None:
                proposed[field] = val
        return jsonify({
            "note": "Settings are env-var based. Update backend/.env to persist changes.",
            "proposed_changes": proposed,
        })

    # ── Error handlers ────────────────────────────────────────────────────────

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(500)
    def internal_error(e):
        return jsonify({"error": "Internal server error"}), 500

    return app


# ── Serialisation helpers ─────────────────────────────────────────────────────

def _task_to_dict(task: Task) -> dict:
    return {
        "task_id": task.task_id,
        "user_id": task.user_id,
        "title": task.title,
        "description": task.description,
        "priority": task.priority,
        "status": task.status,
        "due_date": task.due_date,
        "due_time": task.due_time,
        "postponed_count": task.postponed_count,
        "tags": task.tags,
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }


def _briefing_to_dict(briefing) -> Optional[dict]:
    if briefing is None:
        return None
    return {
        "briefing_id": briefing.briefing_id,
        "briefing_date": briefing.briefing_date,
        "target_date": briefing.target_date,
        "status": briefing.status,
        "summary": briefing.summary,
        "sections": [s.model_dump() for s in briefing.sections],
        "model_id": briefing.model_id,
        "prompt_tokens": briefing.prompt_tokens,
        "completion_tokens": briefing.completion_tokens,
        "created_at": briefing.created_at.isoformat(),
    }


def _summarise_findings(findings) -> dict:
    return {
        "overdue_tasks": len(findings.overdue_tasks),
        "tasks_due_tomorrow": len(findings.tasks_due_tomorrow),
        "high_priority_tasks": len(findings.high_priority_tasks),
        "repeatedly_postponed": len(findings.repeatedly_postponed_tasks),
        "back_to_back_events": len(findings.back_to_back_events),
        "overlapping_events": len(findings.overlapping_event_pairs),
        "busy_periods": len(findings.busy_periods),
        "total_meeting_minutes": findings.total_meeting_minutes,
        "long_day": findings.long_day,
        "preparation_windows": len(findings.preparation_windows),
        "has_weather_warning": findings.has_weather_warning,
        "weather_summary": findings.weather_summary,
        "task_completion_rate": findings.task_completion_rate,
    }


def _safe_error(exc: Exception) -> str:
    """Return a safe error description — no stack traces, no credentials."""
    return f"{type(exc).__name__}: {str(exc)[:200]}"
