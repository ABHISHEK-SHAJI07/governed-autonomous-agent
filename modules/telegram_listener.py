import modules.path_setup  # noqa
import json
import threading
import requests
import time
from modules import memory_manager, notifier

_offset = 0
_running = False
_pending_plan = {}

# ── Config ─────────────────────────────────────────

def _load_config() -> dict:
    with open("config/config.json", "r") as f:
        return json.load(f)

# ── Send message ───────────────────────────────────

def _send(text: str) -> None:
    notifier.send_message(text)

# ── Get updates from Telegram ──────────────────────

def _get_updates() -> list:
    global _offset
    config = _load_config()
    token = config["telegram"]["bot_token"]
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        response = requests.get(url, params={
            "offset": _offset,
            "timeout": 10
        }, timeout=15)
        data = response.json()
        if data.get("ok"):
            updates = data.get("result", [])
            if updates:
                _offset = updates[-1]["update_id"] + 1
            return updates
    except Exception:
        pass
    return []

# ── Skip old messages on startup ──────────────────

def _skip_old_messages() -> None:
    """
    Calls getUpdates repeatedly until the queue is completely empty.
    This guarantees no old messages are processed after restart.
    """
    global _offset
    config = _load_config()
    token = config["telegram"]["bot_token"]
    url = f"https://api.telegram.org/bot{token}/getUpdates"

    while True:
        try:
            response = requests.get(url, params={
                "offset": _offset,
                "timeout": 0,
                "limit": 100
            }, timeout=5)
            data = response.json()
            if data.get("ok"):
                updates = data.get("result", [])
                if not updates:
                    break  # Queue is empty — safe to start
                # Fast-forward offset past all existing messages
                _offset = updates[-1]["update_id"] + 1
            else:
                break
        except Exception:
            break

# ── Command handlers ───────────────────────────────

def _handle_help() -> str:
    return (
        "🤖 *Local Agentic AI — Commands*\n\n"
        "`/goal <description>` — Submit a new goal\n"
        "`/approve` — Approve the proposed plan\n"
        "`/reject` — Reject the proposed plan\n"
        "`/status` — View system summary\n"
        "`/log` — View last 10 log entries\n"
        "`/help` — Show this message"
    )

def _handle_status() -> str:
    goals = memory_manager.get_all_goals()
    tasks = memory_manager.get_all_tasks()
    active    = sum(1 for g in goals if g["status"] == "active")
    completed = sum(1 for g in goals if g["status"] == "completed")
    failed    = sum(1 for g in goals if g["status"] == "failed")
    t_done    = sum(1 for t in tasks if t["status"] == "completed")
    t_fail    = sum(1 for t in tasks if t["status"] == "failed")
    t_pend    = sum(1 for t in tasks if t["status"] == "pending")
    return (
        f"📊 *System Status*\n\n"
        f"*Goals:* {len(goals)} total | {active} active | "
        f"{completed} done | {failed} failed\n"
        f"*Tasks:* {len(tasks)} total | {t_pend} pending | "
        f"{t_done} done | {t_fail} failed"
    )

def _handle_log() -> str:
    logs = memory_manager.get_all_logs()
    recent = logs[-10:]
    if not recent:
        return "📋 No log entries yet."
    lines = ["📋 *Recent Log Entries*\n"]
    icons = {"INFO": "ℹ️", "WARNING": "⚠️", "ERROR": "❌", "CRITICAL": "🚨"}
    for entry in recent:
        icon = icons.get(entry["level"], "•")
        ts = entry["timestamp"][11:19]
        lines.append(f"{icon} `{ts}` [{entry['module']}] {entry['message']}")
    return "\n".join(lines)

def _handle_goal(goal_text: str) -> None:
    def _plan_and_notify():
        global _pending_plan
        _send(f"⏳ *Planning started...*\nAnalyzing: _{goal_text}_")
        try:
            from modules import planner
            config = _load_config()
            plan  = planner._call_llm(goal_text, config)
            goal  = planner._build_goal_object(goal_text, plan)
            tasks = planner._build_task_objects(plan, goal["id"])
            _pending_plan = {"goal": goal, "tasks": tasks}

            lines = [
                f"📋 *Proposed Plan*\n",
                f"📌 *Goal:* {goal['description']}",
                f"🔍 *Clarified:* {goal['clarified_objective']}\n",
            ]
            if goal.get("risks"):
                lines.append("⚠️ *Risks:*")
                for r in goal["risks"]:
                    lines.append(f"  [{r['severity'].upper()}] {r['description']}")
                lines.append("")
            lines.append(f"📝 *Tasks ({len(tasks)}):*")
            for i, t in enumerate(tasks, 1):
                lines.append(f"  {i}. {t['title']}")
                lines.append(f"      _{t['description']}_")
                lines.append(f"      ⏱ ~{t['estimated_minutes']} min\n")
            lines.append("─────────────────────")
            lines.append("Reply `/approve` to execute or `/reject` to cancel.")
            _send("\n".join(lines))

            memory_manager.write_log(
                level="INFO", module="telegram_listener",
                message=f"Plan proposed via Telegram: {goal_text}"
            )
        except Exception as e:
            _pending_plan = {}
            _send(f"❌ *Planning failed:*\n{str(e)}")

    threading.Thread(target=_plan_and_notify, daemon=True).start()

