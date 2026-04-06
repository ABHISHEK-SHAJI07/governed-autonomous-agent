import modules.path_setup  # noqa
import subprocess
import os
import sys
import json
import time
import ollama
from modules import safety
from modules import notifier
from datetime import datetime
from modules import memory_manager

# ── Load config ────────────────────────────────────

def _load_config() -> dict:
    with open("config/config.json", "r") as f:
        return json.load(f)

# ── Safety: path validation ────────────────────────

def _is_safe_path(path: str, config: dict) -> bool:
    forbidden = config["safety"]["forbidden_paths"]
    abs_path = os.path.abspath(path)
    for f in forbidden:
        expanded = os.path.abspath(os.path.expanduser(f))
        if abs_path.startswith(expanded):
            return False
    return True

def _is_within_sandbox(path: str, config: dict) -> bool:
    sandbox = os.path.abspath(config["execution"]["sandbox_path"])
    return os.path.abspath(path).startswith(sandbox)

# ── LLM: generate code for a task ─────────────────

CODE_GEN_PROMPT = """
You are the Execution Module of a governed local agentic AI system.

Your task is to generate a fully self-contained Python script that executes a single approved task.

This is a production runtime — NOT a tutorial environment.
Do not provide explanations, comments about setup, or educational instructions.

────────────────────────────────────────
EXECUTION ENVIRONMENT
────────────────────────────────────────

The runtime already contains these available Python modules:

Standard library:
json, datetime, math, random, os, csv, statistics, pathlib

Whitelisted external libraries:
numpy, pandas, matplotlib, requests, bs4

No other libraries are available.

You MUST NOT:
- Install packages
- Mention pip or conda
- Suggest dependency installation
- Suggest environment setup
- Use subprocess
- Use eval or exec
- Use __import__
- Use importlib
- Import sys
- Import sandbox
- Use importlib
- Perform dynamic imports
- Check module availability
- Attempt fallback imports
- import any statistical library beyond numpy and pandas.
All listed modules are guaranteed to be available.
Do NOT perform runtime checks for module existence.
Do NOT dynamically import modules.
────────────────────────────────────────
SANDBOX RULES
────────────────────────────────────────

"sandbox/workspace/" is a FILE SYSTEM DIRECTORY PATH.

It is NOT a Python module.

Never write:
    import sandbox
    from sandbox import ...
    from sandbox.workspace import ...

Use it ONLY as a string path inside file operations.

All file paths MUST:
- Begin with "sandbox/workspace/"
- Be explicit (no relative paths)
- Not rely on current working directory
- Not escape the sandbox

Example:
    open("sandbox/workspace/output.csv", "w")

Never write to:
    "."
    "../"
    absolute system paths

────────────────────────────────────────
SCRIPT REQUIREMENTS
────────────────────────────────────────

- The script must be completely self-contained.
- No user input of any kind.
- No interactive prompts.
- No blocking operations.
- Handle all exceptions using try/except.
- Print meaningful progress messages.
- The script must terminate cleanly.
- The LAST line of the script MUST be exactly:
    print("TASK_COMPLETE")

NEVER:
- Write TASK_COMPLETE as a bare word.
- Write print(TASK_COMPLETE).
- Omit the final completion print.

────────────────────────────────────────
OUTPUT FORMAT
────────────────────────────────────────

Return ONLY the Python script.
No markdown.
No backticks.
No explanation.
No extra text.

The script must end with exactly:
print("TASK_COMPLETE")
"""

def _generate_code(task: dict, config: dict) -> str:
    model = config["llm"]["model"]

    response = ollama.chat(
        model=model,
        options={"temperature": config["llm"]["temperature"]},
        messages=[
            {
                "role": "system",
                "content": CODE_GEN_PROMPT
            },
            {
                "role": "user",
                "content": (
                    f"Task: {task['title']}\n"
                    f"Description: {task['description']}"
                )
            }
        ]
    )

    code = response["message"]["content"].strip()

    # Strip markdown fences
    if "```" in code:
        lines = code.split("\n")
        cleaned = []
        inside_block = False
        for line in lines:
            if line.strip().startswith("```"):
                inside_block = not inside_block
                continue
            cleaned.append(line)
        code = "\n".join(cleaned).strip()
     # Force correct TASK_COMPLETE syntax regardless of what model wrote
    code = code.replace("\nTASK_COMPLETE", '\nprint("TASK_COMPLETE")')
    code = code.replace("\nprint(TASK_COMPLETE)", '\nprint("TASK_COMPLETE")')
    
    # If script has no TASK_COMPLETE at all, add it
    if "TASK_COMPLETE" not in code:
        code += '\nprint("TASK_COMPLETE")'
    return code

# ── Write script to sandbox ────────────────────────

