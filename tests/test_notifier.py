"""Tests for notifier.py — owner notifications via Telegram.

No network: `_send` / `urlopen` are replaced, settings are injected.
"""

import io
import json
import urllib.error
import urllib.parse

import pytest

import notifier

STAGES = {
    "proposed": {"key": "proposed", "label": "List Kerjaan", "approval": False},
    "todo": {"key": "todo", "label": "Sedang Dikerjakan", "approval": False},
    "review": {"key": "review", "label": "Sedang Review", "approval": True},
    "done": {"key": "done", "label": "Selesai", "approval": False},
}


def _make_settings(**over):
    s = {
        "enabled": True,
        "token": "123:TEST",
        "chat_id": "42",
        "events": set(notifier.DEFAULT_EVENTS),
        "task_statuses": set(),
        "ignore_actors": {"owner"},
        "timeout": 5,
    }
    s.update(over)
    return s


class _Outbox(list):
    """Captured messages; `.configure(**settings)` swaps the active settings."""


@pytest.fixture
def sent(monkeypatch):
    """Enable the notifier with fake settings and capture outgoing messages."""
    messages = _Outbox()
    state = {"settings": _make_settings()}
    monkeypatch.setattr(notifier, "_settings", lambda: state["settings"])
    monkeypatch.setattr(notifier, "_send", lambda text, settings=None: messages.append(text) or (True, "ok"))
    monkeypatch.setattr(notifier, "_project_info", lambda slug: {"name": "TikTok Shorts", "stages": STAGES})
    monkeypatch.setattr(notifier, "_public_url", lambda: "https://board.example.com")
    monkeypatch.setattr(notifier, "_target_project", lambda item: "TikTok Shorts" if item.get("target_id") else "")
    messages.configure = lambda **over: state.update(settings=_make_settings(**over))
    return messages


TASK = {"id": "t1", "title": "Render <episode 3> & upload", "status": "review",
        "assignee": "zcode", "priority": "high", "created_by": "agent:antigravity"}


# ── Which events notify ────────────────────────────────────────────────

def test_status_into_approval_stage_notifies(sent):
    notifier.task_status_changed(TASK, "todo", "review", "antigravity", "tiktok")
    assert notifier.flush()
    assert len(sent) == 1
    msg = sent[0]
    assert "Sedang Dikerjakan → Sedang Review" in msg
    assert "Menunggu approval kamu" in msg
    assert "antigravity" in msg
    assert "📁 Project: TikTok Shorts" in msg.splitlines()
    assert 'href="https://board.example.com/#project/tiktok/board"' in msg


def test_title_is_html_escaped(sent):
    notifier.task_status_changed(TASK, "todo", "review", "antigravity", "tiktok")
    notifier.flush()
    assert "Render &lt;episode 3&gt; &amp; upload" in sent[0]
    assert "<episode" not in sent[0]


def test_status_into_plain_stage_is_silent(sent):
    notifier.task_status_changed(TASK, "review", "done", "antigravity", "tiktok")
    notifier.task_status_changed(TASK, "todo", "proposed", "antigravity", "tiktok")  # approval: False here
    assert notifier.flush()
    assert sent == []


def test_explicit_task_statuses_override_approval_flag(sent):
    sent.configure(task_statuses={"done"})
    notifier.task_status_changed(TASK, "review", "done", "antigravity", "tiktok")
    notifier.task_status_changed(TASK, "todo", "review", "antigravity", "tiktok")
    notifier.flush()
    assert len(sent) == 1 and "Selesai" in sent[0]


def test_wildcard_task_statuses(sent):
    sent.configure(task_statuses={"*"})
    notifier.task_status_changed(TASK, "proposed", "todo", "antigravity", "tiktok")
    notifier.flush()
    assert len(sent) == 1


def test_owner_actions_are_ignored(sent):
    notifier.task_status_changed(TASK, "todo", "review", "owner", "tiktok")
    notifier.task_comment(TASK, "owner", "looks good", "tiktok")
    notifier.flush()
    assert sent == []


def test_new_task_in_approval_stage_notifies_using_created_by(sent):
    # x-actor defaults to "owner" for unbound keys; created_by names the real author
    notifier.task_created(TASK, "owner", "tiktok")
    notifier.flush()
    assert len(sent) == 1
    assert "Task baru" in sent[0] and "oleh antigravity" in sent[0]