def _handle_approve() -> None:
    global _pending_plan
    if not _pending_plan:
        _send("⚠️ No pending plan. Submit a goal first with `/goal`.")
        return

    goal  = _pending_plan["goal"]
    tasks = _pending_plan["tasks"]
    _pending_plan = {}

    def _execute():
        from modules import executor
        goal["task_ids"] = [t["id"] for t in tasks]
        memory_manager.save_goal(goal)
        for task in tasks:
            memory_manager.save_task(task)
        memory_manager.update_goal_status(goal["id"], "active")
        memory_manager.write_log(
            level="INFO", module="telegram_listener",
            message="Plan approved via Telegram",
            details={"goal_id": goal["id"]}
        )
        _send(
            f"✅ *Plan Approved*\n"
            f"Executing {len(tasks)} tasks...\n"
            f"Goal ID: `{goal['id']}`"
        )
        completed = 0
        for task in tasks:
            success = executor.execute_task(task)
            if success:
                completed += 1
                _send(f"✅ *Task done:* {task['title']}")
            else:
                _send(
                    f"❌ *Task failed:* {task['title']}\n"
                    f"Retry limit reached. Check `/log` for details."
                )
                break

        final = "completed" if completed == len(tasks) else "failed"
        memory_manager.update_goal_status(goal["id"], final)

        if final == "completed":
            _send(f"🎯 *Goal Complete!*\nAll {len(tasks)} tasks finished.")
        else:
            _send(f"🛑 *Goal Failed*\n{completed}/{len(tasks)} tasks completed.")

    threading.Thread(target=_execute, daemon=True).start()

def _handle_reject() -> None:
    global _pending_plan
    if not _pending_plan:
        _send("⚠️ No pending plan to reject.")
        return
    desc = _pending_plan.get("goal", {}).get("description", "unknown")
    _pending_plan = {}
    memory_manager.write_log(
        level="INFO", module="telegram_listener",
        message="Plan rejected via Telegram"
    )
    _send(f"🚫 *Plan rejected.*\n_{desc}_")

# ── Message router ─────────────────────────────────

def _process_message(text: str) -> None:
    text = text.strip()
    if text.startswith("/help"):
        _send(_handle_help())
    elif text.startswith("/status"):
        _send(_handle_status())
    elif text.startswith("/log"):
        _send(_handle_log())
    elif text.startswith("/goal "):
        goal_text = text[6:].strip()
        if goal_text:
            _handle_goal(goal_text)
        else:
            _send("⚠️ Please provide a goal after `/goal`.")
    elif text.startswith("/approve"):
        _handle_approve()
    elif text.startswith("/reject"):
        _handle_reject()
    else:
        _send(f"❓ Unknown command: `{text}`\nType `/help` for available commands.")

# ── Poll loop ──────────────────────────────────────

def _poll_loop() -> None:
    global _running
    while _running:
        try:
            updates = _get_updates()
            for update in updates:
                message = update.get("message", {})
                text = message.get("text", "")
                if text:
                    _process_message(text)
        except Exception as e:
            memory_manager.write_log(
                level="ERROR", module="telegram_listener",
                message="Polling error",
                details={"error": str(e)}
            )
        time.sleep(2)

# ── Lifecycle ──────────────────────────────────────

def start() -> None:
    global _running
    config = _load_config()
    token   = config["telegram"]["bot_token"]
    chat_id = config["telegram"]["chat_id"]

    if not token or not chat_id:
        print("  ⚠️  Telegram not configured — listener not started.")
        return

    print("  📱 Clearing Telegram message queue...")
    _skip_old_messages()
    print("  📱 Telegram command listener active")
    print("     Send /help to your bot to get started")

    _running = True
    threading.Thread(target=_poll_loop, daemon=True).start()

    memory_manager.write_log(
        level="INFO", module="telegram_listener",
        message="Telegram listener started — old messages skipped"
    )

def stop() -> None:
    global _running
    _running = False
    print("  📱 Telegram listener stopped.")