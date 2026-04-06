import modules.path_setup  # noqa
import json
from datetime import datetime
from modules import memory_manager

LEVEL_ICONS = {
    "INFO":     "ℹ️ ",
    "WARNING":  "⚠️ ",
    "ERROR":    "❌",
    "CRITICAL": "🚨"
}

def print_full_log(limit: int = 50) -> None:
    logs = memory_manager.get_all_logs() if hasattr(memory_manager, 'get_all_logs') else _read_logs()
    recent = logs[-limit:]

    print(f"\n{'='*65}")
    print(f"  SYSTEM LOG — Last {len(recent)} entries")
    print(f"{'='*65}")

    for entry in recent:
        icon = LEVEL_ICONS.get(entry["level"], "•")
        ts = entry["timestamp"][:19].replace("T", " ")
        task_ref = f"[{entry['task_id']}]" if entry.get("task_id") else ""
        print(f"  {icon} {ts} [{entry['module']:12}] {task_ref} {entry['message']}")

    print(f"{'='*65}\n")

def print_goal_report(goal_id: str) -> None:
    goals = memory_manager.get_all_goals()
    tasks = memory_manager.get_all_tasks()
    logs  = _read_logs()

    goal = next((g for g in goals if g["id"] == goal_id), None)
    if not goal:
        print(f"  Goal '{goal_id}' not found.")
        return

    goal_tasks = [t for t in tasks if t["goal_id"] == goal_id]
    goal_logs  = [l for l in logs if l.get("task_id") in [t["id"] for t in goal_tasks]]

    print(f"\n{'='*65}")
    print(f"  GOAL REPORT")
    print(f"{'='*65}")
    print(f"  ID:        {goal['id']}")
    print(f"  Status:    {goal['status'].upper()}")
    print(f"  Goal:      {goal['description']}")
    print(f"  Created:   {goal['created_at'][:19]}")
    print(f"  Deadline:  {goal.get('deadline', 'None')}")

    print(f"\n  TASKS ({len(goal_tasks)}):")
    for t in goal_tasks:
        icon = {"pending": "⏳", "in_progress": "⚙️ ",
                "completed": "✅", "failed": "❌"}.get(t["status"], "•")
        retries = f"  retries: {t['retry_count']}" if t["retry_count"] > 0 else ""
        print(f"    {icon} [{t['priority']}] {t['title']}{retries}")
        if t.get("error_log"):
            for err in t["error_log"]:
                print(f"       ↳ Attempt {err['attempt']}: {err['error'][:80]}")

    print(f"\n  LOG ENTRIES ({len(goal_logs)}):")
    for entry in goal_logs[-20:]:
        icon = LEVEL_ICONS.get(entry["level"], "•")
        ts = entry["timestamp"][:19].replace("T", " ")
        print(f"    {icon} {ts} {entry['message']}")

    print(f"{'='*65}\n")

def print_summary() -> None:
    goals = memory_manager.get_all_goals()
    tasks = memory_manager.get_all_tasks()
    logs  = _read_logs()

    total_goals     = len(goals)
    active_goals    = sum(1 for g in goals if g["status"] == "active")
    completed_goals = sum(1 for g in goals if g["status"] == "completed")

    total_tasks     = len(tasks)
    pending_tasks   = sum(1 for t in tasks if t["status"] == "pending")
    completed_tasks = sum(1 for t in tasks if t["status"] == "completed")
    failed_tasks    = sum(1 for t in tasks if t["status"] == "failed")

    errors  = sum(1 for l in logs if l["level"] in ["ERROR", "CRITICAL"])
    warnings = sum(1 for l in logs if l["level"] == "WARNING")

    print(f"\n{'='*65}")
    print(f"  SYSTEM SUMMARY")
    print(f"{'='*65}")
    print(f"  Goals:    {total_goals} total  |  {active_goals} active  |  {completed_goals} completed")
    print(f"  Tasks:    {total_tasks} total  |  {pending_tasks} pending  |  {completed_tasks} done  |  {failed_tasks} failed")
    print(f"  Logs:     {len(logs)} entries  |  {warnings} warnings  |  {errors} errors")
    print(f"{'='*65}\n")

def _read_logs() -> list:
    with open("memory/logs.json", "r") as f:
        return json.load(f)["logs"]