def test_new_task_in_plain_stage_is_silent_by_default(sent):
    notifier.task_created({**TASK, "status": "todo"}, "antigravity", "tiktok")
    notifier.flush()
    assert sent == []


def test_task_created_event_notifies_every_new_task(sent):
    sent.configure(events={"task.created"})
    notifier.task_created({**TASK, "status": "todo"}, "antigravity", "tiktok")
    notifier.flush()
    assert len(sent) == 1 and "Menunggu approval" not in sent[0]


def test_comment_notifies_with_clipped_preview_and_image_count(sent):
    notifier.task_comment(TASK, "zcode", "x" * 1000, "tiktok", images=2)
    notifier.flush()
    assert len(sent) == 1
    assert "<b>zcode</b> berkomentar" in sent[0]
    assert "📁 Project: TikTok Shorts" in sent[0]
    assert "📎 2 gambar" in sent[0]
    assert "x" * 401 not in sent[0] and "…" in sent[0]


def test_event_filter(sent):
    sent.configure(events={"plan.created"})
    notifier.task_comment(TASK, "zcode", "hi", "tiktok")
    notifier.plan_created({"id": "p1", "description": "Migrate auth", "steps": [1, 2, 3],
                           "created_by": "cto"}, "cto", "tiktok")
    notifier.flush()
    assert len(sent) == 1
    assert "Plan baru" in sent[0] and "3 langkah" in sent[0]
    assert "📁 Project: TikTok Shorts" in sent[0]


def test_discussion_closed_and_plan_status(sent):
    sent.configure(events={"discussion.closed", "plan.status"})
    notifier.discussion_closed({"id": "d1", "title": "Auth strategy", "status": "consensus",
                                "current_round": 2, "target_type": "task", "target_id": "t1"}, "cto")
    notifier.plan_status_changed({"id": "p1", "description": "Migrate auth"},
                                 "executing", "done", "tiktok", "cto")
    notifier.flush()
    assert len(sent) == 2
    assert "Diskusi consensus" in sent[0] and "Plan done" in sent[1]
    assert "📁 Project: TikTok Shorts" in sent[0] and "📁 Project: TikTok Shorts" in sent[1]


def test_disabled_sends_nothing(sent):
    sent.configure(enabled=False)
    notifier.task_status_changed(TASK, "todo", "review", "antigravity", "tiktok")
    notifier.task_comment(TASK, "zcode", "hi", "tiktok")
    notifier.flush()
    assert sent == []


def test_hooks_never_raise(sent, monkeypatch):
    monkeypatch.setattr(notifier, "_settings", lambda: 1 / 0)
    notifier.task_comment(TASK, "zcode", "hi", "tiktok")  # must not propagate


def test_webhook_hooks_reach_notifier(sent):
    import webhook
    webhook.on_task_status_changed(TASK, "todo", "review", "antigravity", "tiktok")
    webhook.on_task_comment(TASK, "zcode", "done, please check", "tiktok")
    notifier.flush()
    assert len(sent) == 2


# ── Settings ───────────────────────────────────────────────────────────

