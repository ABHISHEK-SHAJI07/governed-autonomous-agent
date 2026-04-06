import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from modules import safety, planner, executor, notifier
from modules import logger as agent_logger

print("\n" + "="*65)
print("  FULL SYSTEM TEST — AGENTIC AI DEMO")
print("="*65)

# Step 1: Safety checks
print("\n[STEP 1] Running safety checks...")
assert safety.run_startup_checks(), "Startup checks failed"

# Step 2: Telegram connectivity
print("\n[STEP 2] Testing Telegram notifier...")
notifier.send_message("🧪 *System Test Started*\nAll modules being verified.")

# Step 3: Plan a goal
print("\n[STEP 3] Submitting test goal to planner...")
print("         (You will be asked to approve the plan)")
result = planner.plan_goal(
    goal_description="Create a Python script that generates a Fibonacci sequence up to 100 terms and saves it to a text file",
    deadline="2026-03-10T18:00:00"
)

# Step 4: Execute if approved
if result:
    goal, tasks = result
    print("\n[STEP 4] Executing approved plan...")
    executor.execute_goal(goal, tasks)

    # Step 5: View reports
    print("\n[STEP 5] System summary:")
    agent_logger.print_summary()

    print("\n[STEP 6] Goal report:")
    agent_logger.print_goal_report(goal["id"])

    notifier.send_message("✅ *Full System Test Complete*\nAll modules verified successfully.")
else:
    print("\n  Test cancelled at planning stage.")