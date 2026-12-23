"""AgentBoard — Owner notifications (Telegram).

Pushes a short message to the owner's phone when an agent does something
that needs a human: a task enters an approval stage, an agent comments,
a plan is proposed, a discussion closes.

Stdlib only (urllib + threading). Messages are sent from one background
worker thread, so a slow or unreachable Telegram never blocks an API call.

Setup (see AGENTS.md → Notifications):
    AGENTBOARD_TELEGRAM_TOKEN=<bot token from @BotFather>
    AGENTBOARD_TELEGRAM_CHAT_ID=<your chat id>
in the environment or in `.env` next to server.py. Then:
    python notifier.py            # send a test message
    python notifier.py "hello"    # send custom text

Events (config: notifications.telegram.events):
    task.created      — any new task
    task.status       — task enters a notify-worthy stage (default: approval stages)
    task.comment      — comment on a task
    plan.created      — new plan waiting for approval
    plan.status       — plan approved / rejected / executing / done
    discussion.created
    discussion.closed

Actions by actors listed in notifications.ignore_actors (default: "owner")
are never notified — you don't need a ping for what you just did yourself.
"""

import html
import json
import logging
import os
import queue
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from config import BASE_DIR, get_config

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"
MAX_MESSAGE_CHARS = 4096          # Telegram hard limit
_QUEUE_MAX = 200
_MAX_RETRY_WAIT = 30              # seconds, cap for 429 retry_after
_NETWORK_RETRY_WAIT = 3           # seconds before the single retry after a network error

DEFAULT_EVENTS = ["task.status", "task.comment", "plan.created", "discussion.closed"]

_queue: queue.Queue = queue.Queue(maxsize=_QUEUE_MAX)
_worker: threading.Thread | None = None
_worker_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

_env_file_cache: tuple[float, dict] = (0.0, {})


def _read_env_file() -> dict:
    """Parse KEY=VALUE pairs from .env next to server.py (cached by mtime)."""
    global _env_file_cache
    path = BASE_DIR / ".env"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    if _env_file_cache[0] == mtime:
        return _env_file_cache[1]
    values = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[len("export "):]
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[key.strip()] = value
    except OSError:
        return {}
    _env_file_cache = (mtime, values)
    return values


def _env(name: str) -> str:
    """Process environment wins, then the .env file."""
    if name in os.environ:
        return os.environ[name].strip()
    return _read_env_file().get(name, "").strip()


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes", "on")


def _settings() -> dict:
    """Resolve notification settings: env / .env > agentboard.toml > defaults."""
    cfg = get_config().get("notifications", {}) or {}
    tg = cfg.get("telegram", {}) or {}

    enabled_env = _env("AGENTBOARD_TELEGRAM_ENABLED")
    enabled = _truthy(enabled_env) if enabled_env else _truthy(tg.get("enabled", True))

    token = _env("AGENTBOARD_TELEGRAM_TOKEN") or str(tg.get("bot_token", "") or "")
    chat_id = _env("AGENTBOARD_TELEGRAM_CHAT_ID") or str(tg.get("chat_id", "") or "")

    events = tg.get("events")
    if not isinstance(events, list):
        events = DEFAULT_EVENTS
    statuses = tg.get("task_statuses")
    if not isinstance(statuses, list):
        statuses = []
    ignore = cfg.get("ignore_actors")
    if not isinstance(ignore, list):
        ignore = ["owner"]

    return {
        "enabled": bool(enabled and token and chat_id),
        "token": token,
        "chat_id": chat_id,
        "events": {str(e) for e in events},
        "task_statuses": {str(s) for s in statuses},
        "ignore_actors": {str(a).lower() for a in ignore},
        "timeout": int(tg.get("timeout", 30) or 30),
    }


def is_enabled() -> bool:
    """True when Telegram is switched on and has both a token and a chat id."""
    return _settings()["enabled"]


def _public_url() -> str:
    """Base URL used for dashboard links in messages ('' = no links).

    AGENTBOARD_PUBLIC_URL > notifications.public_url > public_url.txt.
    """
    url = _env("AGENTBOARD_PUBLIC_URL")
    if not url:
        url = str((get_config().get("notifications", {}) or {}).get("public_url", "") or "")
    if not url:
        try:
            lines = (BASE_DIR / "public_url.txt").read_text(encoding="utf-8").split()
            url = lines[0] if lines else ""
        except OSError:
            url = ""
    url = url.strip().rstrip("/")
    return url if url.startswith(("http://", "https://")) else ""


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------