def _write_script(task_id: str, code: str, config: dict) -> str:
    sandbox = config["execution"]["sandbox_path"]
    os.makedirs(sandbox, exist_ok=True)

    script_path = os.path.join(sandbox, f"{task_id}.py")

    # ── Validate sandbox boundary ──
    valid_path, reason = safety.validate_sandbox_path(script_path)
    if not valid_path:
        raise PermissionError(reason)

    # ── Validate file extension ──
    valid_ext, reason = safety.validate_file_extension(script_path)
    if not valid_ext:
        raise PermissionError(reason)

    # ── Validate code content (imports, patterns, domains) ──
    safe, reason = safety.validate_generated_code(code, task_id)
    if not safe:
        raise PermissionError(f"Code safety violation: {reason}")

    with open(script_path, "w", encoding="utf-8") as f:
        f.write(code)

    memory_manager.write_log(
        level="INFO",
        module="executor",
        task_id=task_id,
        message="Script validated and written to sandbox",
        details={"path": script_path}
    )

    return script_path
# ── Run script in subprocess ───────────────────────

def _run_script(script_path: str, task_id: str) -> dict:
    """
    Runs the script in a subprocess with a 5-minute timeout.
    Returns dict with stdout, stderr, returncode, success flag.
    """
    memory_manager.write_log(
        level="INFO",
        module="executor",
        task_id=task_id,
        message="Executing script in sandbox subprocess"
    )

    try:
        result = subprocess.run(
           [sys.executable, script_path],
            capture_output=True,
            text=True,
            timeout=300  # 5 minute hard timeout
        )

        success = (
            result.returncode == 0 and
            "TASK_COMPLETE" in result.stdout
        )

        return {
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode,
            "success": success
        }

    except subprocess.TimeoutExpired:
        return {
            "stdout": "",
            "stderr": "Execution timed out after 300 seconds.",
            "returncode": -1,
            "success": False
        }
    except Exception as e:
        return {
            "stdout": "",
            "stderr": str(e),
            "returncode": -1,
            "success": False
        }

# ── Self-correction: ask LLM to fix failing code ──

CORRECTION_PROMPT = """
You are the self-correction unit of a local agentic AI system.

A Python script failed to execute correctly. Analyze the error and return a fixed version.

STRICT RULES:
- The following libraries are strictly forbidden:
sklearn, scipy, statsmodels, tensorflow, torch, keras, importlib.
Do not attempt to import them.
Do not reference them.
Do not simulate them.
-Return ONLY the corrected Python script
- No markdown fences, no backticks, no explanation
- Fix the specific error shown
- All file output must remain in: sandbox/workspace/
- No user input of any kind
- The LAST line must be exactly: print("TASK_COMPLETE")
- NEVER write TASK_COMPLETE as a bare word
- NEVER write print(TASK_COMPLETE) without quotes
- Always use print("TASK_COMPLETE") with double quotes
"""

def _attempt_correction(task: dict, failed_code: str, error_output: str, config: dict) -> str:
    model = config["llm"]["model"]

    response = ollama.chat(
        model=model,
        options={"temperature": config["llm"]["temperature"]},
        messages=[
            {
                "role": "system",
                "content": CORRECTION_PROMPT
            },
            {
                "role": "user",
                "content": (
                    f"Task: {task['title']}\n"
                    f"Description: {task['description']}\n\n"
                    f"Failed script:\n{failed_code}\n\n"
                    f"Error output:\n{error_output}"
                )
            }
        ]
    )

    code = response["message"]["content"].strip()

    if "```" in code:
        lines = code.split("\n")
        cleaned = []
        inside_block = False
        for line in lines:
            if line.strip().startswith("```"):
                inside_block = not inside_block
                continue
            cleaned.append(line)
        code = "\n".join(cleaned).strip()
    # Force correct TASK_COMPLETE syntax
    code = code.replace("\nTASK_COMPLETE", '\nprint("TASK_COMPLETE")')
    code = code.replace("\nprint(TASK_COMPLETE)", '\nprint("TASK_COMPLETE")')
    if "TASK_COMPLETE" not in code:
        code += '\nprint("TASK_COMPLETE")'
    return code

# ── Display execution result to human ─────────────

def _display_result(task: dict, run_result: dict, attempt: int) -> None:
    status = "✅ SUCCESS" if run_result["success"] else "❌ FAILED"
    print(f"\n  {status} — Attempt {attempt}/3")
    print(f"  Task: {task['title']}")
    if run_result["stdout"]:
        print(f"\n  STDOUT:\n{run_result['stdout']}")
    if run_result["stderr"]:
        print(f"\n  STDERR:\n{run_result['stderr']}")

# ── Main execution entry point ─────────────────────

