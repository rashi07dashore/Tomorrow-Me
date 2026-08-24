"""
Task management CLI — create, list, update, delete, and complete tasks.

Usage:
    python -m src.manage_tasks list [--user USER_ID]
    python -m src.manage_tasks add  --title "..." [--priority high|medium|low|none]
                                    [--due-date YYYY-MM-DD] [--user USER_ID]
    python -m src.manage_tasks done TASK_ID
    python -m src.manage_tasks postpone TASK_ID
    python -m src.manage_tasks delete TASK_ID
    python -m src.manage_tasks update TASK_ID [--title "..."] [--priority ...]
                                              [--due-date YYYY-MM-DD]

Tasks are stored in the local SQLite database (DATABASE_PATH in .env).
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime

from src.config import get_settings
from src.models.task import Task, TaskPriority, TaskStatus
from src.repositories.sqlite.task_repository import SQLiteTaskRepository
from src.utils.ids import new_id

DEFAULT_USER_ID = "local-user-001"


def _repo() -> SQLiteTaskRepository:
    return SQLiteTaskRepository(get_settings().database_path)


def cmd_list(args: argparse.Namespace) -> int:
    tasks = _repo().list_for_user(args.user)
    if not tasks:
        print("No tasks found.")
        return 0
    print(f"{'ID':12}  {'PRIORITY':8}  {'STATUS':11}  {'DUE':10}  TITLE")
    print("─" * 72)
    for t in tasks:
        due = t.due_date or "—"
        print(f"{t.task_id[:12]:12}  {t.priority.upper():8}  {t.status:11}  {due:10}  {t.title}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    task = Task(
        task_id=new_id(),
        user_id=args.user,
        title=args.title,
        priority=TaskPriority(args.priority),
        due_date=args.due_date or None,
    )
    _repo().save(task)
    print('Created task {}  "{}"'.format(task.task_id[:12], task.title))
    return 0


def cmd_done(args: argparse.Namespace) -> int:
    repo = _repo()
    task = repo.get(args.task_id) or _find_by_prefix(repo, args.task_id, args.user)
    if task is None:
        print(f"Task not found: {args.task_id}", file=sys.stderr)
        return 1
    task = task.model_copy(
        update={
            "status": TaskStatus.DONE,
            "completed_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
        }
    )
    repo.save(task)
    print('Marked done: "{}"'.format(task.title))
    return 0


def cmd_postpone(args: argparse.Namespace) -> int:
    repo = _repo()
    task = repo.get(args.task_id) or _find_by_prefix(repo, args.task_id, args.user)
    if task is None:
        print(f"Task not found: {args.task_id}", file=sys.stderr)
        return 1
    task = task.model_copy(
        update={
            "status": TaskStatus.POSTPONED,
            "postponed_count": task.postponed_count + 1,
            "updated_at": datetime.utcnow(),
        }
    )
    repo.save(task)
    print('Postponed (x{}): "{}"'.format(task.postponed_count, task.title))
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    repo = _repo()
    task = repo.get(args.task_id) or _find_by_prefix(repo, args.task_id, args.user)
    if task is None:
        print(f"Task not found: {args.task_id}", file=sys.stderr)
        return 1
    repo.delete(task.task_id)
    print('Deleted: "{}"'.format(task.title))
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    repo = _repo()
    task = repo.get(args.task_id) or _find_by_prefix(repo, args.task_id, args.user)
    if task is None:
        print(f"Task not found: {args.task_id}", file=sys.stderr)
        return 1
    updates: dict = {"updated_at": datetime.utcnow()}
    if args.title:
        updates["title"] = args.title
    if args.priority:
        updates["priority"] = TaskPriority(args.priority)
    if args.due_date:
        updates["due_date"] = args.due_date
    task = task.model_copy(update=updates)
    repo.save(task)
    print('Updated: "{}"'.format(task.title))
    return 0


def _find_by_prefix(
    repo: SQLiteTaskRepository, prefix: str, user_id: str
) -> Task | None:
    """Allow short task-ID prefixes for convenience."""
    for t in repo.list_for_user(user_id):
        if t.task_id.startswith(prefix):
            return t
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Tomorrow Me — task management",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--user", default=DEFAULT_USER_ID)
    sub = parser.add_subparsers(dest="command")

    # list
    sub.add_parser("list", help="List all tasks")

    # add
    p_add = sub.add_parser("add", help="Create a new task")
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--priority", default="none",
                       choices=["high", "medium", "low", "none"])
    p_add.add_argument("--due-date", default="", dest="due_date",
                       metavar="YYYY-MM-DD")

    # done
    p_done = sub.add_parser("done", help="Mark a task as complete")
    p_done.add_argument("task_id")

    # postpone
    p_post = sub.add_parser("postpone", help="Postpone a task (+1 to postponed_count)")
    p_post.add_argument("task_id")

    # delete
    p_del = sub.add_parser("delete", help="Delete a task")
    p_del.add_argument("task_id")

    # update
    p_upd = sub.add_parser("update", help="Update task fields")
    p_upd.add_argument("task_id")
    p_upd.add_argument("--title", default="")
    p_upd.add_argument("--priority", default="",
                       choices=["", "high", "medium", "low", "none"])
    p_upd.add_argument("--due-date", default="", dest="due_date")

    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 1

    dispatch = {
        "list": cmd_list,
        "add": cmd_add,
        "done": cmd_done,
        "postpone": cmd_postpone,
        "delete": cmd_delete,
        "update": cmd_update,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
