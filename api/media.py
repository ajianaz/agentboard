"""Local files and folders referenced in a task — play media, show images, read markdown,
open in Finder / Explorer.

Agents often report files in a task ("File final: /Users/me/proj/out/EP-003.mp4",
a project-relative "outputs/shorts/EP-002.mp4", "Storyboard: /Users/me/proj/out/board.jpg",
or "Detail: /Users/me/proj/ideas.md"). These helpers resolve such a path to a real file
so the UI can stream the media, show the image, render the markdown document, and
reveal any of them in the OS file manager. A folder ("Episode: /Users/me/proj/episodes/ep-12/")
is opened in the file manager.

Safety: a path is only served if the exact string appears in that task's title,
description or comments, and only for audio/video, image or markdown extensions. That
keeps the endpoints from becoming a generic "read any file on disk" hole. Folders are
never listed or read — an authenticated user can only have one opened in the file manager.
"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from api import router, is_authenticated
from db import get_db

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg"}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS | IMAGE_EXTS
DOC_EXTS = {".md", ".markdown", ".mdx"}
DOC_MAX_BYTES = 2 * 1024 * 1024  # markdown is rendered in the browser; keep it sane

MEDIA_TYPES = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime",
    ".webm": "video/webm", ".mkv": "video/x-matroska",
    ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav",
    ".aac": "audio/aac", ".ogg": "audio/ogg", ".flac": "audio/flac",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif",
    ".svg": "image/svg+xml",
}

# Absolute paths mentioned anywhere in text, used to infer a project root
# for relative paths ("outputs/x.mp4" next to "/Users/me/proj/outputs/y.mp4").
_ABS_PATH_RE = re.compile(r"(?:~|/)[\w.\-/]+")

# Anything in task text that looks like a path and might be a folder: "/a/b", "~/a/b/",
# "out/shorts/". Whether it really is one is decided on disk, never by the text.
_DIR_TOKEN_RE = re.compile(r"(?<![\w:/.~\-])(?:~/|\./|/)?(?:[\w.\-]+/)+[\w.\-]*")
DIR_SCAN_LIMIT = 200  # distinct candidates checked per task


def _task_context(conn, task_id: str):
    """Return (task_row, project_row, task_text) or (None, None, '')."""
    task = conn.execute(
        "SELECT id, project_id, title, description FROM tasks WHERE id = ?", (task_id,)
    ).fetchone()
    if not task:
        return None, None, ""
    project = conn.execute(
        "SELECT id, visibility, metadata FROM projects WHERE id = ?", (task["project_id"],)
    ).fetchone()
    comments = conn.execute(
        "SELECT content FROM comments WHERE target_type = 'task' AND target_id = ?", (task_id,)
    ).fetchall()
    text = "\n".join([task["title"] or "", task["description"] or ""] + [c["content"] or "" for c in comments])
    return task, project, text


def _project_text(conn, project_id: str) -> str:
    rows = conn.execute(
        """SELECT c.content FROM comments c JOIN tasks t ON t.id = c.target_id
           WHERE c.target_type = 'task' AND t.project_id = ?
           ORDER BY c.created_at DESC LIMIT 500""",
        (project_id,),
    ).fetchall()
    return "\n".join(r["content"] or "" for r in rows)


def _candidates(raw: str, media_root: str, texts):
    expanded = os.path.expanduser(raw)
    if os.path.isabs(expanded):
        yield Path(expanded)
        return
    rel = raw
    while rel.startswith("./"):
        rel = rel[2:]
    if media_root:
        yield Path(os.path.expanduser(media_root)) / rel
    first = rel.split("/", 1)[0]
    if not first or first == "..":
        return
    seen = set()
    for text in texts:
        for m in _ABS_PATH_RE.finditer(text):
            abs_path = os.path.expanduser(m.group(0))
            idx = abs_path.find("/" + first + "/")
            if idx <= 0:
                continue
            root = abs_path[:idx]
            if root in seen:
                continue
            seen.add(root)
            yield Path(root) / rel


def resolve_task_media(task_id: str, raw: str, authed: bool):
    """Resolve a media path mentioned in a task. Returns (Path|None, status, error)."""
    return resolve_task_file(task_id, raw, authed, MEDIA_EXTS, "Not a supported audio, video or image file")


def resolve_task_doc(task_id: str, raw: str, authed: bool):
    """Resolve a markdown path mentioned in a task. Returns (Path|None, status, error)."""
    return resolve_task_file(task_id, raw, authed, DOC_EXTS, "Not a markdown file")


def resolve_task_file(task_id: str, raw: str, authed: bool, exts, ext_error: str):
    """Resolve a path mentioned in a task to a file with one of `exts`.

    Returns (Path|None, status, error).
    """
    return _resolve_task_path(
        task_id, raw, authed,
        accept=lambda p: p.suffix.lower() in exts and p.is_file(),
        precheck=lambda r: "" if Path(r).suffix.lower() in exts else ext_error)


def resolve_task_reveal(task_id: str, raw: str):
    """Resolve a path the file manager may show: a media/markdown file, or any folder."""
    exts = MEDIA_EXTS | DOC_EXTS
    return _resolve_task_path(
        task_id, raw, True,
        accept=lambda p: p.is_dir() or (p.suffix.lower() in exts and p.is_file()))


def _media_root(project) -> str:
    try:
        meta = json.loads(project["metadata"] or "{}") if project else {}
    except (TypeError, ValueError):
        meta = {}
    return str(meta.get("media_root") or "").strip() if isinstance(meta, dict) else ""


def _resolve_task_path(task_id: str, raw: str, authed: bool, accept, precheck=None):
    """Resolve a path mentioned in a task to something on disk that `accept`s.

    Returns (Path|None, status, error).
    """
    raw = (raw or "").strip()
    if not raw or "\x00" in raw or len(raw) > 1024:
        return None, 400, "Invalid path"
    err = precheck(raw) if precheck else ""
    if err:
        return None, 400, err

    conn = get_db()
    try:
        task, project, text = _task_context(conn, task_id)
        if not task:
            return None, 404, "Task not found"
        if project and project["visibility"] == "hidden" and not authed:
            return None, 404, "Task not found"
        if raw not in text:
            return None, 403, "Path is not referenced by this task"

        def texts():
            yield text
            yield _project_text(conn, task["project_id"])

        for cand in _candidates(raw, _media_root(project), texts()):
            try:
                resolved = cand.resolve()
            except (OSError, RuntimeError):
                continue
            if accept(resolved):
                return resolved, 200, ""
        return None, 404, "File not found on disk"
    finally:
        conn.close()


def task_folders(task_id: str):
    """Paths in a task's text that are folders on disk, as written. None if no such task."""
    conn = get_db()
    try:
        task, project, text = _task_context(conn, task_id)
        if not task:
            return None
        media_root = _media_root(project)
        cache = {}

        def texts():
            yield text
            if "project" not in cache:
                cache["project"] = _project_text(conn, task["project_id"])
            yield cache["project"]

        def is_dir(raw):
            for cand in _candidates(raw, media_root, texts()):
                try:
                    if cand.resolve().is_dir():
                        return True
                except (OSError, RuntimeError):
                    continue
            return False

        found, seen = [], set()
        for m in _DIR_TOKEN_RE.finditer(text):
            token = m.group(0)
            if len(token) > 1024:
                continue
            absolute = token.startswith(("/", "~/"))
            # A relative path must say it is a folder ("out/shorts/") — "and/or" is not one.
            if not absolute and not (token.endswith("/") and token.count("/") >= 2):
                continue
            # "…in /Users/me/proj." — the full stop belongs to the sentence.
            variants = [token] if token.endswith("/") else [token, token.rstrip(".-")]
            for raw in variants:
                if not raw or raw in seen:
                    continue
                if len(seen) >= DIR_SCAN_LIMIT:
                    return found
                seen.add(raw)
                if is_dir(raw):
                    found.append(raw)
                    break
        return found
    finally:
        conn.close()


