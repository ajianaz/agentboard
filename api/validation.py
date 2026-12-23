"""Reusable input validation helpers for AgentBoard API endpoints.

Provides enum validation, length limits, and sanitization utilities
to ensure consistent input handling across all endpoints.
"""

from typing import Any
import json
import re

# ---------------------------------------------------------------------------
# Valid enum sets — match the system's actual values (not arbitrary subsets)
# ---------------------------------------------------------------------------

VALID_STATUSES = frozenset({
    "todo", "proposed", "in_progress", "review", "done",
    "rejected", "repurposed",
})

# ---------------------------------------------------------------------------
# Workflow stages (per-project task statuses)
# ---------------------------------------------------------------------------
# Each project stores its board columns in projects.statuses as a JSON list of
# {"key", "label", "color", "approval"}. Task status must be one of the
# project's stage keys, or one of SYSTEM_STATUSES which are always accepted:
#   proposed — HITL proposal entry point
#   rejected — HITL rejection (not shown as a column)
#   done     — completion; KPI and stats count status = 'done'

SYSTEM_STATUSES = frozenset({"proposed", "rejected", "done"})
REQUIRED_STAGES = ("proposed", "done")  # enforced by the settings UI
MAX_STAGES = 20
STAGE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_]{0,39}$")
STAGE_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULT_STAGES = [
    {"key": "proposed", "label": "Proposed", "color": "#f59e0b", "approval": True},
    {"key": "todo", "label": "To Do", "color": "#6b7280", "approval": False},
    {"key": "in_progress", "label": "In Progress", "color": "#3b82f6", "approval": False},
    {"key": "review", "label": "Review", "color": "#8b5cf6", "approval": True},
    {"key": "done", "label": "Done", "color": "#22c55e", "approval": False},
]


