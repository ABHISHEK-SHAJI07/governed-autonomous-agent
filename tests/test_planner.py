from modules import planner

# Test with a simple goal
result = planner.plan_goal(
    goal_description="Write a Python script that reads a CSV and produces a summary report",
    deadline="2026-03-10T18:00:00"
)

if result:
    goal, tasks = result
    print(f"\nSaved goal: {goal['id']}")
    print(f"Tasks created: {len(tasks)}")
else:
    print("Planning cancelled or failed.")