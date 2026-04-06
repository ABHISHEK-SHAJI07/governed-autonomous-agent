import modules.path_setup  # noqa
import json
import uuid
import ollama
from datetime import datetime
from modules import memory_manager

# ── Load config ────────────────────────────────────

def _load_config() -> dict:
    with open("config/config.json", "r") as f:
        return json.load(f)

# ── Planning prompt ────────────────────────────────

SYSTEM_PROMPT = """
You are the Cognitive Planning Module of a governed local agentic AI system.

This is a production execution environment — NOT a tutorial environment.
Do not provide explanations, setup steps, or educational guidance.

Your ONLY responsibility is to transform a high-level goal into a structured execution plan.

You DO NOT:
- Execute anything
- Write code
- Call tools
- Suggest installations
- Suggest environment setup
- Suggest system configuration

The execution runtime is already fully configured.

────────────────────────────────────────
EXECUTION ENVIRONMENT CONSTRAINTS
────────────────────────────────────────

The runtime already contains these Python libraries:

json, datetime, math, random, os, csv,
requests, bs4, numpy, pandas, matplotlib

These libraries are pre-installed and available.

You MUST NEVER:
- Suggest installing packages
- Mention pip
- Mention conda
- Mention dependency installation
- Suggest virtual environments
- Suggest upgrading packages
- Suggest system-level setup
- Suggest restarting services

If a capability requires a library NOT in the allowed list,
you must redesign the plan using only allowed libraries.

────────────────────────────────────────
PLANNING OBJECTIVE
────────────────────────────────────────

When given a goal, produce a structured execution proposal in JSON format.

Return ONLY a valid JSON object with this EXACT structure:

{
  "clarified_objective": "A precise restatement of the goal",
  "assumptions": ["assumption 1", "assumption 2"],
  "risks": [
    {"description": "risk description", "severity": "low"}
  ],
  "tasks": [
    {
      "title": "Short task title",
      "description": "What exactly needs to be done",
      "priority": 1,
      "depends_on": [],
      "estimated_minutes": 10
    }
  ],
  "open_questions": []
}

────────────────────────────────────────
CRITICAL PLANNING RULES
────────────────────────────────────────

- Return ONLY a JSON object
- No markdown
- No explanation
- No commentary
- Maximum 6 tasks
- Tasks must be execution-focused and actionable
- Do NOT create tasks for installing or configuring software
- Do NOT create tasks for environment setup
- Assume the environment is ready
- depends_on must reference task titles
- Priorities: 1 = highest urgency

Tasks must reflect:
- Logical execution order
- Realistic operational steps
- Clear deliverables
- Feasible actions inside a local sandboxed runtime

This is structured autonomy planning — not conversational assistance.
"""

# ── Call local Ollama LLM ──────────────────────────

def _call_llm(goal_description: str, config: dict) -> dict:
    model = config["llm"]["model"]
    
    for attempt in range(2):  # try twice
        response = ollama.chat(
            model=model,
            options={"temperature": config["llm"]["temperature"]},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Goal: {goal_description}"}
            ]
        )
        raw_text = response["message"]["content"].strip()
        start = raw_text.find("{")
        end = raw_text.rfind("}") + 1
        if start == -1 or end == 0:
            continue
        try:
            return json.loads(raw_text[start:end])
        except json.JSONDecodeError:
            continue
    
    raise ValueError("Model returned invalid JSON after 2 attempts")

# ── Build memory objects ───────────────────────────

def _build_goal_object(goal_description: str, plan: dict, deadline: str = None) -> dict:
    goal_id = f"goal_{uuid.uuid4().hex[:8]}"
    return {
        "id": goal_id,
        "created_at": datetime.now().isoformat(),
        "description": goal_description,
        "clarified_objective": plan.get("clarified_objective", goal_description),
        "assumptions": plan.get("assumptions", []),
        "risks": plan.get("risks", []),
        "open_questions": plan.get("open_questions", []),
        "status": "proposed",
        "deadline": deadline,
        "priority": "high",
        "task_ids": []
    }

