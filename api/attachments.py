"""AgentBoard — image attachments on task comments.

Humans attach screenshots to explain something; agents must be able to read them.

Endpoints:
    POST   /api/tasks/{id}/attachments   — upload an image (raw bytes or JSON base64)
    GET    /api/tasks/{id}/attachments   — list a task's images
    GET    /api/attachments/{id}         — image bytes (streamed by server.py)
    GET    /api/attachments/{id}?format=base64 — JSON {mime, data_base64, ...} for LLM agents
    DELETE /api/attachments/{id}         — delete an image

Comments embed their images: every comment returned by the API carries an
``attachments`` list, and POST /api/tasks/{id}/comments accepts ``attachment_ids``
(from an earlier upload) or ``images`` (inline base64) to attach them.

Files live in ``uploads/`` next to the database, so they travel with backups
and Docker bind mounts. Only PNG, JPEG, GIF and WebP are accepted, verified by
their magic bytes (no SVG: it can carry scripts).
"""

import base64
import binascii
import json
import os
import re
from pathlib import Path

from api import router, is_authenticated
from config import get_config
from db import get_db, gen_id

MAX_IMAGE_BYTES = 7 * 1024 * 1024  # fits in the 10 MB request cap even as base64
MAX_IMAGES_PER_COMMENT = 10

_EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}


