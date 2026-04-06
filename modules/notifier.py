import modules.path_setup  # noqa
import json
import requests
from modules import memory_manager

def _load_config() -> dict:
    with open("config/config.json", "r") as f:
        return json.load(f)

# ── Core send function ─────────────────────────────

def send_message(text: str) -> bool:
    """
    Sends a plain text message to your Telegram chat.
    Returns True on success, False on failure.
    Never raises — failure is logged and swallowed.
    """
    config = _load_config()
    token = config["telegram"]["bot_token"]
    chat_id = config["telegram"]["chat_id"]

    if not token or not chat_id:
        memory_manager.write_log(
            level="WARNING",
            module="notifier",
            message="Telegram not configured — message not sent",
            details={"text_preview": text[:80]}
        )
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    try:
        response = requests.post(url, json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "Markdown"
        }, timeout=10)

        if response.status_code == 200:
            memory_manager.write_log(
                level="INFO",
                module="notifier",
                message="Telegram message sent successfully",
                details={"text_preview": text[:80]}
            )
            return True
        else:
            memory_manager.write_log(
                level="ERROR",
                module="notifier",
                message="Telegram API returned error",
                details={"status_code": response.status_code, "body": response.text}
            )
            return False

    except requests.exceptions.Timeout:
        memory_manager.write_log(
            level="ERROR",
            module="notifier",
            message="Telegram request timed out"
        )
        return False

    except Exception as e:
        memory_manager.write_log(
            level="ERROR",
            module="notifier",
            message="Telegram send failed unexpectedly",
            details={"error": str(e)}
        )
        return False

# ── Notification templates ─────────────────────────

def notify_task_completed(task_title: str, goal_description: str) -> None:
    text = (
        f"✅ *Task Completed*\n\n"
        f"*Task:* {task_title}\n"
        f"*Goal:* {goal_description}\n"
    )
    send_message(text)

def notify_task_failed(task_title: str, retry_count: int) -> None:
    text = (
        f"❌ *Task Failed*\n\n"
        f"*Task:* {task_title}\n"
        f"*Retries used:* {retry_count}/3\n"
        f"Human intervention required."
    )
    send_message(text)

def notify_deadline_approaching(goal_description: str, hours_remaining: float) -> None:
    text = (
        f"⚠️ *Deadline Warning*\n\n"
        f"*Goal:* {goal_description}\n"
        f"*Time remaining:* {hours_remaining:.1f} hours\n"
        f"Check your task progress."
    )
    send_message(text)

def notify_daily_summary(active: int, completed: int, failed: int) -> None:
    text = (
        f"📊 *Daily Agent Summary*\n\n"
        f"*Active goals:* {active}\n"
        f"*Tasks completed:* {completed}\n"
        f"*Tasks failed:* {failed}\n"
    )
    send_message(text)

def notify_goal_completed(goal_description: str) -> None:
    text = (
        f"🎯 *Goal Achieved*\n\n"
        f"*Goal:* {goal_description}\n"
        f"All tasks completed successfully."
    )
    send_message(text)