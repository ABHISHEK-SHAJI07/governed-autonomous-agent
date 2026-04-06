import sys
import os
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from modules import telegram_listener
from modules import planner, executor, scheduler, notifier, safety
from modules import logger as agent_logger

def main():
    print("\n" + "="*65)
    print("  LOCAL AGENTIC AI SYSTEM")
    print("  Structured Autonomy — Academic Demo Build")
    print("  Cognitive Planning | Execution | Memory | Notifications")
    print("="*65)

    # ── Startup safety checks ──────────────────────
    if not safety.run_startup_checks():
        print("\n  ❌ Startup checks failed. Fix errors above before continuing.")
        sys.exit(1)

    # ── Start background scheduler ─────────────────
    scheduler.start()
    telegram_listener.start() 

    # ── Notify agent is online ─────────────────────
    notifier.send_message(
        "🤖 *Agent Online*\n"
        "Local agentic system started.\n"
        "Awaiting goal input from human operator."
    )

    try:
        while True:
            print("\n" + "-"*45)
            print("  [1] Submit New Goal")
            print("  [2] View System Summary")
            print("  [3] View Full Log")
            print("  [4] View Goal Report")
            print("  [5] Quit")
            print("-"*45)
            choice = input("  Select: ").strip()

            if choice == "1":
                _handle_new_goal()

            elif choice == "2":
                agent_logger.print_summary()

            elif choice == "3":
                agent_logger.print_full_log(limit=30)

            elif choice == "4":
                goal_id = input("  Enter Goal ID: ").strip()
                agent_logger.print_goal_report(goal_id)

            elif choice == "5" or choice.lower() == "quit":
                _shutdown()
                break

            else:
                print("  Invalid option.")

    except KeyboardInterrupt:
        print("\n\n  Interrupted.")
        _shutdown()

def _handle_new_goal():
    print()
    goal_text = input("  Describe your goal: ").strip()
    if not goal_text:
        print("  No goal entered.")
        return

    deadline = input("  Deadline (YYYY-MM-DDTHH:MM:SS) or Enter to skip: ").strip()
    deadline = deadline if deadline else None

    result = planner.plan_goal(goal_text, deadline)

    if result:
        goal, tasks = result
        print("\n  ✅ Plan approved. Handing off to Execution Engine...")
        executor.execute_goal(goal, tasks)

def _shutdown():
    print("\n  Shutting down agent...")
    notifier.send_message("🔴 *Agent Offline*\nSystem shut down by human operator.")
    telegram_listener.stop()
    scheduler.stop()
    print("  Goodbye.\n")

if __name__ == "__main__":
    main()