def _plain(text: str) -> str:
    """Strip our HTML markup for a plain-text resend."""
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def _post(settings: dict, text: str, parse_mode: str | None) -> tuple[bool, int, str, int]:
    """One sendMessage call. Returns (ok, http_status, description, retry_after)."""
    fields = {
        "chat_id": settings["chat_id"],
        "text": text[:MAX_MESSAGE_CHARS],
        "disable_web_page_preview": "true",
    }
    if parse_mode:
        fields["parse_mode"] = parse_mode
    req = urllib.request.Request(
        f"{API_BASE}/bot{settings['token']}/sendMessage",
        data=urllib.parse.urlencode(fields).encode("utf-8"),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=settings["timeout"]) as resp:
            return True, resp.status, "ok", 0
    except urllib.error.HTTPError as e:
        description, retry_after = e.reason or "", 0
        try:
            body = json.loads(e.read().decode("utf-8", "replace"))
            description = body.get("description", description)
            retry_after = int((body.get("parameters") or {}).get("retry_after", 0) or 0)
        except (ValueError, OSError):
            pass
        return False, e.code, str(description), retry_after
    except (urllib.error.URLError, OSError) as e:
        # Never include the request URL here — it contains the bot token.
        return False, 0, str(getattr(e, "reason", e)), 0


def _send(text: str, settings: dict | None = None) -> tuple[bool, str]:
    """Send one HTML message. Blocking — call from the worker or the CLI."""
    settings = settings or _settings()
    if not settings["enabled"]:
        return False, "Telegram notifications are not configured"

    ok, status, description, retry_after = _post(settings, text, "HTML")
    if not ok and status == 429:
        time.sleep(min(max(retry_after, 1), _MAX_RETRY_WAIT))
        ok, status, description, _ = _post(settings, text, "HTML")
    elif not ok and status == 0:
        # Timeout / connection error: one retry. A lost approval ping costs more
        # than the rare duplicate when the first attempt did get through.
        time.sleep(_NETWORK_RETRY_WAIT)
        ok, status, description, _ = _post(settings, text, "HTML")
    if not ok and status == 400 and "parse" in description.lower():
        # Malformed markup must not cost us the notification.
        ok, status, description, _ = _post(settings, _plain(text), None)

    if not ok:
        logger.warning("Telegram notification failed (%s): %s", status or "network", description)
    return ok, description


def send_now(text: str) -> tuple[bool, str]:
    """Send synchronously and report the result (used by the CLI test)."""
    return _send(text)


def _run_worker():
    while True:
        job = _queue.get()
        try:
            text = job()
            if text:
                _send(text)
        except Exception:
            logger.exception("Notification job failed")
        finally:
            _queue.task_done()


def _enqueue(job) -> bool:
    """Queue a job (a callable returning message text or None) for the worker."""
    global _worker
    with _worker_lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run_worker, name="notifier", daemon=True)
            _worker.start()
    try:
        _queue.put_nowait(job)
        return True
    except queue.Full:
        logger.warning("Notification queue full — dropping message")
        return False


def flush(timeout: float = 5.0) -> bool:
    """Wait until queued notifications are sent. Returns False on timeout."""
    deadline = time.monotonic() + timeout
    while _queue.unfinished_tasks:
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


# ---------------------------------------------------------------------------
# Message building
# ---------------------------------------------------------------------------

def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=False)