def execute_task(task: dict) -> bool:
    """
    Executes a single approved task.

    Workflow:
      1. Generate code via LLM
      2. Write to sandbox
      3. Run in subprocess
      4. On failure: attempt correction (max 3 retries total)
      5. Log every step
      6. Return True on success, False on failure

    Never modifies files outside sandbox.
    Never exceeds 3 retry attempts.
    """
    config = _load_config()
    max_retries = config["execution"]["max_retries"]
    task_id = task["id"]

    print(f"\n{'='*60}")
    print(f"  EXECUTION ENGINE — Task: {task['title']}")
    print(f"{'='*60}")

    # Mark task as in_progress
    memory_manager.update_task(task_id, {
        "status": "in_progress",
        "started_at": datetime.now().isoformat()
    })

    memory_manager.write_log(
        level="INFO",
        module="executor",
        task_id=task_id,
        message="Task execution started"
    )

    current_code = None
    last_error = None

    for attempt in range(1, max_retries + 1):
        print(f"\n  ⚙️  Attempt {attempt}/{max_retries}")

        try:
            # Generate or correct code
            if attempt == 1:
                print("  🧠 Generating code via LLM...")
                current_code = _generate_code(task, config)
            else:
                print(f"  🔧 Attempting self-correction (retry {attempt-1})...")
                current_code = _attempt_correction(task, current_code, last_error, config)

            # Write to sandbox
            script_path = _write_script(task_id, current_code, config)

            # Execute
            run_result = _run_script(script_path, task_id)
            _display_result(task, run_result, attempt)

            if run_result["success"]:
                # ── SUCCESS ───────────────────────────────
                memory_manager.update_task(task_id, {
                    "status": "completed",
                    "completed_at": datetime.now().isoformat()
                })
                memory_manager.write_log(
                    level="INFO",
                    module="executor",
                    task_id=task_id,
                    message="Task completed successfully",
                    details={"attempts": attempt}
                )
                notifier.notify_task_completed(task["title"], task.get("goal_id", ""))
                print(f"\n  ✅ Task '{task['title']}' completed on attempt {attempt}.\n")
                return True

            else:
                # ── FAILURE — log and prepare for retry ───
                last_error = run_result["stderr"] or run_result["stdout"]

                memory_manager.update_task(task_id, {
                    "error_log": task.get("error_log", []) + [{
                        "attempt": attempt,
                        "error": last_error,
                        "timestamp": datetime.now().isoformat()
                    }]
                })

                retry_count = memory_manager.increment_retry(task_id)

                memory_manager.write_log(
                    level="WARNING",
                    module="executor",
                    task_id=task_id,
                    message=f"Task failed on attempt {attempt}",
                    details={"error": last_error, "retry_count": retry_count}
                )

                if attempt < max_retries:
                    print(f"  ⏳ Waiting 3 seconds before retry...")
                    time.sleep(3)

        except PermissionError as e:
            memory_manager.write_log(
                level="CRITICAL",
                module="executor",
                task_id=task_id,
                message="Safety violation — path outside sandbox",
                details={"error": str(e)}
            )
            print(f"\n  🚨 SAFETY VIOLATION: {e}")
            print("  Execution halted. No further retries.")

            memory_manager.update_task(task_id, {"status": "failed"})
            return False

        except Exception as e:
            memory_manager.write_log(
                level="ERROR",
                module="executor",
                task_id=task_id,
                message=f"Unexpected error on attempt {attempt}",
                details={"error": str(e)}
            )
            last_error = str(e)
            print(f"\n  ❌ Unexpected error: {e}")

    # ── RETRY LIMIT REACHED ────────────────────────
    memory_manager.update_task(task_id, {"status": "failed"})
    memory_manager.write_log(
        level="ERROR",
        module="executor",
        task_id=task_id,
        message="Task failed — retry limit reached",
        details={"max_retries": max_retries}
    )

    print(f"\n  🛑 RETRY LIMIT REACHED ({max_retries} attempts).")
    print(f"  Task '{task['title']}' marked as FAILED.")
    notifier.notify_task_failed(task["title"], max_retries)
    print("  Human intervention required.\n")
    return False


# ── Execute all tasks for a goal ───────────────────

def execute_goal(goal: dict, tasks: list) -> None:
    """
    Executes all tasks for an approved goal in dependency order.
    Stops if a task fails (dependent tasks cannot proceed).
    """
    completed_ids = set()
    failed = False

    print(f"\n{'='*60}")
    print(f"  STARTING GOAL EXECUTION")
    print(f"  Goal: {goal['description']}")
    print(f"  Tasks: {len(tasks)}")
    print(f"{'='*60}")

    for task in tasks:
        if failed:
            print(f"\n  ⏭️  Skipping '{task['title']}' — upstream task failed.")
            memory_manager.update_task(task["id"], {"status": "failed"})
            continue

        # Check dependencies
        unmet = [d for d in task.get("depends_on", []) if d not in completed_ids]
        if unmet:
            print(f"\n  ⚠️  Cannot execute '{task['title']}' — unmet dependencies.")
            print(f"  Waiting dependencies: {unmet}")
            memory_manager.update_task(task["id"], {"status": "failed"})
            failed = True
            continue

        success = execute_task(task)

        if success:
            completed_ids.add(task["id"])
        else:
            failed = True

    # Update goal status
    final_status = "completed" if not failed else "failed"
    memory_manager.update_goal_status(goal["id"], final_status)

    print(f"\n{'='*60}")
    print(f"  GOAL EXECUTION {'COMPLETE ✅' if not failed else 'FAILED ❌'}")
    print(f"  Status saved to memory.")
    print(f"{'='*60}\n")