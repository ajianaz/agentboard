"""E2E Integration tests for AgentBoard API.

Spins up a real AgentBoard server subprocess with a temp database,
then exercises all critical CRUD flows via HTTP — exactly like a real client.

Each test class uses the same server session (session-scoped fixture).
Tests are isolated by using unique slugs/identifiers per test.

Covers:
  - Auth (public read, write protection)
  - Project, Task, Page, Plan, Discussion, Message, Comment CRUD
  - Search (FTS5), Stats, Activity, Export/Import
  - Edge cases: 404, 400, 409, delete cascades
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------------------
# Server fixture — subprocess approach (avoids import caching issues)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def server():
    """Start AgentBoard as a subprocess with temp DB. Yields (base_url, api_key)."""

    tmpdir = tempfile.mkdtemp(prefix="ab_e2e_")
    db_path = os.path.join(tmpdir, "agentboard.db")
    api_key = "e2e_test_key_ab123xyz"

    # Find a free port dynamically to avoid conflicts with stale processes
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    # Start server
    env = os.environ.copy()
    env["AGENTBOARD_PORT"] = str(port)
    env["AGENTBOARD_HOST"] = "127.0.0.1"
    env["AGENTBOARD_DB_PATH"] = db_path
    env["AGENTBOARD_API_KEY"] = api_key
    env["AGENTBOARD_PUBLIC_READ"] = "true"

    proc = subprocess.Popen(
        [sys.executable, "server.py"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,  # merge for debugging
    )

    base_url = f"http://127.0.0.1:{port}"

    # Wait for server to be ready
    for i in range(40):
        # Also check if the child process has exited (bind failure)
        ret = proc.poll()
        if ret is not None:
            out = proc.stdout.read().decode()
            pytest.fail(f"Server process exited prematurely (code {ret}):\n{out[:1000]}")
        try:
            r = urllib.request.urlopen(f"{base_url}/api/health", timeout=2)
            if r.status == 200:
                break
        except (ConnectionRefusedError, urllib.error.URLError, OSError):
            time.sleep(0.15)
    else:
        proc.kill()
        out = proc.stdout.read().decode()
        pytest.fail(f"Server failed to start:\n{out[:1000]}")

    # Expose proc for debugging
    server._proc = proc

    yield base_url, api_key

    # Print server errors on cleanup
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    out = proc.stdout.read().decode()
    # Print last 30 lines of server output for debugging
    lines = out.strip().split('\n')
    error_lines = [l for l in lines if any(kw in l for kw in ['Error', 'Traceback', 'Operational'])]
    if error_lines:
        print(f"\n[server stderr — last {min(len(error_lines), 30)} error lines]")
        for e in error_lines[-30:]:
            print(f"  {e}")

    # Cleanup temp dir
    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def api(method, url, body=None, api_key=None, query_params=None):
    """Make HTTP request. Returns (status, data)."""
    if query_params:
        from urllib.parse import urlencode
        url = f"{url}?{urlencode(query_params)}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    try:
        r = urllib.request.urlopen(req, timeout=10)
        return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}


_counter = 0

def _uid():
    """Generate a unique test identifier (no hyphens — FTS5 treats bare numbers as column refs)."""
    global _counter
    _counter += 1
    return f"{os.getpid()}{_counter}"


def create_project(base, key, name="Test", slug=None):
    if slug is None:
        slug = name.lower().replace(" ", "-") + "-" + _uid()[:6]
    s, d = api("POST", f"{base}/api/projects", {"name": name, "slug": slug}, key)
    assert s == 201, f"create_project failed: {s} {d}"
    return d["project"]


# ===========================================================================
# Tests — Auth
# ===========================================================================

class TestAuthE2E:
    def test_public_read_works_without_key(self, server):
        base, _ = server
        s, d = api("GET", f"{base}/api/projects")
        assert s == 200

    def test_write_requires_key(self, server):
        base, _ = server
        s, _ = api("POST", f"{base}/api/projects", {"name": "X", "slug": f"x-{_uid()}"})
        assert s == 401

    def test_write_succeeds_with_key(self, server):
        base, key = server
        s, d = api("POST", f"{base}/api/projects", {"name": "OK", "slug": f"auth-ok-{_uid()}"}, key)
        assert s == 201

    def test_health_always_public(self, server):
        base, _ = server
        s, d = api("GET", f"{base}/api/health")
        assert s == 200
        assert d["status"] == "ok"


# ===========================================================================
# Tests — Projects CRUD
# ===========================================================================

class TestProjectsE2E:
    def test_list_projects(self, server):
        base, key = server
        create_project(base, key, "List Test")
        s, d = api("GET", f"{base}/api/projects")
        assert s == 200
        assert len(d["projects"]) >= 1

    def test_get_project_by_slug(self, server):
        base, key = server
        p = create_project(base, key, "Slug Test")
        s, d = api("GET", f"{base}/api/projects/{p['slug']}")
        assert s == 200
        assert d["project"]["slug"] == p["slug"]

    def test_update_project(self, server):
        base, key = server
        p = create_project(base, key, "Update Test")
        s, d = api("PATCH", f"{base}/api/projects/{p['slug']}", {"description": "updated"}, key)
        assert s == 200

    def test_delete_project_archives(self, server):
        base, key = server
        p = create_project(base, key, "Delete Test")
        s, d = api("DELETE", f"{base}/api/projects/{p['slug']}", api_key=key)
        assert s == 200

    def test_404_for_unknown_slug(self, server):
        base, _ = server
        s, _ = api("GET", f"{base}/api/projects/nonexistent-slug-xyz")
        assert s == 404


# ===========================================================================
# Tests — Tasks CRUD (full lifecycle)
# ===========================================================================

class TestTasksE2E:
    def _mk_task(self, base, key, slug, **kw):
        data = {"title": "E2E task", "status": "todo"}
        data.update(kw)
        s, d = api("POST", f"{base}/api/projects/{slug}/tasks", data, key)
        assert s == 201, f"create_task: {s} {d}"
        return d["task"]

    def test_full_lifecycle(self, server):
        """Create → Read → Update → Delete → Verify 404."""
        base, key = server
        p = create_project(base, key, "Task Lifecycle")
        task = self._mk_task(base, key, p["slug"], title="Lifecycle Test")
        tid = task["id"]
        assert tid

        # Read
        s, d = api("GET", f"{base}/api/tasks/{tid}")
        assert s == 200
        assert d["task"]["title"] == "Lifecycle Test"

        # Update
        s, d = api("PATCH", f"{base}/api/tasks/{tid}", {"status": "in_progress"}, key)
        assert s == 200
        assert d["task"]["status"] == "in_progress"

        # Delete
        s, d = api("DELETE", f"{base}/api/tasks/{tid}", api_key=key)
        assert s == 200
        assert d.get("deleted") is True

        # Verify gone
        s, _ = api("GET", f"{base}/api/tasks/{tid}")
        assert s == 404

    def test_list_and_filter(self, server):
        base, key = server
        p = create_project(base, key, "Task Filter")
        slug = p["slug"]
        self._mk_task(base, key, slug, title="Filter A", status="todo")
        self._mk_task(base, key, slug, title="Filter B", status="done")
        self._mk_task(base, key, slug, title="Filter C", status="review")

        s, d = api("GET", f"{base}/api/projects/{slug}/tasks")
        assert s == 200
        assert len(d.get("tasks", [])) >= 3

        s, d = api("GET", f"{base}/api/projects/{slug}/tasks", query_params={"status": "done"})
        assert s == 200
        assert all(t["status"] == "done" for t in d.get("tasks", []))

    def test_task_with_metadata(self, server):
        base, key = server
        p = create_project(base, key, "Task Meta")
        task = self._mk_task(base, key, p["slug"],
                             title="Meta Task", assignee="e2e-bot",
                             tags=["bug", "urgent"], priority="high")
        assert task["assignee"] == "e2e-bot"
        assert "bug" in task["tags"]
        assert task["priority"] == "high"

    def test_status_progression(self, server):
        """todo → in_progress → review → done."""
        base, key = server
        p = create_project(base, key, "Status Flow")
        task = self._mk_task(base, key, p["slug"], title="Status Test")
        for status in ["in_progress", "review", "done"]:
            s, d = api("PATCH", f"{base}/api/tasks/{task['id']}", {"status": status}, key)
            assert s == 200, f"status {status}: {s} {d}"

    def test_reject_proposed_with_reason_then_restore(self, server):
        """Owner rejects a proposed idea with a reason (as comment), then restores it."""
        base, key = server
        p = create_project(base, key, "Reject Ideas")
        tid = self._mk_task(base, key, p["slug"], title="Idea to reject", status="proposed")["id"]

        s, d = api("PATCH", f"{base}/api/tasks/{tid}",
                   {"status": "rejected", "comment": "✕ Rejected: overlaps EP-030"}, key)
        assert s == 200 and d["task"]["status"] == "rejected"

        s, d = api("GET", f"{base}/api/tasks/{tid}")
        task = d.get("task", d)
        assert any(c["content"] == "✕ Rejected: overlaps EP-030" for c in task["comments"])

        s, d = api("PATCH", f"{base}/api/tasks/{tid}", {"status": "proposed"}, key)
        assert s == 200 and d["task"]["status"] == "proposed"

        s, d = api("GET", f"{base}/api/activity", query_params={"project": p["slug"]}, api_key=key)
        assert s == 200
        actions = [a["action"] for a in d["activity"] if a.get("target_id") == tid]
        assert "rejected" in actions and "restored" in actions


# ===========================================================================
# Tests — Workflow stages (per-project statuses)
# ===========================================================================

class TestWorkflowStagesE2E:
    CHAIN = [
        {"key": "proposed", "label": "Proposed", "color": "#f59e0b", "approval": True},
        {"key": "todo", "label": "To Do", "color": "#6b7280"},
        {"key": "in_progress", "label": "In Progress", "color": "#3b82f6"},
        {"key": "review", "label": "Review", "color": "#8b5cf6", "approval": True},
        {"key": "leader_approved", "label": "Leader Approved", "color": "#06b6d4", "approval": True},
        {"key": "human_approved", "label": "Human Approved", "color": "#10b981", "approval": True},
        {"key": "done", "label": "Done", "color": "#22c55e"},
    ]

    def _mk(self, base, key, slug, status=None):
        body = {"title": "Stage task"}
        if status:
            body["status"] = status
        return api("POST", f"{base}/api/projects/{slug}/tasks", body, key)

    def test_custom_stage_accepted_after_adding(self, server):
        base, key = server
        slug = create_project(base, key, "Stages Custom")["slug"]
        s, d = self._mk(base, key, slug, "leader_approved")
        assert s == 400, "unknown stage must be rejected before it exists"

        s, d = api("PATCH", f"{base}/api/projects/{slug}", {"statuses": self.CHAIN}, key)
        assert s == 200, d
        assert [st["key"] for st in d["project"]["statuses"]] == [st["key"] for st in self.CHAIN]
        assert d["project"]["statuses"][4]["approval"] is True

        s, d = self._mk(base, key, slug, "leader_approved")
        assert s == 201, d
        tid = d["task"]["id"]
        s, d = api("PATCH", f"{base}/api/tasks/{tid}", {"status": "human_approved"}, key)
        assert s == 200 and d["task"]["status"] == "human_approved"
        s, d = api("PATCH", f"{base}/api/tasks/{tid}", {"status": "done"}, key)
        assert s == 200 and d["task"]["completed_at"]

    def test_status_outside_stages_rejected(self, server):
        base, key = server
        slug = create_project(base, key, "Stages Strict")["slug"]
        stages = [st for st in self.CHAIN if st["key"] != "review"]
        s, d = api("PATCH", f"{base}/api/projects/{slug}", {"statuses": stages}, key)
        assert s == 200, d
        s, d = self._mk(base, key, slug, "review")
        assert s == 400 and d["code"] == "VALIDATION_ERROR"
        # system statuses always allowed
        for st in ("proposed", "rejected", "done"):
            s, d = self._mk(base, key, slug, st)
            assert s == 201, (st, d)

    def test_default_status_uses_first_work_stage(self, server):
        base, key = server
        slug = create_project(base, key, "Stages Default")["slug"]
        stages = [{"key": "proposed", "label": "P"}, {"key": "backlog", "label": "Backlog"},
                  {"key": "done", "label": "Done"}]
        s, d = api("PATCH", f"{base}/api/projects/{slug}", {"statuses": stages}, key)
        assert s == 200, d
        s, d = self._mk(base, key, slug)
        assert s == 201 and d["task"]["status"] == "backlog"

    def test_cannot_remove_stage_in_use(self, server):
        base, key = server
        slug = create_project(base, key, "Stages InUse")["slug"]
        s, d = self._mk(base, key, slug, "review")
        assert s == 201
        stages = [st for st in self.CHAIN if st["key"] != "review"]
        s, d = api("PATCH", f"{base}/api/projects/{slug}", {"statuses": stages}, key)
        assert s == 409 and d["code"] == "STAGE_IN_USE"
        assert d["stages"] == {"review": 1}

    def test_invalid_stage_definitions(self, server):
        base, key = server
        slug = create_project(base, key, "Stages Invalid")["slug"]
        bad = [
            [],
            [{"key": "Has Space"}],
            [{"key": "todo"}, {"key": "todo"}],
            [{"key": "rejected"}],
            [{"key": "todo", "color": "blue"}],
        ]
        for stages in bad:
            s, d = api("PATCH", f"{base}/api/projects/{slug}", {"statuses": stages}, key)
            assert s == 400, (stages, s, d)

    def test_webhook_task_update_respects_stages(self, server):
        base, key = server
        slug = create_project(base, key, "Stages Webhook")["slug"]
        api("PATCH", f"{base}/api/projects/{slug}", {"statuses": self.CHAIN}, key)
        ref = f"WH-{_uid()}"
        s, d = api("POST", f"{base}/api/projects/{slug}/tasks", {"title": f"{ref} task"}, key)
        assert s == 201
        s, d = api("POST", f"{base}/api/webhook/task-update",
                   {"agent": "e2e", "task_ref": ref, "status": "leader_approved"}, key)
        assert s == 200, d
        s, d = api("POST", f"{base}/api/webhook/task-update",
                   {"agent": "e2e", "task_ref": ref, "status": "nonexistent_stage"}, key)
        assert s == 400, d


# ===========================================================================
# Tests — Pages CRUD
# ===========================================================================

class TestPagesE2E:
    def _mk_page(self, base, key, slug, **kw):
        data = {"title": "E2E Page", "content": "hello"}
        data.update(kw)
        s, d = api("POST", f"{base}/api/projects/{slug}/pages", data, key)
        assert s == 201, f"create_page: {s} {d}"
        return d["page"]

    def test_full_lifecycle(self, server):
        base, key = server
        p = create_project(base, key, "Page LC")
        page = self._mk_page(base, key, p["slug"], title="Page Test")
        pid = page["id"]

        s, d = api("PATCH", f"{base}/api/pages/{pid}", {"title": "Updated", "content": "new"}, key)
        assert s == 200
        assert d["page"]["title"] == "Updated"

        s, d = api("DELETE", f"{base}/api/pages/{pid}", api_key=key)
        assert s == 200

    def test_nested_pages(self, server):
        base, key = server
        p = create_project(base, key, "Nested")
        parent = self._mk_page(base, key, p["slug"], title="Parent")
        child = self._mk_page(base, key, p["slug"], title="Child", parent_id=parent["id"])
        assert child["parent_id"] == parent["id"]
        assert child["depth"] == 1


# ===========================================================================
# Tests — Plans CRUD
# ===========================================================================

class TestPlansE2E:
    def _mk_plan(self, base, key, slug):
        s, d = api("POST", f"{base}/api/projects/{slug}/plans",
                   {"title": "E2E Plan", "description": "test"}, key)
        assert s == 201, f"create_plan: {s} {d}"
        return d["plan"]

    def test_full_lifecycle(self, server):
        base, key = server
        p = create_project(base, key, "Plan LC")
        plan = self._mk_plan(base, key, p["slug"])
        pid = plan["id"]

        s, d = api("GET", f"{base}/api/plans/{pid}", api_key=key)
        assert s == 200

        s, d = api("PATCH", f"{base}/api/plans/{pid}", {"title": "Updated Plan"}, key)
        assert s == 200

        s, d = api("DELETE", f"{base}/api/plans/{pid}", api_key=key)
        assert s == 200

    def test_list_plans(self, server):
        base, key = server
        p = create_project(base, key, "Plan List")
        self._mk_plan(base, key, p["slug"])
        self._mk_plan(base, key, p["slug"])
        s, d = api("GET", f"{base}/api/projects/{p['slug']}/plans")
        assert s == 200
        assert len(d.get("plans", [])) >= 2


# ===========================================================================
# Tests — Discussions
# ===========================================================================

class TestDiscussionsE2E:
    def _mk_disc(self, base, key):
        s, d = api("POST", f"{base}/api/discussions",
                   {"title": "E2E Disc", "content": "test"}, key)
        assert s == 201, f"create_disc: {s} {d}"
        return d  # discussions return flat dict, not {"discussion": {...}}

    def test_full_lifecycle(self, server):
        base, key = server
        disc = self._mk_disc(base, key)
        did = disc["id"]

        s, d = api("GET", f"{base}/api/discussions/{did}", api_key=key)
        assert s == 200

        s, d = api("DELETE", f"{base}/api/discussions/{did}", api_key=key)
        assert s == 200

    def test_list_discussions(self, server):
        base, key = server
        self._mk_disc(base, key)
        s, d = api("GET", f"{base}/api/discussions", api_key=key)
        assert s == 200
        assert len(d.get("discussions", d.get("items", []))) >= 1


# ===========================================================================
# Tests — Messages
# ===========================================================================

class TestMessagesE2E:
    def test_create_and_list(self, server):
        base, key = server
        s, d = api("POST", f"{base}/api/messages",
                   {"from_agent": "e2e", "to_agent": "test", "content": "hello"}, key)
        assert s == 201
        assert d["message"]["id"]

        s, d = api("GET", f"{base}/api/messages", api_key=key)
        assert s == 200
        assert len(d.get("messages", [])) >= 1

    def test_delete_message(self, server):
        base, key = server
        s, d = api("POST", f"{base}/api/messages",
                   {"from_agent": "e2e", "to_agent": "test", "content": "del me"}, key)
        mid = d["message"]["id"]
        s, d = api("DELETE", f"{base}/api/messages/{mid}", api_key=key)
        assert s == 200


# ===========================================================================
# Tests — Comments
# ===========================================================================

class TestCommentsE2E:
    def test_add_and_list(self, server):
        base, key = server
        p = create_project(base, key, "Comments")
        s, td = api("POST", f"{base}/api/projects/{p['slug']}/tasks",
                    {"title": "Comment Target"}, key)
        assert s == 201
        tid = td["task"]["id"]

        api("POST", f"{base}/api/tasks/{tid}/comments", {"author": "bot1", "content": "first"}, key)
        api("POST", f"{base}/api/tasks/{tid}/comments", {"author": "bot2", "content": "second"}, key)

        s, d = api("GET", f"{base}/api/tasks/{tid}/comments")
        assert s == 200
        assert len(d.get("comments", [])) >= 2


class TestTaskMediaE2E:
    """Video/audio/image paths mentioned in comments can be streamed and revealed; folders opened."""

    def _setup(self, server, tmp_path):
        base, key = server
        root = tmp_path / "proj"
        (root / "outputs" / "shorts").mkdir(parents=True)
        payload = bytes(range(256)) * 40  # 10240 bytes
        (root / "outputs" / "shorts" / "EP-001.mp4").write_bytes(payload)
        (root / "outputs" / "shorts" / "EP-002.mp4").write_bytes(payload[:100])
        (root / "notes.txt").write_text("secret")
        slug = create_project(base, key, "Media")["slug"]
        s, td = api("POST", f"{base}/api/projects/{slug}/tasks", {"title": "Render"}, key)
        tid = td["task"]["id"]
        abs_path = str(root / "outputs" / "shorts" / "EP-001.mp4")
        api("POST", f"{base}/api/tasks/{tid}/comments",
            {"author": "bot", "content": f"File final: {abs_path} (10 KB)"}, key)
        api("POST", f"{base}/api/tasks/{tid}/comments",
            {"author": "bot", "content": "Also outputs/shorts/EP-002.mp4 and " + str(root / "notes.txt")}, key)
        return base, key, slug, tid, abs_path, payload

    def _get(self, url, headers=None):
        req = urllib.request.Request(url, headers=headers or {})
        try:
            r = urllib.request.urlopen(req, timeout=10)
            return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def test_stream_full_and_range(self, server, tmp_path):
        from urllib.parse import quote
        base, key, slug, tid, abs_path, payload = self._setup(server, tmp_path)
        url = f"{base}/api/tasks/{tid}/media?path={quote(abs_path)}"
        s, h, data = self._get(url)
        assert s == 200 and data == payload
        assert h["Content-Type"] == "video/mp4" and h["Accept-Ranges"] == "bytes"
        s, h, data = self._get(url, {"Range": "bytes=100-199"})
        assert s == 206 and data == payload[100:200]
        assert h["Content-Range"] == f"bytes 100-199/{len(payload)}"
        s, h, data = self._get(url, {"Range": "bytes=-10"})
        assert s == 206 and data == payload[-10:]
        s, _, _ = self._get(url, {"Range": "bytes=999999-"})
        assert s == 416

    def test_relative_path_resolved_from_sibling_absolute_path(self, server, tmp_path):
        base, key, slug, tid, abs_path, payload = self._setup(server, tmp_path)
        s, d = api("GET", f"{base}/api/tasks/{tid}/media/info", query_params={"path": "outputs/shorts/EP-002.mp4"})
        assert s == 200, d
        assert d["path"].endswith("outputs/shorts/EP-002.mp4") and d["size"] == 100 and d["kind"] == "video"

    def test_media_root_setting_used_for_relative_paths(self, server, tmp_path):
        base, key, slug, tid, abs_path, payload = self._setup(server, tmp_path)
        other = tmp_path / "elsewhere" / "outputs" / "shorts"
        other.mkdir(parents=True)
        (other / "EP-002.mp4").write_bytes(b"x" * 7)
        api("PATCH", f"{base}/api/projects/{slug}", {"metadata": {"media_root": str(tmp_path / "elsewhere")}}, key)
        s, d = api("GET", f"{base}/api/tasks/{tid}/media/info", query_params={"path": "outputs/shorts/EP-002.mp4"})
        assert s == 200 and d["size"] == 7

    def test_only_referenced_media_paths_are_served(self, server, tmp_path):
        base, key, slug, tid, abs_path, payload = self._setup(server, tmp_path)
        unreferenced = abs_path.replace("EP-001", "EP-002")
        s, d = api("GET", f"{base}/api/tasks/{tid}/media/info", query_params={"path": unreferenced})
        assert s == 403
        s, d = api("GET", f"{base}/api/tasks/{tid}/media/info", query_params={"path": str(tmp_path / "proj" / "notes.txt")})
        assert s == 400
        s, d = api("GET", f"{base}/api/tasks/{tid}/media/info", query_params={"path": "/etc/../etc/passwd.mp4"})
        assert s == 403
        s, d = api("POST", f"{base}/api/tasks/{tid}/media/reveal", {"path": unreferenced}, key)
        assert s == 403
        s, d = api("POST", f"{base}/api/tasks/{tid}/media/reveal", {"path": abs_path})
        assert s == 401, "reveal must require auth"

    def test_image_in_comment_is_served(self, server, tmp_path):
        from urllib.parse import quote
        base, key, slug, tid, abs_path, payload = self._setup(server, tmp_path)
        png = b"\x89PNG\r\n\x1a\n" + bytes(64)
        img = tmp_path / "proj" / "out" / "storyboard.jpg"
        img.parent.mkdir(parents=True)
        img.write_bytes(png)
        (tmp_path / "proj" / "out" / "other.png").write_bytes(png)
        api("POST", f"{base}/api/tasks/{tid}/comments",
            {"author": "bot", "content": f"Storyboard: {img}"}, key)
        s, d = api("GET", f"{base}/api/tasks/{tid}/media/info", query_params={"path": str(img)})
        assert s == 200 and d["kind"] == "image" and d["size"] == len(png), d
        s, h, data = self._get(f"{base}/api/tasks/{tid}/media?path={quote(str(img))}")
        assert s == 200 and data == png
        assert h["Content-Type"] == "image/jpeg" and h["X-Content-Type-Options"] == "nosniff"
        assert "default-src 'none'" in h["Content-Security-Policy"]
        # A sibling image the task never mentions stays private.
        s, d = api("GET", f"{base}/api/tasks/{tid}/media/info",
                   query_params={"path": str(tmp_path / "proj" / "out" / "other.png")})
        assert s == 403
        # Video responses are not given the image-only CSP.
        s, h, _ = self._get(f"{base}/api/tasks/{tid}/media?path={quote(abs_path)}")
        assert s == 200 and "Content-Security-Policy" not in h

    def test_folders_mentioned_in_task_are_listed(self, server, tmp_path):
        base, key, slug, tid, abs_path, payload = self._setup(server, tmp_path)
        root = tmp_path / "proj"
        episode = root / "episodes" / "sambal-minum-air-es"
        episode.mkdir(parents=True)
        (root / "episodes" / "private").mkdir()
        api("POST", f"{base}/api/tasks/{tid}/comments", {"author": "bot", "content": (
            f"Folder episode: {episode}/ lalu cek {root}/episodes. "
            f"Juga outputs/shorts/ dan/atau {root}/notes.txt, /nope/missing/, https://example.com/a/b/"
        )}, key)
        url = f"{base}/api/tasks/{tid}/media/folders"
        s, d = api("GET", url, api_key=key)
        assert s == 200, d
        # As written in the task: trailing slash kept, sentence full stop dropped,
        # relative folder resolved; files, missing paths and URLs are left out.
        assert d["folders"] == [f"{episode}/", f"{root}/episodes", "outputs/shorts/"], d
        # Which paths exist is only told to someone who could open them.
        s, d = api("GET", url)
        assert s == 200 and d["folders"] == []
        s, d = api("GET", f"{base}/api/tasks/0000000000000000/media/folders", api_key=key)
        assert s == 404
        # Opening follows the same rules as files: referenced by the task, and authenticated.
        s, d = api("POST", f"{base}/api/tasks/{tid}/media/reveal", {"path": str(root / "episodes" / "private")}, key)
        assert s == 403
        s, d = api("POST", f"{base}/api/tasks/{tid}/media/reveal", {"path": "/nope/missing/"}, key)
        assert s == 404
        s, d = api("POST", f"{base}/api/tasks/{tid}/media/reveal", {"path": f"{episode}/"})
        assert s == 401, "opening a folder must require auth"

    def test_reveal_opens_folders_and_selects_files(self, tmp_path):
        from api.media import _reveal_command
        folder = tmp_path / "episodes"
        folder.mkdir()
        bundle = tmp_path / "Tool.app"
        bundle.mkdir()
        clip = tmp_path / "clip.mp4"
        clip.write_bytes(b"x")
        assert _reveal_command(folder, "darwin") == ["open", str(folder)]
        assert _reveal_command(clip, "darwin") == ["open", "-R", str(clip)]
        # A bundle is a folder the OS would launch — select it, never open it.
        assert _reveal_command(bundle, "darwin") == ["open", "-R", str(bundle)]
        assert _reveal_command(folder, "win32") == ["explorer", str(folder)]
        assert _reveal_command(clip, "win32") == ["explorer", "/select,", str(clip)]
        assert _reveal_command(folder, "linux") == ["xdg-open", str(folder)]
        assert _reveal_command(clip, "linux") == ["xdg-open", str(tmp_path)]


class TestTaskDocE2E:
    """Markdown files mentioned in a task can be read by the in-app reader."""

    def _setup(self, server, tmp_path):
        base, key = server
        root = tmp_path / "proj"
        (root / "bank-ide").mkdir(parents=True)
        body = "# Batch 01\n\n| ID | Judul |\n|---|---|\n| `#001` | Ide pertama — café ☕ |\n"
        (root / "bank-ide" / "batch-01.md").write_text(body, encoding="utf-8")
        (root / "bank-ide" / "batch-02.md").write_text("# Batch 02\n", encoding="utf-8")
        (root / "bank-ide" / "private.md").write_text("# secret\n", encoding="utf-8")
        (root / "notes.txt").write_text("secret")
        abs_path = str(root / "bank-ide" / "batch-01.md")
        slug = create_project(base, key, "Docs")["slug"]
        s, td = api("POST", f"{base}/api/projects/{slug}/tasks", {
            "title": "Bank ide",
            "description": f"Detail Lengkap: {abs_path}\n(Geser kartu ini dari Proposed -> To Do)",
        }, key)
        tid = td["task"]["id"]
        api("POST", f"{base}/api/tasks/{tid}/comments",
            {"author": "bot", "content": "Lanjutan: bank-ide/batch-02.md, catatan " + str(root / "notes.txt")}, key)
        return base, key, slug, tid, root, abs_path, body

    def test_doc_in_description_is_returned(self, server, tmp_path):
        base, key, slug, tid, root, abs_path, body = self._setup(server, tmp_path)
        s, d = api("GET", f"{base}/api/tasks/{tid}/doc", query_params={"path": abs_path})
        assert s == 200, d
        assert d["content"] == body and d["name"] == "batch-01.md"
        assert d["size"] == len(body.encode("utf-8")) and d["path"].endswith("bank-ide/batch-01.md")
        assert len(d["modified"]) == 19

    def test_relative_doc_in_comment_is_resolved(self, server, tmp_path):
        base, key, slug, tid, root, abs_path, body = self._setup(server, tmp_path)
        s, d = api("GET", f"{base}/api/tasks/{tid}/doc", query_params={"path": "bank-ide/batch-02.md"})
        assert s == 200, d
        assert d["content"] == "# Batch 02\n"

    def test_only_referenced_markdown_is_served(self, server, tmp_path):
        base, key, slug, tid, root, abs_path, body = self._setup(server, tmp_path)
        s, d = api("GET", f"{base}/api/tasks/{tid}/doc", query_params={"path": str(root / "bank-ide" / "private.md")})
        assert s == 403
        s, d = api("GET", f"{base}/api/tasks/{tid}/doc", query_params={"path": str(root / "notes.txt")})
        assert s == 400, "only markdown extensions are readable"
        s, d = api("GET", f"{base}/api/tasks/{tid}/doc", query_params={"path": str(root / "bank-ide" / "gone.md")})
        assert s == 403
        s, d = api("GET", f"{base}/api/tasks/0000000000000000/doc", query_params={"path": abs_path})
        assert s == 404
        # A referenced path that is not on disk
        api("POST", f"{base}/api/tasks/{tid}/comments", {"author": "bot", "content": "Lihat /nope/missing.md"}, key)
        s, d = api("GET", f"{base}/api/tasks/{tid}/doc", query_params={"path": "/nope/missing.md"})
        assert s == 404
        s, d = api("POST", f"{base}/api/tasks/{tid}/media/reveal", {"path": abs_path})
        assert s == 401, "reveal must require auth"

    def test_hidden_project_doc_needs_auth(self, server, tmp_path):
        base, key, slug, tid, root, abs_path, body = self._setup(server, tmp_path)
        api("PATCH", f"{base}/api/projects/{slug}", {"visibility": "hidden"}, key)
        s, d = api("GET", f"{base}/api/tasks/{tid}/doc", query_params={"path": abs_path})
        assert s == 404
        s, d = api("GET", f"{base}/api/tasks/{tid}/doc", api_key=key, query_params={"path": abs_path})
        assert s == 200


class TestStageEntryTimeE2E:
    """status_changed_at records when a task entered its current stage (board sorts by it)."""

    def test_status_change_stamps_time_other_edits_do_not(self, server):
        base, key = server
        slug = create_project(base, key, "Stage Time")["slug"]
        s, d = api("POST", f"{base}/api/projects/{slug}/tasks", {"title": "Move me", "status": "todo"}, key)
        tid = d["task"]["id"]
        assert d["task"]["status_changed_at"] is None  # board falls back to created_at

        s, d = api("PATCH", f"{base}/api/tasks/{tid}", {"status": "review"}, key)
        assert s == 200 and d["task"]["status_changed_at"]
        stamped = d["task"]["status_changed_at"]

        s, d = api("PATCH", f"{base}/api/tasks/{tid}", {"title": "Renamed"}, key)
        assert d["task"]["status_changed_at"] == stamped

        s, d = api("GET", f"{base}/api/projects/{slug}/tasks")
        assert d["tasks"][0]["status_changed_at"] == stamped


class TestCommentImagesE2E:
    """Images attached to comments are stored, listed with the comment, and readable by agents."""

    PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
           b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7V\xbd\xfa"
           b"\x00\x00\x00\x00IEND\xaeB`\x82")

    def _task(self, base, key):
        slug = create_project(base, key, "Images")["slug"]
        s, d = api("POST", f"{base}/api/projects/{slug}/tasks", {"title": "Needs a screenshot"}, key)
        return slug, d["task"]["id"]

    def _raw_upload(self, base, key, tid, data, ctype="image/png", name="shot.png"):
        req = urllib.request.Request(f"{base}/api/tasks/{tid}/attachments?filename={name}",
                                     data=data, method="POST")
        req.add_header("Content-Type", ctype)
        if key:
            req.add_header("Authorization", f"Bearer {key}")
        try:
            r = urllib.request.urlopen(req, timeout=10)
            return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_upload_then_comment_and_read_back(self, server):
        import base64
        base, key = server
        slug, tid = self._task(base, key)
        s, d = self._raw_upload(base, key, tid, self.PNG)
        assert s == 201, d
        att = d["attachment"]
        assert att["mime"] == "image/png" and att["size"] == len(self.PNG) and att["comment_id"] is None
        assert Path(att["path"]).read_bytes() == self.PNG

        s, d = api("POST", f"{base}/api/tasks/{tid}/comments", {"content": "", "attachment_ids": [att["id"]]}, key)
        assert s == 201, d
        assert [a["id"] for a in d["comment"]["attachments"]] == [att["id"]]

        # Listed with the comment (public read hides the disk path)
        s, d = api("GET", f"{base}/api/tasks/{tid}/comments")
        c = d["comments"][0]
        assert c["attachments"][0]["url"] == f"/api/attachments/{att['id']}"
        assert "path" not in c["attachments"][0]
        s, d = api("GET", f"{base}/api/tasks/{tid}", api_key=key)
        assert d["task"]["comments"][0]["attachments"][0]["path"] == att["path"]

        # Raw bytes and base64 JSON for vision models
        r = urllib.request.urlopen(f"{base}/api/attachments/{att['id']}", timeout=10)
        assert r.headers["Content-Type"] == "image/png" and r.read() == self.PNG
        s, d = api("GET", f"{base}/api/attachments/{att['id']}", query_params={"format": "base64"})
        assert s == 200 and base64.b64decode(d["data_base64"]) == self.PNG and d["mime"] == "image/png"

        # An attachment can only be used once
        s, d = api("POST", f"{base}/api/tasks/{tid}/comments", {"content": "again", "attachment_ids": [att["id"]]}, key)
        assert s == 400

    def test_inline_base64_images_in_comment(self, server):
        import base64
        base, key = server
        slug, tid = self._task(base, key)
        b64 = base64.b64encode(self.PNG).decode()
        s, d = api("POST", f"{base}/api/tasks/{tid}/comments", {
            "content": "two frames",
            "images": [{"filename": "a.png", "data_base64": b64},
                       {"filename": "b.png", "data_base64": "data:image/png;base64," + b64}],
        }, key)
        assert s == 201, d
        assert [a["filename"] for a in d["comment"]["attachments"]] == ["a.png", "b.png"]
        s, d = api("GET", f"{base}/api/tasks/{tid}/attachments")
        assert len(d["attachments"]) == 2

    def test_rejects_non_images_and_requires_auth(self, server):
        import base64
        base, key = server
        slug, tid = self._task(base, key)
        s, d = self._raw_upload(base, key, tid, b"<svg onload=alert(1)></svg>", "image/svg+xml", "x.svg")
        assert s == 400
        s, d = self._raw_upload(base, key, tid, b"GIF89a" + b"\x00" * 8 * 1024 * 1024, "image/gif")
        assert s in (413, 400)
        s, d = self._raw_upload(base, None, tid, self.PNG)
        assert s == 401
        s, d = api("POST", f"{base}/api/tasks/{tid}/comments",
                   {"content": "x", "images": [{"filename": "t.txt", "data_base64": base64.b64encode(b"hello").decode()}]}, key)
        assert s == 400
        s, d = api("GET", f"{base}/api/tasks/{tid}/comments")
        assert d["comments"] == [], "failed image must not leave a half-created comment"
        s, d = api("POST", f"{base}/api/tasks/{tid}/comments", {"content": ""}, key)
        assert s == 400

    def test_deleting_task_removes_files(self, server):
        base, key = server
        slug, tid = self._task(base, key)
        s, d = self._raw_upload(base, key, tid, self.PNG)
        path = Path(d["attachment"]["path"])
        assert path.exists()
        s, _ = api("DELETE", f"{base}/api/tasks/{tid}", api_key=key)
        assert s == 200
        assert not path.exists()
        s, _ = api("GET", f"{base}/api/attachments/{d['attachment']['id']}")
        assert s == 404


# ===========================================================================
# Tests — Stats, Activity, Search
# ===========================================================================

class TestStatsE2E:
    def test_stats(self, server):
        base, _ = server
        s, d = api("GET", f"{base}/api/stats")
        assert s == 200
        assert "total_tasks" in d

    def test_public_stats(self, server):
        base, _ = server
        s, d = api("GET", f"{base}/api/stats/public")
        assert s == 200

    def test_activity(self, server):
        base, key = server
        s, d = api("GET", f"{base}/api/activity", api_key=key)
        assert s == 200

    def test_agents(self, server):
        base, key = server
        s, d = api("GET", f"{base}/api/agents", api_key=key)
        assert s == 200


class TestSearchE2E:
    def test_search_finds_created_task(self, server):
        base, key = server
        p = create_project(base, key, "Search")
        unique_term = f"ZyxSearchTerm{_uid()}"
        api("POST", f"{base}/api/projects/{p['slug']}/tasks",
            {"title": unique_term, "status": "todo"}, key)
        # Retry search with backoff — FTS5 trigger propagation may be async
        for attempt in range(5):
            time.sleep(0.2 * (attempt + 1))
            s, d = api("GET", f"{base}/api/search", api_key=key, query_params={"q": unique_term})
            if s == 200:
                break
        assert s == 200, f"search failed after retries: {s} {d}"
        results = d.get("results", d.get("tasks", []))
        assert len(results) >= 1


# ===========================================================================
# Tests — Export / Import
# ===========================================================================

class TestExportImportE2E:
    def test_export_roundtrip(self, server):
        base, key = server
        p = create_project(base, key, "Export")
        api("POST", f"{base}/api/projects/{p['slug']}/tasks",
            {"title": "Export Me", "status": "todo"}, key)

        s, export_data = api("GET", f"{base}/api/export", api_key=key)
        assert s == 200, f"export failed: {s} {export_data}"
        assert len(export_data["projects"]) >= 1

        s, d = api("POST", f"{base}/api/import", {"data": export_data}, key)
        assert s == 200
        assert "imported" in d


# ===========================================================================
# Tests — Edge Cases
# ===========================================================================

class TestEdgeCasesE2E:
    def test_404_missing_task(self, server):
        base, _ = server
        s, _ = api("GET", f"{base}/api/tasks/nonexistent-xyz-123")
        assert s == 404

    def test_404_missing_page(self, server):
        base, _ = server
        s, _ = api("GET", f"{base}/api/pages/nonexistent-xyz-123")
        assert s == 404

    def test_400_empty_title(self, server):
        base, key = server
        p = create_project(base, key, "Validation")
        s, _ = api("POST", f"{base}/api/projects/{p['slug']}/tasks",
                   {"title": ""}, key)
        assert s == 400

    def test_duplicate_slug_auto_suffix(self, server):
        """Server appends numeric suffix for duplicate slugs instead of rejecting."""
        base, key = server
        p1 = create_project(base, key, "Dup Slug", slug=f"dup-slug-test-{_uid()}")
        # Create another project with the same explicit slug
        p2_name = f"Dup Slug {p1['slug']}"  # slugify will produce same base
        s, d = api("POST", f"{base}/api/projects",
                   {"name": p2_name, "slug": p1["slug"]}, key)
        # Should succeed with auto-suffixed slug (e.g. dup-slug-test-xxx-2)
        assert s == 201, f"duplicate slug handling: {s} {d}"
        assert d["project"]["slug"] != p1["slug"]

    def test_cross_project_task_query(self, server):
        base, key = server
        p1 = create_project(base, key, "Cross P1")
        p2 = create_project(base, key, "Cross P2")
        api("POST", f"{base}/api/projects/{p1['slug']}/tasks",
            {"title": "Cross 1", "assignee": "e2e-bot"}, key)
        api("POST", f"{base}/api/projects/{p2['slug']}/tasks",
            {"title": "Cross 2", "assignee": "e2e-bot"}, key)

        s, d = api("GET", f"{base}/api/tasks", query_params={"project": "all", "assignee": "e2e-bot"})
        assert s == 200
        assert len(d.get("tasks", [])) >= 2