def test_settings_need_token_and_chat_id(monkeypatch, tmp_path):
    monkeypatch.setattr(notifier, "BASE_DIR", tmp_path)  # no .env here
    monkeypatch.delenv("AGENTBOARD_TELEGRAM_ENABLED", raising=False)
    monkeypatch.delenv("AGENTBOARD_TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setenv("AGENTBOARD_TELEGRAM_TOKEN", "123:ABC")
    assert notifier._settings()["enabled"] is False
    monkeypatch.setenv("AGENTBOARD_TELEGRAM_CHAT_ID", "42")
    s = notifier._settings()
    assert s["enabled"] is True and s["chat_id"] == "42"
    assert s["ignore_actors"] == {"owner"}
    assert s["events"] == set(notifier.DEFAULT_EVENTS)


def test_env_kill_switch_beats_env_file(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text(
        "# comment\n"
        "AGENTBOARD_TELEGRAM_TOKEN='123:ABC'\n"
        "export AGENTBOARD_TELEGRAM_CHAT_ID=42\n"
    )
    monkeypatch.setattr(notifier, "BASE_DIR", tmp_path)
    monkeypatch.setattr(notifier, "_env_file_cache", (0.0, {}))
    monkeypatch.delenv("AGENTBOARD_TELEGRAM_TOKEN", raising=False)
    monkeypatch.delenv("AGENTBOARD_TELEGRAM_CHAT_ID", raising=False)

    monkeypatch.delenv("AGENTBOARD_TELEGRAM_ENABLED", raising=False)
    s = notifier._settings()
    assert (s["token"], s["chat_id"], s["enabled"]) == ("123:ABC", "42", True)

    monkeypatch.setenv("AGENTBOARD_TELEGRAM_ENABLED", "false")
    assert notifier._settings()["enabled"] is False


def test_tests_run_with_telegram_disabled():
    """conftest.py must keep a developer's real .env from reaching Telegram."""
    assert notifier.is_enabled() is False


# ── Wire format ────────────────────────────────────────────────────────

class _Resp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_error(code, description, retry_after=None):
    body = {"ok": False, "description": description}
    if retry_after:
        body["parameters"] = {"retry_after": retry_after}
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(json.dumps(body).encode()))


def test_send_posts_to_bot_api(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append((req.full_url, req.get_method(), urllib.parse.parse_qs(req.data.decode())))
        return _Resp()

    monkeypatch.setattr(notifier.urllib.request, "urlopen", fake_urlopen)
    ok, _ = notifier._send("<b>hi</b> & bye", _make_settings())
    assert ok
    url, method, fields = calls[0]
    assert url == "https://api.telegram.org/bot123:TEST/sendMessage"
    assert method == "POST"
    assert fields["chat_id"] == ["42"]
    assert fields["text"] == ["<b>hi</b> & bye"]
    assert fields["parse_mode"] == ["HTML"]


def test_send_falls_back_to_plain_text_on_parse_error(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=None):
        fields = urllib.parse.parse_qs(req.data.decode())
        calls.append(fields)
        if "parse_mode" in fields:
            raise _http_error(400, "Bad Request: can't parse entities")
        return _Resp()

    monkeypatch.setattr(notifier.urllib.request, "urlopen", fake_urlopen)
    ok, _ = notifier._send("<b>a &lt; b</b>", _make_settings())
    assert ok and len(calls) == 2
    assert calls[1]["text"] == ["a < b"]


def test_send_retries_once_after_rate_limit(monkeypatch):
    attempts = []

    def fake_urlopen(req, timeout=None):
        attempts.append(1)
        if len(attempts) == 1:
            raise _http_error(429, "Too Many Requests", retry_after=1)
        return _Resp()

    slept = []
    monkeypatch.setattr(notifier.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(notifier.time, "sleep", slept.append)
    ok, _ = notifier._send("hi", _make_settings())
    assert ok and len(attempts) == 2 and slept == [1]


def test_send_retries_once_after_network_error(monkeypatch):
    attempts = []

    def fake_urlopen(req, timeout=None):
        attempts.append(timeout)
        if len(attempts) == 1:
            raise TimeoutError("The read operation timed out")
        return _Resp()

    monkeypatch.setattr(notifier.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(notifier.time, "sleep", lambda s: None)
    ok, _ = notifier._send("hi", _make_settings(timeout=30))
    assert ok and attempts == [30, 30]


def test_send_gives_up_after_second_network_error(monkeypatch):
    attempts = []

    def fake_urlopen(req, timeout=None):
        attempts.append(1)
        raise urllib.error.URLError("no route to host")

    monkeypatch.setattr(notifier.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(notifier.time, "sleep", lambda s: None)
    ok, detail = notifier._send("hi", _make_settings())
    assert not ok and len(attempts) == 2 and "no route" in detail


def test_send_failure_does_not_leak_token(monkeypatch, caplog):
    def fake_urlopen(req, timeout=None):
        raise _http_error(401, "Unauthorized")

    monkeypatch.setattr(notifier.urllib.request, "urlopen", fake_urlopen)
    with caplog.at_level("WARNING"):
        ok, detail = notifier._send("hi", _make_settings(token="123:SECRET"))
    assert not ok and detail == "Unauthorized"
    assert "SECRET" not in caplog.text