def sniff_image(data: bytes) -> str | None:
    """Return the image MIME type from magic bytes, or None if not a supported image."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def uploads_dir() -> Path:
    db_path = str(get_config()["database"]["path"])
    base = Path(db_path).resolve().parent if db_path != ":memory:" else Path.cwd()
    return base / "uploads"


def _clean_filename(name: str, mime: str) -> str:
    name = os.path.basename(str(name or "").replace("\\", "/")).strip()
    name = re.sub(r"[^\w.\- ()]+", "_", name)[:120].strip(" .")
    stem = os.path.splitext(name)[0] or "image"
    return stem + _EXT[mime]


def attachment_to_dict(row, authed: bool) -> dict:
    d = {
        "id": row["id"],
        "filename": row["filename"],
        "mime": row["mime"],
        "size": row["size"],
        "url": f"/api/attachments/{row['id']}",
        "comment_id": row["comment_id"],
        "created_by": row["created_by"],
        "created_at": row["created_at"],
    }
    if authed:
        # Agents on the same machine can read the file directly (e.g. an image-capable Read tool).
        d["path"] = str(uploads_dir() / row["storage_path"])
    return d


def attachments_by_comment(conn, comment_ids, authed: bool) -> dict:
    """Map comment_id -> [attachment dicts]."""
    ids = [c for c in comment_ids if c]
    if not ids:
        return {}
    out = {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        rows = conn.execute(
            f"SELECT * FROM attachments WHERE comment_id IN ({','.join('?' * len(chunk))}) ORDER BY created_at, rowid",
            chunk,
        ).fetchall()
        for r in rows:
            out.setdefault(r["comment_id"], []).append(attachment_to_dict(r, authed))
    return out


def decode_image_payload(item) -> tuple[bytes | None, str, str]:
    """Decode {filename, data_base64 | data} (data may be a data: URL). Returns (bytes, filename, error)."""
    if not isinstance(item, dict):
        return None, "", "Each image must be an object with data_base64"
    raw = item.get("data_base64") or item.get("data") or ""
    if not isinstance(raw, str) or not raw:
        return None, "", "data_base64 is required"
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[1] if "," in raw else ""
    try:
        data = base64.b64decode(raw, validate=False)
    except (binascii.Error, ValueError):
        return None, "", "data_base64 is not valid base64"
    return data, str(item.get("filename") or "image"), ""


def store_image(conn, task_id: str, data: bytes, filename: str, actor: str,
                comment_id: str | None = None) -> tuple[dict | None, int, str]:
    """Validate and save one image for a task. Caller commits. Returns (row_dict, status, error)."""
    if not data:
        return None, 400, "Empty file"
    if len(data) > MAX_IMAGE_BYTES:
        return None, 413, f"Image too large (max {MAX_IMAGE_BYTES // (1024 * 1024)} MB)"
    mime = sniff_image(data)
    if not mime:
        return None, 400, "Only PNG, JPEG, GIF and WebP images are supported"
    att_id = gen_id()
    rel = f"tasks/{task_id}/{att_id}{_EXT[mime]}"
    dest = uploads_dir() / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    conn.execute(
        """INSERT INTO attachments (id, target_type, target_id, comment_id, filename, mime, size, storage_path, created_by)
           VALUES (?, 'task', ?, ?, ?, ?, ?, ?, ?)""",
        (att_id, task_id, comment_id, _clean_filename(filename, mime), mime, len(data), rel, actor),
    )
    return {"id": att_id, "storage_path": rel}, 201, ""


def remove_files(rows):
    root = uploads_dir().resolve()
    for r in rows:
        try:
            p = (root / r["storage_path"]).resolve()
            p.relative_to(root)
            p.unlink(missing_ok=True)
        except (ValueError, OSError):
            pass


def delete_task_attachments(conn, task_id: str):
    """Remove all attachment rows + files for a task. Caller commits."""
    rows = conn.execute(
        "SELECT storage_path FROM attachments WHERE target_type = 'task' AND target_id = ?", (task_id,)
    ).fetchall()
    conn.execute("DELETE FROM attachments WHERE target_type = 'task' AND target_id = ?", (task_id,))
    remove_files(rows)
    try:
        (uploads_dir() / "tasks" / task_id).rmdir()
    except OSError:
        pass


def resolve_attachment(att_id: str, authed: bool):
    """Return (row, file_path, status, error) for serving an attachment."""
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM attachments WHERE id = ?", (att_id,)).fetchone()
        if not row:
            return None, None, 404, "Attachment not found"
        if not authed and row["target_type"] == "task":
            vis = conn.execute(
                """SELECT p.visibility FROM tasks t JOIN projects p ON p.id = t.project_id
                   WHERE t.id = ?""", (row["target_id"],)
            ).fetchone()
            if vis and vis["visibility"] == "hidden":
                return None, None, 404, "Attachment not found"
        root = uploads_dir().resolve()
        path = (root / row["storage_path"]).resolve()
        try:
            path.relative_to(root)
        except ValueError:
            return None, None, 404, "Attachment not found"
        if not path.is_file():
            return None, None, 404, "Attachment file is missing on disk"
        return row, path, 200, ""
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/api/tasks/{id}/attachments")
def upload_task_attachment(params, query, body, headers):
    task_id = params["id"]
    actor = headers.get("x-actor", "owner")
    ctype = (headers.get("content-type") or "").split(";")[0].strip().lower()

    if ctype == "application/json":
        try:
            item = json.loads(body or b"{}")
        except ValueError:
            return 400, {"error": "Invalid JSON in request body", "code": "BAD_REQUEST"}
        data, filename, err = decode_image_payload(item)
        if err:
            return 400, {"error": err, "code": "VALIDATION_ERROR"}
    else:
        data = body or b""
        filename = (query.get("filename") or ["image"])[0]

    conn = get_db()
    try:
        if not conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone():
            return 404, {"error": f"Task '{task_id}' not found", "code": "NOT_FOUND"}
        res, status, err = store_image(conn, task_id, data, filename, actor)
        if not res:
            return status, {"error": err, "code": "PAYLOAD_TOO_LARGE" if status == 413 else "VALIDATION_ERROR"}
        conn.commit()
        row = conn.execute("SELECT * FROM attachments WHERE id = ?", (res["id"],)).fetchone()
        return 201, {"attachment": attachment_to_dict(row, True)}
    finally:
        conn.close()


@router.get("/api/tasks/{id}/attachments")
def list_task_attachments(params, query, body, headers):
    task_id = params["id"]
    authed = is_authenticated(headers)
    conn = get_db()
    try:
        task = conn.execute(
            "SELECT t.id, p.visibility FROM tasks t JOIN projects p ON p.id = t.project_id WHERE t.id = ?",
            (task_id,),
        ).fetchone()
        if not task or (task["visibility"] == "hidden" and not authed):
            return 404, {"error": f"Task '{task_id}' not found", "code": "NOT_FOUND"}
        rows = conn.execute(
            "SELECT * FROM attachments WHERE target_type = 'task' AND target_id = ? ORDER BY created_at, rowid",
            (task_id,),
        ).fetchall()
        return 200, {"attachments": [attachment_to_dict(r, authed) for r in rows]}
    finally:
        conn.close()


@router.delete("/api/attachments/{id}")
def delete_attachment(params, query, body, headers):
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM attachments WHERE id = ?", (params["id"],)).fetchone()
        if not row:
            return 404, {"error": "Attachment not found", "code": "NOT_FOUND"}
        conn.execute("DELETE FROM attachments WHERE id = ?", (row["id"],))
        conn.commit()
        remove_files([row])
        return 200, {"deleted": True, "id": row["id"]}
    finally:
        conn.close()