def _clip(text, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _who(actor: str) -> str:
    """Normalise an actor / created_by value ('agent:kai' → 'kai')."""
    actor = str(actor or "").strip()
    return actor[len("agent:"):] if actor.lower().startswith("agent:") else actor


def _wanted(event: str, actor: str) -> bool:
    """Cheap synchronous gate: configured, event enabled, actor not ignored."""
    s = _settings()
    if not s["enabled"] or event not in s["events"]:
        return False
    return _who(actor).lower() not in s["ignore_actors"]


def _is_approval_stage(stage: dict) -> bool:
    if "approval" in stage:
        return bool(stage["approval"])
    return stage.get("key") in ("proposed", "review")


def _project_info(slug: str) -> dict:
    """Project display name and stages ({key: stage dict}) for a slug."""
    info = {"name": slug or "", "stages": {}}
    if not slug:
        return info
    try:
        from api.validation import parse_stages
        from db import get_db
        conn = get_db()
        row = conn.execute(
            "SELECT name, statuses FROM projects WHERE slug = ?", (slug,)
        ).fetchone()
        conn.close()
        if row:
            info["name"] = row["name"] or slug
            info["stages"] = {str(s["key"]): s for s in parse_stages(row["statuses"])}
    except Exception:
        logger.debug("Project lookup failed for %s", slug, exc_info=True)
    return info


def _project_line(name: str) -> str:
    """'📁 Project: <name>' — every message says which project it is about."""
    return f"📁 Project: {_esc(name)}" if name else ""


def _target_project(item: dict) -> str:
    """Project name of a discussion's target task/page ('' if it has none)."""
    table = {"task": "tasks", "page": "pages"}.get(str(item.get("target_type") or ""))
    target_id = item.get("target_id")
    if not table or not target_id:
        return ""
    try:
        from db import get_db
        conn = get_db()
        row = conn.execute(
            f"SELECT p.name FROM {table} t JOIN projects p ON p.id = t.project_id WHERE t.id = ?",
            (target_id,),
        ).fetchone()
        conn.close()
        return (row["name"] or "") if row else ""
    except Exception:
        logger.debug("Target project lookup failed", exc_info=True)
        return ""


def _stage_label(info: dict, key: str) -> str:
    stage = info["stages"].get(key) or {}
    return str(stage.get("label") or key or "?")


def _status_notifies(info: dict, status: str) -> bool:
    """Is entering `status` worth a ping? Explicit list wins, else approval stages."""
    wanted = _settings()["task_statuses"]
    if wanted:
        return "*" in wanted or status in wanted
    stage = info["stages"].get(status)
    if stage is None:
        return status in ("proposed", "review")
    return _is_approval_stage(stage)


def _link(path: str, label: str) -> str:
    base = _public_url()
    return f'<a href="{html.escape(base + "/" + path, quote=True)}">{_esc(label)}</a>' if base else ""


def _join(*lines: str) -> str:
    return "\n".join(line for line in lines if line)


def _task_lines(task: dict, info: dict, slug: str) -> tuple[str, str]:
    """Shared tail of a task message: meta line and board link."""
    meta = []
    if task.get("assignee"):
        meta.append(f"👤 {_esc(task['assignee'])}")
    if task.get("priority") and task["priority"] != "none":
        meta.append(f"⚡ {_esc(task['priority'])}")
    return " · ".join(meta), _link(f"#project/{slug}/board", "Buka board")


# ---------------------------------------------------------------------------
# Event hooks — called from webhook.py and API handlers. Never raise.
# ---------------------------------------------------------------------------

def _safe(fn):
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception:
            logger.exception("Notifier hook %s failed", fn.__name__)
            return None
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


@_safe
def task_created(task: dict, actor: str, project_slug: str):
    """New task. Pings if 'task.created' is on, or it starts in a notify-worthy stage."""
    creator = _who(task.get("created_by") or actor)
    any_new = _wanted("task.created", creator)
    if not any_new and not _wanted("task.status", creator):
        return
    task = dict(task)

    def build():
        info = _project_info(project_slug)
        status = task.get("status", "")
        needs_you = _status_notifies(info, status)
        if not any_new and not needs_you:
            return None
        meta, link = _task_lines(task, info, project_slug)
        return _join(
            "🆕 <b>Task baru</b>",
            _project_line(info["name"]),
            f"<b>{_esc(_clip(task.get('title'), 200))}</b>",
            f"Status: {_esc(_stage_label(info, status))} · oleh {_esc(creator)}",
            meta,
            "⏳ Menunggu approval kamu" if needs_you else "",
            link,
        )

    _enqueue(build)


@_safe
def task_status_changed(task: dict, old_status: str, new_status: str,
                        actor: str, project_slug: str):
    """Task moved to another stage. Pings only for notify-worthy stages."""
    if not _wanted("task.status", actor):
        return
    task = dict(task)

    def build():
        info = _project_info(project_slug)
        if not _status_notifies(info, new_status):
            return None
        stage = info["stages"].get(new_status)
        approval = _is_approval_stage(stage) if stage else new_status in ("proposed", "review")
        meta, link = _task_lines(task, info, project_slug)
        return _join(
            f"🔔 <b>{_esc(_stage_label(info, new_status))}</b>",
            _project_line(info["name"]),
            f"<b>{_esc(_clip(task.get('title'), 200))}</b>",
            f"{_esc(_stage_label(info, old_status))} → {_esc(_stage_label(info, new_status))}"
            f" · oleh {_esc(_who(actor))}",
            meta,
            "⏳ Menunggu approval kamu" if approval else "",
            link,
        )

    _enqueue(build)


@_safe
def task_comment(task: dict, author: str, text: str, project_slug: str, images: int = 0):
    """Someone commented on a task."""
    if not _wanted("task.comment", author):
        return
    task = dict(task)

    def build():
        info = _project_info(project_slug)
        return _join(
            f"💬 <b>{_esc(_who(author))}</b> berkomentar",
            _project_line(info["name"]),
            f"<b>{_esc(_clip(task.get('title'), 200))}</b>",
            _esc(_clip(text, 400)),
            f"📎 {images} gambar" if images else "",
            _link(f"#project/{project_slug}/board", "Buka board"),
        )

    _enqueue(build)


@_safe
def plan_created(plan: dict, actor: str, project_slug: str):
    """New plan waiting for approval."""
    creator = _who(plan.get("created_by") or actor)
    if not _wanted("plan.created", creator):
        return
    plan = dict(plan)

    def build():
        info = _project_info(project_slug)
        steps = plan.get("steps") or []
        return _join(
            "📝 <b>Plan baru</b>",
            _project_line(info["name"]),
            f"<b>{_esc(_clip(plan.get('description'), 300))}</b>",
            f"{len(steps)} langkah · oleh {_esc(creator)}",
            "⏳ Menunggu approval kamu",
            _link(f"#project/{project_slug}/plans", "Buka plans"),
        )

    _enqueue(build)


@_safe
def plan_status_changed(plan: dict, old_status: str, new_status: str,
                        project_slug: str, actor: str = ""):
    """Plan approved / rejected / executing / done."""
    if not _wanted("plan.status", actor):
        return
    plan = dict(plan)

    def build():
        info = _project_info(project_slug)
        return _join(
            f"📝 <b>Plan {_esc(new_status)}</b>",
            _project_line(info["name"]),
            f"<b>{_esc(_clip(plan.get('description'), 300))}</b>",
            f"{_esc(old_status)} → {_esc(new_status)}"
            + (f" · oleh {_esc(_who(actor))}" if actor else ""),
            _link(f"#project/{project_slug}/plans", "Buka plans"),
        )

    _enqueue(build)


@_safe
def discussion_created(discussion: dict, actor: str):
    """New discussion opened."""
    if not _wanted("discussion.created", actor):
        return
    discussion = dict(discussion)

    def build():
        return _join(
            "🗣 <b>Diskusi baru</b>",
            _project_line(_target_project(discussion)),
            f"<b>{_esc(_clip(discussion.get('title'), 200))}</b>",
            _esc(_clip(discussion.get("context"), 300)),
            f"oleh {_esc(_who(actor))}",
            _link("#discussions", "Buka diskusi"),
        )

    _enqueue(build)


@_safe
def discussion_closed(discussion: dict, actor: str):
    """Discussion closed or reached consensus."""
    if not _wanted("discussion.closed", actor):
        return
    discussion = dict(discussion)

    def build():
        status = discussion.get("status", "closed")
        return _join(
            f"{'✅' if status == 'consensus' else '🔒'} <b>Diskusi {_esc(status)}</b>",
            _project_line(_target_project(discussion)),
            f"<b>{_esc(_clip(discussion.get('title'), 200))}</b>",
            f"Ronde {_esc(discussion.get('current_round', 1))} · oleh {_esc(_who(actor))}",
            _link("#discussions", "Buka diskusi"),
        )

    _enqueue(build)


# ---------------------------------------------------------------------------
# CLI — `python notifier.py [text]` sends a test message
# ---------------------------------------------------------------------------

def _main(argv: list[str]) -> int:
    s = _settings()
    if not s["token"] or not s["chat_id"]:
        print("Telegram belum dikonfigurasi. Isi AGENTBOARD_TELEGRAM_TOKEN dan "
              "AGENTBOARD_TELEGRAM_CHAT_ID di .env (lihat .env.example).")
        return 1
    if not s["enabled"]:
        print("Telegram dimatikan (AGENTBOARD_TELEGRAM_ENABLED / notifications.telegram.enabled).")
        return 1
    text = " ".join(argv).strip()
    message = _esc(text) if text else _join(
        "✅ <b>AgentBoard terhubung</b>",
        "Notifikasi Telegram aktif.",
        f"Event: {_esc(', '.join(sorted(s['events'])))}",
        _link("", "Buka dashboard"),
    )
    ok, detail = send_now(message)
    print("Terkirim ✔" if ok else f"Gagal: {detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
