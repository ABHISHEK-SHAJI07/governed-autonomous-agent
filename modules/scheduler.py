import modules.path_setup  # noqa
import json
import threading
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from modules import memory_manager, notifier

# ── Load config ────────────────────────────────────

def _load_config() -> dict:
    with open("config/config.json", "r") as f:
        return json.load(f)

# ── Scheduler jobs ─────────────────────────────────

def check_deadlines() -> None:
    """
    Runs every scheduler tick.
    Warns if any active goal's deadline is within warning window.
    """
    config = _load_config()
    warning_hours = config["scheduler"]["deadline_warning_hours"]
    now = datetime.now()

    goals = memory_manager.get_all_goals()

    for goal in goals:
        if goal["status"] != "active":
            continue
        if not goal.get("deadline"):
            continue

        try:
            deadline = datetime.fromisoformat(goal["deadline"])
            hours_remaining = (deadline - now).total_seconds() / 3600

            if 0 < hours_remaining <= warning_hours:
                memory_manager.write_log(
                    level="WARNING",
                    module="scheduler",
                    message=f"Deadline approaching for goal: {goal['id']}",
                    details={"hours_remaining": round(hours_remaining, 1)}
                )
                notifier.notify_deadline_approaching(
                    goal_description=goal["description"],
                    hours_remaining=hours_remaining
                )

            elif hours_remaining <= 0:
                memory_manager.write_log(
                    level="CRITICAL",
                    module="scheduler",
                    message=f"Deadline PASSED for goal: {goal['id']}",
                    details={"deadline": goal["deadline"]}
                )
                notifier.send_message(
                    f"🚨 *Deadline Passed*\n\n"
                    f"*Goal:* {goal['description']}\n"
                    f"Deadline was: {goal['deadline']}"
                )

        except ValueError:
            memory_manager.write_log(
                level="ERROR",
                module="scheduler",
                message=f"Invalid deadline format for goal {goal['id']}",
                details={"deadline": goal.get("deadline")}
            )

def check_stalled_tasks() -> None:
    """
    Detects tasks stuck in 'in_progress' for over 30 minutes.
    These may indicate a silent crash.
    """
    now = datetime.now()
    tasks = memory_manager.get_all_tasks()

    for task in tasks:
        if task["status"] != "in_progress":
            continue
        if not task.get("started_at"):
            continue

        try:
            started = datetime.fromisoformat(task["started_at"])
            minutes_elapsed = (now - started).total_seconds() / 60

            if minutes_elapsed > 30:
                memory_manager.write_log(
                    level="WARNING",
                    module="scheduler",
                    message=f"Task appears stalled: {task['id']}",
                    details={"minutes_elapsed": round(minutes_elapsed, 1)}
                )
                notifier.send_message(
                    f"⏳ *Stalled Task Detected*\n\n"
                    f"*Task:* {task['title']}\n"
                    f"*Running for:* {minutes_elapsed:.0f} minutes\n"
                    f"Manual check recommended."
                )

        except ValueError:
            pass

def send_daily_summary() -> None:
    """
    Fires once per day. Summarizes system state.
    """
    goals = memory_manager.get_all_goals()
    tasks = memory_manager.get_all_tasks()

    active_goals = sum(1 for g in goals if g["status"] == "active")
    completed_tasks = sum(1 for t in tasks if t["status"] == "completed")
    failed_tasks = sum(1 for t in tasks if t["status"] == "failed")

    memory_manager.write_log(
        level="INFO",
        module="scheduler",
        message="Daily summary dispatched",
        details={
            "active_goals": active_goals,
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks
        }
    )

    notifier.notify_daily_summary(
        active=active_goals,
        completed=completed_tasks,
        failed=failed_tasks
    )

# ── Scheduler lifecycle ────────────────────────────

_scheduler = None

def start() -> None:
    """
    Starts the background scheduler.
    Call this once from main.py at startup.
    Non-blocking — runs in its own thread.
    """
    global _scheduler
    config = _load_config()
    interval = config["scheduler"]["interval_minutes"]

    _scheduler = BackgroundScheduler()

    # Deadline and stall checks — every N minutes
    _scheduler.add_job(
        check_deadlines,
        trigger="interval",
        minutes=interval,
        id="deadline_check",
        name="Deadline Monitor"
    )

    _scheduler.add_job(
        check_stalled_tasks,
        trigger="interval",
        minutes=interval,
        id="stall_check",
        name="Stall Detector"
    )

    # Daily summary — every day at 08:00
    _scheduler.add_job(
        send_daily_summary,
        trigger="cron",
        hour=8,
        minute=0,
        id="daily_summary",
        name="Daily Summary"
    )

    _scheduler.start()

    memory_manager.write_log(
        level="INFO",
        module="scheduler",
        message=f"Scheduler started — interval: {interval} minutes"
    )

    print(f"  📅 Scheduler running (every {interval} min, daily summary at 08:00)")

def stop() -> None:
    """
    Gracefully shuts down the scheduler.
    Call this on agent exit.
    """
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        memory_manager.write_log(
            level="INFO",
            module="scheduler",
            message="Scheduler stopped"
        )
        print("  📅 Scheduler stopped.")