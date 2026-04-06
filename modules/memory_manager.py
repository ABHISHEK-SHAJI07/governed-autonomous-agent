import json
import os
from datetime import datetime

MEMORY_DIR = "memory"

FILES = {
    "goals": os.path.join(MEMORY_DIR, "goals.json"),
    "tasks": os.path.join(MEMORY_DIR, "tasks.json"),
    "logs":  os.path.join(MEMORY_DIR, "logs.json"),
}

def _read(file_key: str) -> dict:
    path = FILES[file_key]
    with open(path, "r") as f:
        return json.load(f)

def _write(file_key: str, data: dict) -> None:
    path = FILES[file_key]
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

# ── GOALS ──────────────────────────────────────────

def get_all_goals() -> list:
    return _read("goals")["goals"]

def save_goal(goal: dict) -> None:
    data = _read("goals")
    data["goals"].append(goal)
    _write("goals", data)

def update_goal_status(goal_id: str, status: str) -> None:
    data = _read("goals")
    for goal in data["goals"]:
        if goal["id"] == goal_id:
            goal["status"] = status
            break
    _write("goals", data)

# ── TASKS ──────────────────────────────────────────

def get_all_tasks() -> list:
    return _read("tasks")["tasks"]

def get_tasks_for_goal(goal_id: str) -> list:
    return [t for t in get_all_tasks() if t["goal_id"] == goal_id]

def save_task(task: dict) -> None:
    data = _read("tasks")
    data["tasks"].append(task)
    _write("tasks", data)

def update_task(task_id: str, updates: dict) -> None:
    data = _read("tasks")
    for task in data["tasks"]:
        if task["id"] == task_id:
            task.update(updates)
            break
    _write("tasks", data)

def increment_retry(task_id: str) -> int:
    data = _read("tasks")
    retry_count = 0
    for task in data["tasks"]:
        if task["id"] == task_id:
            task["retry_count"] += 1
            retry_count = task["retry_count"]
            break
    _write("tasks", data)
    return retry_count

# ── LOGS ───────────────────────────────────────────

def write_log(level: str, module: str, message: str,
              task_id: str = None, details: dict = None) -> None:
    data = _read("logs")
    log_count = len(data["logs"]) + 1
    entry = {
        "id": f"log_{log_count:04d}",
        "timestamp": datetime.now().isoformat(),
        "level": level,
        "module": module,
        "task_id": task_id,
        "message": message,
        "details": details or {}
    }
    data["logs"].append(entry)
    _write("logs", data)
def get_all_logs() -> list:
    return _read("logs")["logs"]