def media_type(path: Path) -> str:
    return MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


def media_kind(path: Path) -> str:
    ext = path.suffix.lower()
    return "video" if ext in VIDEO_EXTS else "image" if ext in IMAGE_EXTS else "audio"


def _reveal_command(path: Path, platform: str = sys.platform):
    """Command that shows `path` in the file manager: a folder is opened, a file is selected."""
    # A folder with an extension may be a bundle (Foo.app) that the OS would launch
    # instead of opening, so it is only selected, like a file.
    as_folder = path.is_dir() and not path.suffix
    if platform == "darwin":
        return ["open", str(path)] if as_folder else ["open", "-R", str(path)]
    if platform.startswith("win"):
        return ["explorer", str(path)] if as_folder else ["explorer", "/select,", str(path)]
    return ["xdg-open", str(path if as_folder else path.parent)]


def _reveal(path: Path):
    cmd = _reveal_command(path)
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


# GET /api/tasks/{id}/media is served directly by server.py (raw bytes, Range support).

@router.get("/api/tasks/{id}/media/info")
def media_info(params, query, body, headers):
    raw = (query.get("path") or [""])[0]
    path, status, err = resolve_task_media(params["id"], raw, is_authenticated(headers))
    if not path:
        return status, {"error": err, "code": "NOT_FOUND" if status == 404 else "VALIDATION_ERROR"}
    return 200, {"path": str(path), "size": path.stat().st_size, "kind": media_kind(path)}


