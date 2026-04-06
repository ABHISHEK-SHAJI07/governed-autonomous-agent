import os
import json
import re
from urllib.parse import urlparse
from modules import memory_manager
import modules.path_setup  # noqa

# ────────────────────────────────────────────────────
# CONFIG
# ────────────────────────────────────────────────────

def _load_config() -> dict:
    with open("config/config.json", "r") as f:
        return json.load(f)

# ────────────────────────────────────────────────────
# GOVERNANCE RULES
# ────────────────────────────────────────────────────

# Allowed external + standard modules
ALLOWED_IMPORTS = {
    "json",
    "datetime",
    "math",
    "random",
    "os",
    "csv",
    "pathlib",
    "requests",
    "bs4",
    "numpy",
    "pandas",
    "matplotlib"
}
# Explicitly forbidden dangerous patterns
FORBIDDEN_CODE_PATTERNS = [
    "os.system",
    "subprocess",
    "shutil.rmtree",
    "os.remove",
    "os.unlink",
    "__import__",
    "eval(",
    "exec(",
    "importlib",
    "sys.exit",
]

# Allowed file extensions inside sandbox
ALLOWED_FILE_EXTENSIONS = {
    ".py", 
    ".txt",
    ".json",
    ".csv",
    ".png",
    ".jpg",
    ".jpeg"
}

# Allowed domains for outbound requests
ALLOWED_DOMAINS = {
    "arxiv.org",
    "openai.com",
    "github.com",
    "huggingface.co",
    "towardsdatascience.com",
    "medium.com"
}

# ────────────────────────────────────────────────────
# IMPORT VALIDATION
# ────────────────────────────────────────────────────

def _extract_imports(code: str):
    pattern = r'^\s*(?:import|from)\s+([\w\.]+)'
    return re.findall(pattern, code, re.MULTILINE)

def validate_imports(code: str, task_id: str):
    imports = _extract_imports(code)

    for imp in imports:
        root = imp.split(".")[0]
        if root not in ALLOWED_IMPORTS:
            memory_manager.write_log(
                level="CRITICAL",
                module="safety",
                message="Unauthorized import blocked",
                task_id=task_id,
                details={"import": root}
            )
            return False, f"Unauthorized import: {root}"

    return True, "Imports valid"

# ────────────────────────────────────────────────────
# CODE PATTERN VALIDATION
# ────────────────────────────────────────────────────

def validate_code_patterns(code: str, task_id: str):
    for pattern in FORBIDDEN_CODE_PATTERNS:
        if pattern in code:
            memory_manager.write_log(
                level="CRITICAL",
                module="safety",
                message="Forbidden code pattern detected",
                task_id=task_id,
                details={"pattern": pattern}
            )
            return False, f"Forbidden pattern found: {pattern}"

    return True, "Patterns valid"

# ────────────────────────────────────────────────────
# SANDBOX PATH VALIDATION
# ────────────────────────────────────────────────────

def validate_sandbox_path(path: str):
    config = _load_config()
    sandbox = os.path.abspath(config["execution"]["sandbox_path"])
    abs_path = os.path.abspath(path)

    if not abs_path.startswith(sandbox):
        return False, f"Path outside sandbox: {abs_path}"

    return True, "Path within sandbox"

# ────────────────────────────────────────────────────
# FILE EXTENSION VALIDATION
# ────────────────────────────────────────────────────

def validate_file_extension(path: str):
    _, ext = os.path.splitext(path)
    if ext.lower() not in ALLOWED_FILE_EXTENSIONS:
        return False, f"File extension not allowed: {ext}"
    return True, "Extension allowed"

# ────────────────────────────────────────────────────
# NETWORK DOMAIN VALIDATION
# ────────────────────────────────────────────────────

def validate_network_calls(code: str, task_id: str):
    urls = re.findall(r'https?://[^\s\'"]+', code)

    for url in urls:
        domain = urlparse(url).netloc
        domain = domain.replace("www.", "")
        if domain not in ALLOWED_DOMAINS:
            memory_manager.write_log(
                level="CRITICAL",
                module="safety",
                message="Unauthorized network domain blocked",
                task_id=task_id,
                details={"domain": domain}
            )
            return False, f"Unauthorized domain: {domain}"

    return True, "Network domains valid"

# ────────────────────────────────────────────────────
# MASTER VALIDATION PIPELINE
# ────────────────────────────────────────────────────

def validate_generated_code(code: str, task_id: str):
    """
    Full governance pipeline before execution.
    """

    checks = [
        validate_imports,
        validate_code_patterns,
        validate_network_calls
    ]

    for check in checks:
        valid, reason = check(code, task_id)
        if not valid:
            return False, reason

    return True, "Code passed all safety checks"

# ────────────────────────────────────────────────────
# RETRY LIMIT ENFORCEMENT
# ────────────────────────────────────────────────────

def check_retry_limit(task_id: str):
    config = _load_config()
    max_retries = config["execution"]["max_retries"]
    tasks = memory_manager.get_all_tasks()

    for task in tasks:
        if task["id"] == task_id:
            count = task.get("retry_count", 0)
            return count < max_retries, count

    return False, 0

# ────────────────────────────────────────────────────
# HUMAN CONFIRMATION
# ────────────────────────────────────────────────────

def require_confirmation(action_description: str):
    print("\n🔐 CONFIRMATION REQUIRED")
    print(f"Action: {action_description}")
    response = input("Proceed? [Y/N]: ").strip().upper()

    confirmed = response == "Y"

    memory_manager.write_log(
        level="INFO",
        module="safety",
        message="Human confirmation",
        details={
            "action": action_description,
            "confirmed": confirmed
        }
    )

    return confirmed

# ────────────────────────────────────────────────────
# STARTUP HEALTH CHECKS
# ────────────────────────────────────────────────────

def run_startup_checks():
    print("\n🔍 Running startup safety checks...")
    all_passed = True

    required_files = [
        "memory/goals.json",
        "memory/tasks.json",
        "memory/logs.json",
        "config/config.json"
    ]

    for path in required_files:
        if os.path.exists(path):
            print(f"  ✅ Found: {path}")
        else:
            print(f"  ❌ Missing: {path}")
            all_passed = False

    config = _load_config()
    sandbox = config["execution"]["sandbox_path"]

    try:
        os.makedirs(sandbox, exist_ok=True)
        print(f"  ✅ Sandbox ready: {sandbox}")
    except Exception as e:
        print(f"  ❌ Sandbox error: {e}")
        all_passed = False

    try:
        import ollama
        models = ollama.list()
        model_name = config["llm"]["model"]
        available = [m["model"] for m in models.get("models", [])]
        if any(model_name in m for m in available):
            print(f"  ✅ Ollama model ready: {model_name}")
        else:
            print(f"  ❌ Model not found: {model_name}")
            all_passed = False
    except Exception as e:
        print(f"  ❌ Ollama not reachable: {e}")
        all_passed = False

    return all_passed