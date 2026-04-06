import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from modules import executor

# Simulate an already-approved task (as if planner saved it)
mock_task = {
    "id": "task_test_001",
    "goal_id": "goal_test_001",
    "title": "Generate a multiplication table",
    "description": "Write a Python script that generates a 10x10 multiplication table and saves it as a text file in sandbox/workspace/",
    "priority": 1,
    "depends_on": [],
    "retry_count": 0,
    "status": "pending",
    "error_log": [],
    "started_at": None,
    "completed_at": None
}

success = executor.execute_task(mock_task)
print(f"\nExecution result: {'SUCCESS' if success else 'FAILED'}")