@router.post("/api/tasks/{id}/media/reveal")
def media_reveal(params, query, body, headers):
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        return 400, {"error": "Invalid JSON", "code": "VALIDATION_ERROR"}
    raw = data.get("path", "") if isinstance(data, dict) else ""
    path, status, err = resolve_task_reveal(params["id"], raw if isinstance(raw, str) else "")
    if not path:
        return status, {"error": err, "code": "NOT_FOUND" if status == 404 else "VALIDATION_ERROR"}
    try:
        _reveal(path)
    except OSError as exc:
        return 500, {"error": f"Could not open file manager: {exc}", "code": "REVEAL_FAILED"}
    return 200, {"revealed": str(path), "kind": "folder" if path.is_dir() else "file"}


@router.get("/api/tasks/{id}/media/folders")
def media_folders(params, query, body, headers):
    """Folder paths mentioned in a task, so the UI can offer to open them.

    Only an authenticated caller can open a folder, so only they learn which paths exist.
    """
    if not is_authenticated(headers):
        return 200, {"folders": []}
    folders = task_folders(params["id"])
    if folders is None:
        return 404, {"error": "Task not found", "code": "NOT_FOUND"}
    return 200, {"folders": folders}


@router.get("/api/tasks/{id}/doc")
def task_doc(params, query, body, headers):
    """Return a markdown file mentioned in a task, for the in-app reader."""
    raw = (query.get("path") or [""])[0]
    path, status, err = resolve_task_doc(params["id"], raw, is_authenticated(headers))
    if not path:
        return status, {"error": err, "code": "NOT_FOUND" if status == 404 else "VALIDATION_ERROR"}
    stat = path.stat()
    if stat.st_size > DOC_MAX_BYTES:
        return 400, {"error": f"File is too large to preview ({stat.st_size / 1048576:.1f} MB)",
                     "code": "VALIDATION_ERROR"}
    try:
        content = path.read_bytes().decode("utf-8", errors="replace")
    except OSError as exc:
        return 500, {"error": f"Could not read file: {exc.strerror or exc}", "code": "READ_FAILED"}
    modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return 200, {"path": str(path), "name": path.name, "size": stat.st_size,
                 "modified": modified, "content": content}
