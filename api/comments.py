"""AgentBoard — Comment CRUD for tasks and pages.

Endpoints:
    GET  /api/tasks/{id}/comments  — list comments for task (ASC by created_at)
    POST /api/tasks/{id}/comments  — add comment to task
    GET  /api/pages/{id}/comments  — list comments for page
    POST /api/pages/{id}/comments  — add comment to page
"""

import json
from db import get_db, gen_id
from api import router, is_authenticated
from api.validation import validate_text, MAX_COMMENT_LENGTH


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_body(body: bytes) -> dict:
    """Safely parse JSON body. Returns empty dict on empty body, None on invalid JSON."""
    if not body:
        return {}
    try:
        return json.loads(body)
    except (json.JSONDecodeError, ValueError):
        return None


def _comment_row_to_dict(row) -> dict:
    """Convert a comment Row to a plain dict."""
    return dict(row)


# ---------------------------------------------------------------------------
# GET /api/tasks/{id}/comments — list comments for task
# ---------------------------------------------------------------------------

@router.get("/api/tasks/{id}/comments")
def list_task_comments(params, query, body, headers):
    task_id = params["id"]
    conn = get_db()

    # Verify task exists
    task = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not task:
        conn.close()
        return 404, {"error": f"Task '{task_id}' not found", "code": "NOT_FOUND"}

    rows = conn.execute(
        """SELECT * FROM comments
           WHERE target_type = 'task' AND target_id = ?
           ORDER BY created_at ASC""",
        (task_id,),
    ).fetchall()

    comments = [_comment_row_to_dict(r) for r in rows]
    from api.attachments import attachments_by_comment
    atts = attachments_by_comment(conn, [c["id"] for c in comments], is_authenticated(headers))
    for c in comments:
        c["attachments"] = atts.get(c["id"], [])
    conn.close()
    return 200, {"comments": comments}


# ---------------------------------------------------------------------------
# POST /api/tasks/{id}/comments — add comment to task
# ---------------------------------------------------------------------------

@router.post("/api/tasks/{id}/comments")
def create_task_comment(params, query, body, headers):
    task_id = params["id"]
    data = _parse_body(body)
    if data is None:
        return 400, {"error": "Invalid JSON in request body", "code": "BAD_REQUEST"}
    actor = headers.get("x-actor", "owner")

    from api.attachments import (MAX_IMAGES_PER_COMMENT, attachments_by_comment,
                                 decode_image_payload, remove_files, store_image)

    attachment_ids = data.get("attachment_ids") or []
    images = data.get("images") or []
    if not isinstance(attachment_ids, list) or not all(isinstance(a, str) for a in attachment_ids):
        return 400, {"error": "attachment_ids must be a list of ids", "code": "VALIDATION_ERROR"}
    if not isinstance(images, list):
        return 400, {"error": "images must be a list of {filename, data_base64}", "code": "VALIDATION_ERROR"}
    if len(attachment_ids) + len(images) > MAX_IMAGES_PER_COMMENT:
        return 400, {"error": f"At most {MAX_IMAGES_PER_COMMENT} images per comment", "code": "VALIDATION_ERROR"}
    decoded = []
    for item in images:
        img, filename, err = decode_image_payload(item)
        if err:
            return 400, {"error": err, "code": "VALIDATION_ERROR"}
        decoded.append((img, filename))

    content = validate_text(data.get("content"), MAX_COMMENT_LENGTH, "Comment content")
    if not content and not (attachment_ids or decoded):
        return 400, {"error": "Comment content is required", "code": "VALIDATION_ERROR"}

    conn = get_db()

    # Verify task exists
    task = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not task:
        conn.close()
        return 404, {"error": f"Task '{task_id}' not found", "code": "NOT_FOUND"}

    if attachment_ids:
        found = conn.execute(
            f"""SELECT id FROM attachments WHERE target_type = 'task' AND target_id = ?
                AND comment_id IS NULL AND id IN ({','.join('?' * len(attachment_ids))})""",
            [task_id, *attachment_ids],
        ).fetchall()
        missing = set(attachment_ids) - {r["id"] for r in found}
        if missing:
            conn.close()
            return 400, {"error": f"Unknown or already-used attachment ids for this task: {sorted(missing)}",
                         "code": "VALIDATION_ERROR"}

    comment_id = gen_id()
    conn.execute(
        """INSERT INTO comments (id, target_type, target_id, author, content)
           VALUES (?, 'task', ?, ?, ?)""",
        (comment_id, task_id, actor, content or ""),
    )
    if attachment_ids:
        conn.execute(
            f"UPDATE attachments SET comment_id = ? WHERE id IN ({','.join('?' * len(attachment_ids))})",
            [comment_id, *attachment_ids],
        )
    stored = []
    for img, filename in decoded:
        res, status, err = store_image(conn, task_id, img, filename, actor, comment_id)
        if not res:
            conn.rollback()
            remove_files(stored)  # files already written for this comment
            conn.close()
            return status, {"error": err, "code": "PAYLOAD_TOO_LARGE" if status == 413 else "VALIDATION_ERROR"}
        stored.append(res)

    conn.commit()

    row = conn.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
    comment = _comment_row_to_dict(row)
    comment["attachments"] = attachments_by_comment(conn, [comment_id], True).get(comment_id, [])
    info = conn.execute(
        """SELECT t.title, t.assignee, p.slug FROM tasks t
           LEFT JOIN projects p ON p.id = t.project_id WHERE t.id = ?""",
        (task_id,),
    ).fetchone()
    conn.close()

    # Owner notification (Telegram) — no-op unless configured
    if info:
        import notifier
        notifier.task_comment(
            {"id": task_id, "title": info["title"], "assignee": info["assignee"]},
            actor, content or "", info["slug"] or "", images=len(comment["attachments"]),
        )

    return 201, {"comment": comment}