def parse_stages(raw: Any) -> list[dict]:
    """Return a project's stages list from the DB value (JSON string or list)."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            raw = None
    if not isinstance(raw, list) or not raw:
        return [dict(s) for s in DEFAULT_STAGES]
    return [s for s in raw if isinstance(s, dict) and s.get("key")]


def allowed_statuses(stages: list[dict]) -> set[str]:
    """Statuses a task in a project with these stages may take."""
    return {str(s["key"]) for s in stages} | SYSTEM_STATUSES


def default_status(stages: list[dict]) -> str:
    """Status for a new task created without an explicit status."""
    keys = [str(s["key"]) for s in stages]
    if "todo" in keys:
        return "todo"
    for k in keys:
        if k not in ("proposed", "rejected"):
            return k
    return "proposed"


def validate_stages(value: Any) -> tuple[list[dict] | None, str | None]:
    """Validate and normalise a stages list. Returns (stages, error)."""
    if not isinstance(value, list) or not value:
        return None, "statuses must be a non-empty list"
    if len(value) > MAX_STAGES:
        return None, f"statuses cannot have more than {MAX_STAGES} stages"
    cleaned, seen = [], set()
    for i, st in enumerate(value):
        if not isinstance(st, dict):
            return None, f"statuses[{i}] must be an object"
        key = str(st.get("key") or "").strip().lower()
        if not STAGE_KEY_RE.match(key):
            return None, f"statuses[{i}].key '{key}' must be lowercase letters, digits or underscores (max 40)"
        if key == "rejected":
            return None, "'rejected' is a system status and cannot be a stage"
        if key in seen:
            return None, f"Duplicate stage key '{key}'"
        seen.add(key)
        label = str(st.get("label") or key.replace("_", " ").title()).strip()[:50]
        color = str(st.get("color") or "#6b7280").strip()
        if not STAGE_COLOR_RE.match(color):
            return None, f"statuses[{i}].color must be a hex color like #3b82f6"
        cleaned.append({"key": key, "label": label, "color": color,
                        "approval": bool(st.get("approval", False))})
    return cleaned, None


VALID_PRIORITIES = frozenset({
    "none", "low", "medium", "high", "critical",
})

VALID_TASK_TYPES = frozenset({
    # Engineering
    "milestone", "feature", "task", "bugfix", "chore", "refactor",
    # Design & Content
    "design", "content", "copywriting", "review",
    # Marketing & Sales
    "campaign", "outreach", "analytics",
    # Operations & Planning
    "planning", "operations", "research", "meeting",
    # Hierarchy (v0.7)
    "mission", "slice",
})

MAX_TYPE_LENGTH = 30

VALID_VISIBILITIES = frozenset({"public", "hidden"})

VALID_DISCUSSION_STATUSES = frozenset({"open", "closed", "consensus"})

VALID_PLAN_STATUSES = frozenset({
    "proposed", "approved", "executing", "done", "rejected",
})

VALID_VERDICTS = frozenset({"approve", "conditional", "reject", ""})

# ---------------------------------------------------------------------------
# Length limits
# ---------------------------------------------------------------------------

MAX_TITLE_LENGTH = 500
MAX_DESCRIPTION_LENGTH = 10000
MAX_COMMENT_LENGTH = 10000
MAX_NAME_LENGTH = 200
MAX_SLUG_LENGTH = 60
MAX_CONTENT_LENGTH = 500000  # pages can be large markdown documents

MAX_STEPS_LENGTH = 50000  # plans steps JSON array can be large
MAX_CONTEXT_LENGTH = 50000  # plan context/background text


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def validate_enum(value: Any, valid_set: frozenset, default: str | None = None) -> str | None:
    """Validate that *value* is a member of *valid_set* after stripping.

    Returns the stripped value if valid, *default* otherwise.
    """
    if not value or not isinstance(value, str):
        return default
    stripped = value.strip()
    if stripped in valid_set:
        return stripped
    return default


def validate_length(value: str, max_len: int, field_name: str = "field") -> tuple[bool, str]:
    """Validate string length. Returns (is_valid, error_message_or_empty).

    Always returns the truncated-safe string as the second element on success.
    """
    if len(value) > max_len:
        return False, f"{field_name} exceeds maximum length of {max_len} characters (got {len(value)})"
    return True, ""


def sanitize_string(value: Any, max_len: int | None = None) -> str:
    """Strip whitespace from a value, optionally enforce max length.

    Returns empty string for None / non-string input.
    """
    if not value or not isinstance(value, str):
        return ""
    result = value.strip()
    if max_len is not None and len(result) > max_len:
        result = result[:max_len]
    return result


def validate_title(value: Any, max_len: int = MAX_TITLE_LENGTH, field_name: str = "title") -> tuple[str | None, str | None]:
    """Validate a title field: must be non-empty string within length limit.

    Returns (sanitized_value, error_message).
    On success error_message is None; on failure sanitized_value is None.
    """
    if not value or not isinstance(value, str):
        return None, f"{field_name} is required"
    title = value.strip()
    if not title:
        return None, f"{field_name} is required"
    if len(title) > max_len:
        return None, f"{field_name} exceeds maximum length of {max_len} characters (got {len(title)})"
    return title, None


def validate_task_type(value: Any, default: str = "task") -> tuple[str, str | None]:
    """Validate task type: accepts any preset type OR a well-formatted custom type.

    Preset types (VALID_TASK_TYPES) are the curated list. Custom types are
    accepted if they match: lowercase alphanumeric, hyphens, underscores,
    max MAX_TYPE_LENGTH chars, starts with a letter.

    Returns (validated_type, error_message).
    On success error_message is None.
    """
    import re

    if not value or not isinstance(value, str):
        return default, None

    stripped = value.strip().lower()
    if not stripped:
        return default, None

    if len(stripped) > MAX_TYPE_LENGTH:
        return default, f"Task type exceeds max {MAX_TYPE_LENGTH} chars (got {len(stripped)})"

    # Preset types pass immediately
    if stripped in VALID_TASK_TYPES:
        return stripped, None

    # Custom types: must match [a-z][a-z0-9_-]*
    if re.match(r'^[a-z][a-z0-9_-]*$', stripped):
        return stripped, None

    return default, f"Invalid type '{value}': use preset types or custom (lowercase a-z, 0-9, hyphens, underscores)"


def validate_text(value: Any, max_len: int = MAX_DESCRIPTION_LENGTH, field_name: str = "description") -> str:
    """Validate a free-text field: strip whitespace and enforce max length.

    Returns the sanitized string (truncated if too long). Never fails.
    """
    if not value or not isinstance(value, str):
        return ""
    text = value.strip()
    if len(text) > max_len:
        text = text[:max_len]
    return text


VALID_STEP_STATUSES = frozenset({
    "pending", "in_progress", "done", "failed", "skipped",
})

MAX_STEP_RESULT_LENGTH = 10000


def validate_steps(value: Any) -> tuple[list, str | None]:
    """Validate plan steps: must be a JSON array of objects with 'title' field.

    Each step should have: {title: str, description?: str, order?: int}
    Optional step-level tracking fields: {status?, result?, started_at?, completed_at?}
    If status is provided it must be one of VALID_STEP_STATUSES.
    Returns (validated_steps_list, error_message).
    """
    if value is None:
        return [], None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (json.JSONDecodeError, ValueError):
            return [], "Steps must be a valid JSON array"
    if not isinstance(value, list):
        return [], "Steps must be a JSON array"
    if len(value) > 100:
        value = value[:100]
    validated = []
    for i, step in enumerate(value):
        if not isinstance(step, dict):
            return [], f"Step {i+1} must be an object"
        if "title" not in step or not isinstance(step["title"], str) or not step["title"].strip():
            return [], f"Step {i+1} must have a non-empty 'title'"
        entry: dict[str, Any] = {
            "title": step["title"].strip()[:500],
            "description": step.get("description", "")[:2000] if isinstance(step.get("description"), str) else "",
            "order": step.get("order", i + 1) if isinstance(step.get("order"), int) else (i + 1),
        }
        # Validate optional step-level tracking fields
        if "status" in step:
            if not isinstance(step["status"], str) or step["status"] not in VALID_STEP_STATUSES:
                return [], f"Step {i+1} has invalid status: must be one of {sorted(VALID_STEP_STATUSES)}"
            entry["status"] = step["status"]
        if "result" in step:
            result = step["result"] if isinstance(step["result"], str) else str(step["result"])
            entry["result"] = result[:MAX_STEP_RESULT_LENGTH]
        if "started_at" in step and isinstance(step["started_at"], str):
            entry["started_at"] = step["started_at"].strip()
        if "completed_at" in step and isinstance(step["completed_at"], str):
            entry["completed_at"] = step["completed_at"].strip()
        validated.append(entry)
    return validated, None