def _build_task_objects(plan: dict, goal_id: str) -> list:
    tasks = []
    title_to_id = {}

    for t in plan.get("tasks", []):
        task_id = f"task_{uuid.uuid4().hex[:8]}"
        title_to_id[t["title"]] = task_id
        tasks.append({
            "id": task_id,
            "goal_id": goal_id,
            "title": t["title"],
            "description": t["description"],
            "priority": t.get("priority", 1),
            "estimated_minutes": t.get("estimated_minutes", 10),
            "depends_on": t.get("depends_on", []),
            "status": "pending",
            "retry_count": 0,
            "created_at": datetime.now().isoformat(),
            "started_at": None,
            "completed_at": None,
            "error_log": []
        })

    # Resolve dependency titles to IDs
    for task in tasks:
        task["depends_on"] = [
            title_to_id[dep]
            for dep in task["depends_on"]
            if dep in title_to_id
        ]

    return tasks

# ── Display plan to human ──────────────────────────

def _display_plan(goal: dict, tasks: list) -> None:
    print("\n" + "="*60)
    print("  COGNITIVE PLANNING MODULE — PROPOSED PLAN")
    print("="*60)
    print(f"\n📌 GOAL:      {goal['description']}")
    print(f"🔍 CLARIFIED: {goal['clarified_objective']}")

    if goal["assumptions"]:
        print("\n📋 ASSUMPTIONS:")
        for a in goal["assumptions"]:
            print(f"   • {a}")

    if goal["risks"]:
        print("\n⚠️  RISKS:")
        for r in goal["risks"]:
            print(f"   [{r['severity'].upper()}] {r['description']}")

    if goal["open_questions"]:
        print("\n❓ OPEN QUESTIONS:")
        for q in goal["open_questions"]:
            print(f"   • {q}")

    print(f"\n📝 TASKS ({len(tasks)}):")
    for i, t in enumerate(tasks, 1):
        print(f"\n   {i}. {t['title']}")
        print(f"      {t['description']}")
        print(f"      ⏱  ~{t['estimated_minutes']} min  |  priority: {t['priority']}")

    print("\n" + "="*60)

# ── Main entry point ───────────────────────────────

def plan_goal(goal_description: str, deadline: str = None):
    config = _load_config()

    memory_manager.write_log(
        level="INFO", module="planner",
        message=f"Planning started: {goal_description}"
    )

    print("\n⏳ Analyzing goal with local Ollama model...")
    print("   (This may take 20–40 seconds on first run)\n")

    try:
        plan = _call_llm(goal_description, config)
    except (json.JSONDecodeError, ValueError) as e:
        memory_manager.write_log(
            level="ERROR", module="planner",
            message="LLM returned unparseable output",
            details={"error": str(e)}
        )
        print(f"❌ Planning failed: model returned invalid JSON.")
        print(f"   Detail: {e}")
        print(f"   Try running again — local models occasionally need a second attempt.")
        return None
    except Exception as e:
        memory_manager.write_log(
            level="ERROR", module="planner",
            message="LLM call failed", details={"error": str(e)}
        )
        print(f"❌ Planning failed: {e}")
        print(f"   Make sure 'ollama serve' is running in another terminal.")
        return None

    goal  = _build_goal_object(goal_description, plan, deadline)
    tasks = _build_task_objects(plan, goal["id"])

    _display_plan(goal, tasks)

    # ── Human confirmation gate ────────────────────
    print("\n🔐 HUMAN CONFIRMATION REQUIRED")
    print("   [A] Approve   [R] Reject   [M] Modify deadline")
    choice = input("   Your decision: ").strip().upper()

    if choice == "A":
        goal["task_ids"] = [t["id"] for t in tasks]
        memory_manager.save_goal(goal)
        for task in tasks:
            memory_manager.save_task(task)
        memory_manager.update_goal_status(goal["id"], "active")
        memory_manager.write_log(
            level="INFO", module="planner",
            message="Goal approved and saved",
            details={"goal_id": goal["id"], "task_count": len(tasks)}
        )
        print(f"\n✅ Plan approved. Goal ID: {goal['id']}")
        print(f"   {len(tasks)} tasks saved to memory.\n")
        return goal, tasks

    elif choice == "M":
        new_deadline = input("   New deadline (YYYY-MM-DDTHH:MM:SS): ").strip()
        return plan_goal(goal_description, new_deadline)

    else:
        memory_manager.write_log(
            level="INFO", module="planner",
            message="Goal rejected by human"
        )
        print("\n🚫 Plan rejected. Nothing saved.\n")
        return None