# ---------------------------------------------------------------------------
# GET /api/pages/{id}/comments — list comments for page
# ---------------------------------------------------------------------------

@router.get("/api/pages/{id}/comments")
def list_page_comments(params, query, body, headers):
    page_id = params["id"]
    conn = get_db()

    # Verify page exists
    page = conn.execute("SELECT id FROM pages WHERE id = ?", (page_id,)).fetchone()
    if not page:
        conn.close()
        return 404, {"error": f"Page '{page_id}' not found", "code": "NOT_FOUND"}

    rows = conn.execute(
        """SELECT * FROM comments
           WHERE target_type = 'page' AND target_id = ?
           ORDER BY created_at ASC""",
        (page_id,),
    ).fetchall()

    comments = [_comment_row_to_dict(r) for r in rows]
    conn.close()
    return 200, {"comments": comments}


# ---------------------------------------------------------------------------
# POST /api/pages/{id}/comments — add comment to page
# ---------------------------------------------------------------------------

@router.post("/api/pages/{id}/comments")
def create_page_comment(params, query, body, headers):
    page_id = params["id"]
    data = _parse_body(body)
    if data is None:
        return 400, {"error": "Invalid JSON in request body", "code": "BAD_REQUEST"}
    actor = headers.get("x-actor", "owner")

    content = validate_text(data.get("content"), MAX_COMMENT_LENGTH, "Comment content")
    if not content:
        return 400, {"error": "Comment content is required", "code": "VALIDATION_ERROR"}

    conn = get_db()

    # Verify page exists
    page = conn.execute("SELECT id FROM pages WHERE id = ?", (page_id,)).fetchone()
    if not page:
        conn.close()
        return 404, {"error": f"Page '{page_id}' not found", "code": "NOT_FOUND"}

    comment_id = gen_id()
    conn.execute(
        """INSERT INTO comments (id, target_type, target_id, author, content)
           VALUES (?, 'page', ?, ?, ?)""",
        (comment_id, page_id, actor, content),
    )

    conn.commit()

    row = conn.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
    comment = _comment_row_to_dict(row)
    conn.close()

    return 201, {"comment": comment}
