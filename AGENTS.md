# AGENTS.md — AgentBoard

> **This file is the single source of truth for any AI agent working with AgentBoard.**
> Read this file → you know everything needed to use, develop, and contribute.

## What is AgentBoard?

AgentBoard is a **standalone, multi-project task board** designed for human+AI collaboration.

- **Zero dependencies** — `git clone && python server.py` → works
- **Zero pip install** — Python 3.11+ stdlib only (`tomllib`, `http.server`)
- **Single SQLite file** — all data in `agentboard.db`
- **Vanilla HTML/CSS/JS frontend** — no build step, no npm, no framework
- **Python stdlib backend** — `http.server` only, no Flask/FastAPI
- **Agent-native** — agents read AGENTS.md and immediately know how to interact via API
- **HITL (Human-In-The-Loop)** — owner approves agent proposals via dashboard

## Quick Start

```bash
git clone https://github.com/ajianaz/agentboard.git
cd agentboard
python server.py
# Open http://localhost:8765
```

First run creates `agentboard.db` with current schema (v16), imports legacy API key, starts KPI engine, and runs auto-cleanup.

**CLI flags** (optional, override everything):
```bash
python server.py --port 9000 --host 127.0.0.1 --log
python server.py --config /path/to/custom.toml
```

## Agent Skill

This repository includes a **ready-to-use agent skill** in `skills/agentboard/`. Any AI agent that clones this repo can immediately interact with the board via API.

**Quick setup for agents:**
```bash
# 1. Read the skill
cat skills/agentboard/SKILL.md

# 2. Get API key
KEY=$(cat .api_key)

# 3. Start interacting
curl -H "Authorization: Bearer $KEY" http://localhost:8765/api/stats
```

**Skill contents:**
| File | Purpose |
|------|---------|
| [`skills/agentboard/SKILL.md`](skills/agentboard/SKILL.md) | Hub — triggers, quick reference, rules |
| [`skills/agentboard/references/api_reference.md`](skills/agentboard/references/api_reference.md) | All 72 endpoints documented |
| [`skills/agentboard/references/code_examples.md`](skills/agentboard/references/code_examples.md) | Python & curl snippets |
| [`skills/agentboard/references/workflows.md`](skills/agentboard/references/workflows.md) | HITL, reporting, backup workflows |
| [`skills/agentboard/references/pitfalls.md`](skills/agentboard/references/pitfalls.md) | Gotchas and troubleshooting |

The skill is self-contained — no installation, no dependencies. Just read `SKILL.md` and start using the API.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   index.html (SPA)                           │
│         Vanilla JS (12 modules), dark theme, responsive      │
│  ┌─────────┬──────────────────────────────────────────┐  │
│  │ Sidebar │  Main Content Area                        │  │
│  │         │  ┌──────────┬──────────┬──────────┐    │  │
│  │ Overview│  │  Board   │  Docs    │  Plans   │    │  │
│  │ Project │  │  (kanban)│  (tree)  │ (steps)  │    │  │
│  │ List    │  └──────────┴──────────┴──────────┘    │  │
│  │ Agents  │  ┌──────────┬──────────┬──────────┐    │  │
│  │ Settings│  │Analytics │Messages  │Activity  │    │  │
│  │         │  │(KPI)     │(inbox)   │(feed)    │    │  │
│  │         │  └──────────┴──────────┴──────────┘    │  │
│  └─────────┴──────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
         │ fetch() API calls (JSON) + SSE real-time
         ▼
┌──────────────────────────────────────────────────────────────┐
│         server.py (ThreadingHTTPServer, Python stdlib)        │
│  ┌────────┐ ┌────────┐ ┌──────────────┐ ┌─────────────┐  │
│  │ Router │ │  Auth  │ │ 16 API       │ │  Static     │  │
│  │(lazy)  │ │ Module │ │ modules      │ │  Server     │  │
│  └────────┘ └────────┘ └──────────────┘ └─────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  config.py — agentboard.toml loader (tomllib)        │  │
│  │  CLI args > env vars > TOML > defaults               │  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  kpi_engine.py — Background KPI computation           │  │
│  │  activity_logger.py — Auto-logging middleware          │  │
│  └──────────────────────────────────────────────────────┘  │
│         │                                                   │
│         ▼                                                   │
│  ┌──────────────────────────────────────────────────────┐  │
│  │            agentboard.db (SQLite WAL)                  │  │
│  │  projects │ tasks │ pages │ plans │ agents │ messages  │  │
│  │  activity │ kpi_daily │ kpi_weekly │ api_keys          │  │
│  │  discussions │ discussion_feedback │ webhook_events    │  │
│  └──────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

## File Structure

```
agentboard/
├── server.py              # Entry point, HTTP server, routing
├── config.py              # Configuration loader (agentboard.toml, tomllib)
├── db.py                  # SQLite schema v16, migrations, WAL mode, retention
├── auth.py                # API key auth, multi-key management, session handling
├── kpi_engine.py          # Background KPI computation engine
├── activity_logger.py     # Auto-logging middleware for write operations
├── notifier.py            # Owner notifications to Telegram (stdlib, background worker)
├── onboard.py             # First-run setup + sample data generation
├── api/
│   ├── __init__.py        # Router class, lazy module loading
│   ├── projects.py        # Project CRUD
│   ├── tasks.py           # Task CRUD + cross-project queries
│   ├── pages.py           # Document tree CRUD
│   ├── plans.py           # AI-assisted plans (12 endpoints)
│   ├── agents.py          # Agent management + workload
│   ├── messages.py        # Inter-agent messaging inbox (5 endpoints)
│   ├── comments.py        # Task/page comments
│   ├── activity.py        # Activity log (enhanced with filters)
│   ├── analytics.py       # KPI metrics, trends, export, recompute
│   ├── discussions.py     # Multi-round discussion/review system
│   ├── search.py          # FTS5 search (with query sanitization)
│   ├── export.py          # Export/import endpoints
│   ├── auth_keys.py       # API key CRUD & rotation
│   ├── webhooks.py        # HMAC-signed webhook endpoints
│   ├── feedback.py        # Agent file watcher + auto-tracking
│   └── validation.py      # Shared input validation utilities
├── static/
│   ├── index.html         # Single-page application (all UI)
│   ├── style.css          # Global styles (dark theme)
│   └── js/                # Modular frontend (12 files)
│       ├── base.js        # Core utilities, API client, SSE bus
│       ├── router.js      # SPA client-side router
│       ├── init.js        # App bootstrap
│       ├── sidebar.js     # Sidebar navigation
│       ├── views-board.js # Kanban board view
│       ├── views-docs.js  # Document tree view
│       ├── views-overview.js # Dashboard/overview
│       ├── views-settings.js # Agent profiles, project settings
│       ├── task-panel.js  # Task detail/edit panel
│       ├── md-viewer.js   # Markdown reader for local .md files linked from a task
│       ├── plans.js       # Plans view (step-by-step)
│       ├── discussions.js # Discussion threads
│       ├── activity.js    # Activity feed
│       └── sse.js         # Server-Sent Events client
├── tests/
│   ├── conftest.py        # Shared pytest fixtures (db_conn, api_key)
│   ├── test_db.py         # Schema, tables, FTS5, gen_id, slugify (7 tests)
│   ├── test_auth.py       # Key gen, hashing, validation, header parsing (10 tests)
│   ├── test_notifier.py   # Telegram notifications: filters, formatting, wire format (22 tests)
│   └── test_e2e.py        # Full integration tests (33 tests, subprocess server)
├── skills/
│   └── agentboard/       # Agent integration skill
│       ├── SKILL.md      # Skill hub — read this first
│       └── references/
│           ├── api_reference.md    # All 72 API endpoints
│           ├── code_examples.md    # Python & curl snippets
│           ├── workflows.md        # Common agent workflows (incl. discussion)
│           └── pitfalls.md         # Gotchas & troubleshooting
├── tools/
│   ├── __init__.py
│   ├── client.py            # Python client wrapper (Board class)
│   ├── discussion.py        # Discussion coordinator (DiscussionSession)
│   └── README.md            # Tools documentation
├── agentboard.db          # SQLite database (auto-created, gitignored)
├── agentboard.toml        # Optional config (all defaults work)
├── .api_key               # Auto-generated API key (first run, gitignored)
├── .env                   # Production env vars (NOT committed, gitignored)
├── .env.example           # Template for .env
├── Dockerfile             # Docker image definition
├── docker-compose.yml     # Docker deployment (bind mount, env_file)
├── .dockerignore          # Docker build exclusions
├── AGENTS.md              # THIS FILE
├── README.md
├── LICENSE                # Apache 2.0
├── NOTICE
├── CONTRIBUTING.md
├── docs/
│   └── plans/             # Implementation plans
└── .github/
    ├── ISSUE_TEMPLATE/
    │   ├── bug_report.md
    │   └── feature_request.md
    ├── PULL_REQUEST_TEMPLATE.md
    └── workflows/
        ├── ci.yml                # pytest matrix (3.11, 3.12, 3.13)
        └── docker-publish.yml    # Multi-arch build → ghcr.io
```

## Docker Deployment

AgentBoard supports Docker as an **optional** deployment method. Standalone (`python server.py`) is always the primary approach.

### Production Setup

```bash
# 1. Clone to deployment directory
git clone https://github.com/ajianaz/agentboard.git ~/agentboard
cd ~/agentboard

# 2. Create env file
cp .env.example .env
# Edit .env — set AGENTBOARD_API_KEY (or leave empty for auto-gen)

# 3. Start
docker compose up -d
```

### Key Docker Details

| Aspect | Detail |
|--------|--------|
| **Image** | `ghcr.io/ajianaz/agentboard:latest` (main) or `:develop` (dev) |
| **Platforms** | `linux/amd64` + `linux/arm64` (multi-arch, single manifest) |
| **WORKDIR** | `/app` |
| **Data persistence** | Bind mount `.:/app` — DB, API key, config survive restarts |
| **Healthcheck** | `python3 -c "import urllib.request; ..."` (zero-dep, no curl needed) |
| **Env config** | `env_file: ./.env` — all vars optional, see `.env.example` |
| **Reverse proxy** | Traefik labels commented in docker-compose.yml — uncomment for public deployment |
| **Multi-arch** | amd64 + arm64 via QEMU emulation in single buildx job |

### Bind Mount Pattern

The bind mount `.:/app` maps the host directory 1:1 to the container WORKDIR:

```
Host (~/agentboard/)           Container (/app/)
├── .env                         ├── .env          ← env vars
├── agentboard.db                ├── agentboard.db ← SQLite data
├── .api_key                     ├── .api_key      ← auth key
└── agentboard.toml              └── agentboard.toml ← optional config
```

This means all runtime data is on the host filesystem — no Docker volumes needed.

### Docker Compose (excerpt)

```yaml
services:
  agentboard:
    image: ghcr.io/ajianaz/agentboard:latest
    env_file: ./.env
    volumes:
      - .:/app
    ports:
      - "8765:8765"
    healthcheck:
      test: ["CMD", "python3", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8765/')"]
      interval: 30s
      timeout: 5s
      retries: 3
    # Uncomment for Traefik reverse proxy:
    # networks:
    #   - public-net
    # labels:
    #   - "traefik.enable=true"
    #   - "traefik.http.routers.agentboard.rule=Host(`board.example.com`)"
    #   - "traefik.http.services.agentboard.loadbalancer.server.port=8765"
```

## Development Environment (Side-by-Side with Production)

For live production systems, always develop in a separate clone to avoid
affecting production data:

```bash
# Production (DO NOT modify directly for development)
~/agentboard/               ← running, has real data

# Development (separate clone)
git clone -b develop https://github.com/ajianaz/agentboard.git ~/agentboard-dev
cd ~/agentboard-dev

# Dev uses different port and DB automatically
AGENTBOARD_PORT=8766 AGENTBOARD_DB_PATH=agentboard-dev.db python3 server.py
# → http://127.0.0.1:8766
```

### Isolation Guarantees

| Resource | Production | Development |
|----------|-----------|-------------|
| Directory | `~/agentboard/` | `~/agentboard-dev/` |
| Port | 8765 (default) | 8766 (or any free port) |
| Database | `agentboard.db` | `agentboard-dev.db` |
| API Key | `.api_key` | `.api_key` (auto-generated) |

### Deploy Workflow

```bash
# 1. Develop and test in ~/agentboard-dev
# 2. Push to develop → CI passes → merge to main
# 3. In production:
cd ~/agentboard
git pull                          # Update code (DB untouched)
docker compose restart            # Or: python3 server.py
# 4. Verify: check health endpoint and dashboard
```

### Rollback

```bash
cd ~/agentboard
git checkout v1.0.0               # Pin to known-good version
docker compose restart
```

## Database Schema

### Projects (dynamic, owner-managed)

```sql
CREATE TABLE projects (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(8)))),
    name TEXT NOT NULL,
    slug TEXT UNIQUE NOT NULL,
    description TEXT DEFAULT '',
    icon TEXT DEFAULT '📋',
    color TEXT DEFAULT '#3b82f6',
    position INTEGER DEFAULT 0,
    statuses TEXT DEFAULT '[{"key":"proposed","label":"Proposed","color":"#f59e0b"},{"key":"todo","label":"To Do","color":"#6b7280"},{"key":"in_progress","label":"In Progress","color":"#3b82f6"},{"key":"review","label":"Review","color":"#8b5cf6"},{"key":"done","label":"Done","color":"#22c55e"}]',
    priorities TEXT DEFAULT '[{"key":"critical","label":"Critical","color":"#ef4444"},{"key":"high","label":"High","color":"#f97316"},{"key":"medium","label":"Medium","color":"#eab308"},{"key":"low","label":"Low","color":"#22c55e"},{"key":"none","label":"None","color":"#6b7280"}]',
    tags TEXT DEFAULT '[]',
    is_archived INTEGER DEFAULT 0,
    metadata TEXT DEFAULT '{}',
    created_by TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
```

**Key:** `statuses`, `priorities`, `tags` are JSON arrays — each project can customize its workflow.

### Tasks

```sql
CREATE TABLE tasks (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(8)))),
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'todo',
    priority TEXT DEFAULT 'none',
    assignee TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',
    position REAL DEFAULT 0,
    due_date TEXT,
    started_at TEXT,
    completed_at TEXT,
    metadata TEXT DEFAULT '{}',
    created_by TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX idx_tasks_project ON tasks(project_id);
CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_tasks_assignee ON tasks(assignee);
```

### Pages (Outline-style documents)

```sql
CREATE TABLE pages (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(8)))),
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    parent_id TEXT REFERENCES pages(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'Untitled',
    content TEXT DEFAULT '',
    icon TEXT DEFAULT '📄',
    position REAL DEFAULT 0,
    depth INTEGER DEFAULT 0,
    is_expanded INTEGER DEFAULT 1,
    metadata TEXT DEFAULT '{}',
    created_by TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX idx_pages_project ON pages(project_id);
CREATE INDEX idx_pages_parent ON pages(parent_id);
```

### Agents

```sql
CREATE TABLE agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT DEFAULT '',
    avatar TEXT DEFAULT '🤖',
    color TEXT DEFAULT '#3b82f6',
    is_active INTEGER DEFAULT 1,
    metadata TEXT DEFAULT '{}',
    created_at TEXT DEFAULT (datetime('now'))
);
```

### Comments

```sql
CREATE TABLE comments (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(8)))),
    target_type TEXT NOT NULL CHECK(target_type IN ('task', 'page')),
    target_id TEXT NOT NULL,
    author TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX idx_comments_target ON comments(target_type, target_id);
```

### Activity Log

```sql
CREATE TABLE activity (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(8)))),
    project_id TEXT REFERENCES projects(id),
    target_type TEXT NOT NULL,
    target_id TEXT,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    detail TEXT DEFAULT '{}',
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX idx_activity_project ON activity(project_id);
CREATE INDEX idx_activity_created ON activity(created_at DESC);
```

### Discussions (multi-round review)

```sql
CREATE TABLE discussions (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(8)))),
    title TEXT NOT NULL,
    target_type TEXT DEFAULT '',
    target_id TEXT DEFAULT '',
    status TEXT DEFAULT 'open',          -- open, closed, consensus
    current_round INTEGER DEFAULT 1,
    max_rounds INTEGER DEFAULT 5,
    created_by TEXT DEFAULT '',
    context TEXT DEFAULT '',              -- background/context for the discussion
    participants TEXT DEFAULT '[]',       -- JSON array of participant IDs
    leader TEXT DEFAULT '',               -- discussion leader/organizer
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX idx_discussions_target ON discussions(target_type, target_id);
CREATE INDEX idx_discussions_status ON discussions(status);
CREATE INDEX idx_discussions_created ON discussions(created_at DESC);
```

```sql
CREATE TABLE discussion_feedback (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(8)))),
    discussion_id TEXT NOT NULL REFERENCES discussions(id) ON DELETE CASCADE,
    round INTEGER NOT NULL,
    participant TEXT NOT NULL,
    role TEXT DEFAULT '',
    verdict TEXT DEFAULT '',              -- approve, conditional, reject, or empty
    content TEXT NOT NULL DEFAULT '',
    word_count INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX idx_feedback_discussion ON discussion_feedback(discussion_id);
CREATE INDEX idx_feedback_round ON discussion_feedback(discussion_id, round);
CREATE INDEX idx_feedback_participant ON discussion_feedback(discussion_id, participant);
```


### API Keys (multi-key auth, introduced schema v3)

```sql
CREATE TABLE api_keys (
    id TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(8)))),
    key_hash TEXT NOT NULL UNIQUE,
    label TEXT DEFAULT 'default',
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now')),
    last_used_at TEXT,
    grace_until TEXT
);
CREATE INDEX idx_api_keys_active ON api_keys(is_active);
```

**Key rotation:** Keys are stored hashed (SHA-256). Raw keys are shown only once on creation. Deactivated keys can have a grace period (configurable minutes) during which they still authenticate. The last active key cannot be deleted.

### FTS5 Search

```sql
CREATE VIRTUAL TABLE tasks_fts USING fts5(
    title, description,
    content=tasks,
    content_rowid=rowid,
    tokenize='porter unicode61'
);
-- Triggers auto-sync tasks → tasks_fts

CREATE VIRTUAL TABLE pages_fts USING fts5(
    title, content,
    content=pages,
    content_rowid=rowid,
    tokenize='porter unicode61'
);
```

## API Reference

All API endpoints return JSON.

### Authentication

| Request Type | Auth Required | Behavior |
|-------------|--------------|----------|
| `GET /api/*` | ❌ No (when `public_read=true`) | Browse freely |
| `POST /api/*` | ✅ Yes | Create resources |
| `PATCH /api/*` | ✅ Yes | Update resources |
| `DELETE /api/*` | ✅ Yes | Delete resources |
| `POST /api/setup` | ❌ No | First-run setup (always public) |
| `GET /api/auth/*` | ✅ Yes | Key management (always protected) |
| `GET /api/health` | ❌ No | Health check (always public) |

**Public read** is enabled by default. Write operations require: `Authorization: Bearer <api_key>`

To disable public read: `AGENTBOARD_PUBLIC_READ=false` or `[auth] public_read = false` in `agentboard.toml`.

### Base URL
`http://localhost:8765/api`

### Projects

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/projects` | List all active projects |
| GET | `/api/projects?include_archived=1` | List including archived |
| GET | `/api/projects/{slug}` | Get project detail + stats |
| POST | `/api/projects` | Create project |
| PATCH | `/api/projects/{slug}` | Update project |
| DELETE | `/api/projects/{slug}` | Archive project |
| POST | `/api/projects/{slug}/restore` | Unarchive |

**Create project body:**
```json
{
  "name": "Marketing",
  "icon": "📊",
  "color": "#3b82f6",
  "description": "Content & distribution",
  "statuses": [
    {"key": "backlog", "label": "Backlog", "color": "#6b7280"},
    {"key": "draft", "label": "Draft", "color": "#f59e0b"},
    {"key": "review", "label": "Review", "color": "#8b5cf6"},
    {"key": "published", "label": "Published", "color": "#22c55e"}
  ]
}
```

### Tasks

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/projects/{slug}/tasks` | Tasks in project |
| GET | `/api/projects/{slug}/tasks?status=review` | Filter by status |
| GET | `/api/projects/{slug}/tasks?assignee=cto` | Filter by agent |
| POST | `/api/projects/{slug}/tasks` | Create task |
| PATCH | `/api/tasks/{id}` | Update task |
| DELETE | `/api/tasks/{id}` | Delete task |
| GET | `/api/tasks?project=all` | Cross-project tasks |
| GET | `/api/tasks?project=all&status=review` | Cross-project filter |

**Create task body:**
```json
{
  "title": "Write launch email",
  "description": "Draft email for product launch",
  "status": "todo",
  "priority": "high",
  "assignee": "kai",
  "tags": ["email", "launch"],
  "due_date": "2026-05-01"
}
```

### HITL (Human-In-The-Loop)

**Agent creates task with `status: "proposed"`:**
```json
POST /api/projects/marketing/tasks
{
  "title": "Create social media calendar",
  "description": "Plan content for next 2 weeks",
  "status": "proposed",
  "priority": "high",
  "assignee": "kai",
  "created_by": "agent:kai"
}
```

**Owner approves (via dashboard or API):**
```json
PATCH /api/tasks/{id}
{
  "status": "todo",
  "comment": "Approved. Focus on Instagram first."
}
```

**Owner rejects:**
```json
PATCH /api/tasks/{id}
{
  "status": "rejected",
  "comment": "Not this week. We're focusing on launch."
}
```

In the dashboard the owner rejects a proposed idea with ✕ on its board card, in the task panel
or in *Needs Attention* — always available for `proposed`, even when that stage isn't flagged
`approval`. The optional reason becomes a comment starting with `✕ Rejected:`; **agents should
read it before proposing a similar idea.** Rejected tasks are hidden from the board until the
owner clicks *✕ Rejected (N)*; ↺ restores one (`PATCH {"status": "proposed"}`, logged as `restored`).

### Comments & Image Attachments

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/tasks/{id}/comments` | Comments, each with an `attachments` list |
| POST | `/api/tasks/{id}/comments` | Add comment: `content`, optional `attachment_ids` or inline `images` |
| POST | `/api/tasks/{id}/attachments` | Upload an image (raw bytes + `?filename=`, or JSON `data_base64`) |
| GET | `/api/tasks/{id}/attachments` | All images of a task |
| GET | `/api/attachments/{id}` | Image bytes; `?format=base64` → JSON `{mime, data_base64}` |
| DELETE | `/api/attachments/{id}` | Delete an image |

Humans attach screenshots in the dashboard (button, paste or drag-drop). **Agents must read
a comment's images, not just its text.** Each attachment has a `url` and — for authenticated
requests — the absolute `path` on disk, so a local agent can open the file directly.

```json
POST /api/tasks/{id}/comments
{
  "content": "Rendered frame 3 — logo now clears the CTA",
  "images": [{"filename": "frame3.png", "data_base64": "iVBORw0KGgo..."}]
}
```

Limits: PNG / JPEG / GIF / WebP (checked by file signature), 7 MB each, 10 per comment.
Files are stored in `uploads/` next to the database (gitignored; keep it in backups).

**Mentions.** Write `@agent-id` (for example `@zcode`) in a task description or comment to
address an agent. For signed-in users the dashboard colours mentions of registered agents and
suggests agents while typing `@`. A mention is plain text — it triggers nothing by itself, so
agents find theirs by reading the comments.

### Local Files Mentioned in a Task

Write the path of a file in a task description or comment and the dashboard makes it clickable:

| Path ends with | In the dashboard | Endpoint |
|----------------|------------------|----------|
| `.md` / `.markdown` / `.mdx` | Opens a full-screen reader with the rendered markdown | `GET /api/tasks/{id}/doc?path=…` → `{path, name, size, modified, content}` |
| `.mp4` `.mov` `.webm` `.mp3` `.wav` … | Plays inline | `GET /api/tasks/{id}/media?path=…` (Range supported) |
| `.png` `.jpg` `.jpeg` `.gif` `.webp` `.avif` `.svg` | Shows inline; click the picture for full size | `GET /api/tasks/{id}/media?path=…` |
| a folder (`/Users/me/project/episodes/ep-12/`) | Opens in Finder / Explorer (signed-in users only) | `POST /api/tasks/{id}/media/reveal` |

```
Detail Lengkap: /Users/me/project/bank-ide/batch-01-shorts.md
Storyboard: /Users/me/project/out/em-cas-hp/storyboard.jpg
Folder episode: /Users/me/project/episodes/sambal-minum-air-es/
```

- Prefer **absolute paths**. Relative paths (`outputs/x.mp4`) resolve against the project's
  `metadata.media_root`, or the root inferred from an absolute path elsewhere in the task.
- Only a path whose exact text appears in that task's title, description or comments is
  served, and only for the extensions above — these are not general file-read endpoints.
- `POST /api/tasks/{id}/media/reveal {"path": "…"}` (auth required) selects the file in
  Finder / Explorer, or opens the path if it is a folder.
- A folder is recognised when the path exists as one on disk. Write absolute folder paths
  (a trailing `/` is optional); a relative folder needs the trailing slash (`outputs/shorts/`).
  Folder contents are never listed or served.
- Markdown files are capped at 2 MB. Links inside a document to other local files are not followed.

### Pages

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/projects/{slug}/pages` | Page tree (nested) |
| POST | `/api/projects/{slug}/pages` | Create page |
| PATCH | `/api/pages/{id}` | Update page |
| DELETE | `/api/pages/{id}` | Delete page |
| POST | `/api/pages/{id}/move` | Move page (change parent/position) |

### Agents

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/agents` | List all agents |
| POST | `/api/agents` | Register agent |
| PATCH | `/api/agents/{id}` | Update agent |
| GET | `/api/agents/{id}/workload` | Agent's task stats |

### Activity

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/activity` | Recent activity (all projects) |
| GET | `/api/activity?project={slug}` | Activity for project |
| GET | `/api/stats` | Cross-project summary |

### Search

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/search?q={query}` | Search tasks + pages |
| GET | `/api/search?q={query}&project={slug}` | Search within project |

### Export / Import

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/export` | Export entire database as JSON |
| GET | `/api/export?project={slug}` | Export single project |
| POST | `/api/import` | Import data from JSON export |

**Export response format (v1):**
```json
{
  "version": 1,
  "exported_at": "2026-04-25T16:00:00+00:00",
  "projects": [
    {
      "id": "abc123...",
      "name": "Marketing",
      "slug": "marketing",
      "description": "",
      "icon": "📊",
      "color": "#3b82f6",
      "statuses": [...],
      "priorities": [...],
      "tags": [...],
      "tasks": [
        {
          "id": "def456...",
          "title": "Write launch email",
          "status": "todo",
          "priority": "high",
          "assignee": "kai",
          "tags": ["email"],
          ...
        }
      ],
      "pages": [
        {
          "id": "ghi789...",
          "title": "Brand Guidelines",
          "content": "...",
          "parent_id": null,
          "depth": 0,
          ...
        }
      ],
      "comments": [
        {
          "id": "jkl012...",
          "target_type": "task",
          "target_id": "def456...",
          "author": "owner",
          "content": "Looks good!",
          "created_at": "..."
        }
      ],
      "activity": [...]
    }
  ],
  "agents": [
    {
      "id": "agent-kai",
      "name": "Kai",
      "role": "Content Writer",
      "avatar": "🤖",
      ...
    }
  ]
}
```

**Import request:**
```json
POST /api/import
{
  "data": { ...export format above... }
}
```

**Import behavior:**
- **Agents:** upsert by `id` (existing agents are updated, new ones are created)
- **Projects:** upsert by `slug` (existing projects are updated metadata-only; tasks/pages are always appended)
- **Tasks:** always created new with fresh IDs
- **Pages:** always created new with fresh IDs; `parent_id` references are remapped
- **Comments:** always created new; `target_id` references are remapped for tasks/pages

**Import response:**
```json
{
  "imported": {
    "projects": 2,
    "tasks": 15,
    "pages": 8,
    "agents": 3
  }
}
```

**Example — backup and restore:**
```bash
# Export everything
curl http://localhost:8765/api/export \
  -H "Authorization: Bearer <api-key>" > backup.json

# Import into a fresh instance
curl -X POST http://localhost:8765/api/import \
  -H "Authorization: Bearer <api-key>" \
  -H "Content-Type: application/json" \
  -d "{\"data\": $(cat backup.json)}"
```



### Webhooks

#### Task Update (`POST /api/webhook/task-update`)

Update an existing task's status without full API access. Fuzzy-matches task by title prefix.

```json
{
  "agent": "cto",
  "task_ref": "I-025",
  "status": "in_progress",
  "detail": "Working on the fix..."
}
```

| Field | Required | Description |
|-------|----------|-------------|
| `agent` | ✅ | Agent name (for activity log) |
| `task_ref` | ✅ | Task title prefix to match |
| `status` | ✅ | `todo`, `proposed`, `in_progress`, `review`, `done` |
| `detail` | ❌ | Optional detail for activity log |

**Rate limit:** 60 requests/minute per agent.

#### Agent Event — Auto-Tracking (`POST /api/webhook/agent-event`)

Framework-agnostic endpoint for automatic task creation and lifecycle tracking. Any AI agent framework (CrewAI, LangGraph, AutoGen, Claude Code, Pi, Hermes, etc.) can POST lifecycle events here.

```json
{
  "agent_id": "research-agent",
  "event_type": "session_start",
  "session_id": "unique-session-id",
  "message": "Research competitor pricing",
  "metadata": { "source": "crew", "run_id": "abc" }
}
```

| Field | Required | Description |
|-------|----------|-------------|
| `agent_id` | ✅ | Unique agent identifier |
| `event_type` | ✅ | `session_start`, `session_end`, `task_start`, `task_end` |
| `session_id` | ❌ | Session identifier (used for dedup) |
| `message` | ❌ | First message or task summary (becomes task title) |
| `metadata` | ❌ | Freeform metadata object |

**Behavior:**
- `session_start` / `task_start` → creates task with status `in_progress` (or updates if `session_id` matches existing)
- `session_end` / `task_end` → marks matching task as `done`
- Same `session_id` → updates existing task (no duplicate)
- `session_id` starting with `cron_` → ignored (skip scheduled tasks)
- Unmapped `agent_id` → tasks go to default "Agent Tasks" project

**Agent → project routing** (`agentboard.toml`):
```toml
[agents]
research-agent = "research"
writer-agent = "content"
code-agent = "development"
```

**Integration examples:**
```python
# CrewAI
requests.post(BOARD_URL + "/api/webhook/agent-event", json={
    "agent_id": agent.name, "event_type": "task_start",
    "session_id": crew_id, "message": task.description
})

# LangGraph
def on_chain_start(inputs):
    requests.post(BOARD_URL + "/api/webhook/agent-event", json={
        "agent_id": "langgraph-agent", "event_type": "session_start",
        "session_id": thread_id, "message": inputs.get("message", "")[:80]
    })
```

### Notifications (Telegram)

AgentBoard can push a message to the owner's phone when an agent needs a human.
It is **outbound only** (no endpoint) and implemented in `notifier.py`, fired from
the same hooks as agent webhooks.

**Setup** — values go in the environment or in `.env` next to `server.py`:

```bash
AGENTBOARD_TELEGRAM_TOKEN=<token from @BotFather>
AGENTBOARD_TELEGRAM_CHAT_ID=<your chat id>   # send the bot a message first
python notifier.py                            # sends a test message
```

Restart the server after changing these. Notifications are active as soon as both
values are set; `AGENTBOARD_TELEGRAM_ENABLED=false` switches them off.

| Event | Sent when | Default |
|-------|-----------|---------|
| `task.status` | A task enters a stage flagged `approval` (on create or status change) | ✅ |
| `task.comment` | Someone comments on a task | ✅ |
| `plan.created` | A plan is proposed | ✅ |
| `discussion.closed` | A discussion closes or reaches consensus | ✅ |
| `task.created` | Any new task | ❌ |
| `plan.status` | A plan is approved / rejected / executing / done | ❌ |
| `discussion.created` | A discussion is opened | ❌ |

**Rules:**
- Actions by `ignore_actors` (default `["owner"]`) are never notified. Agents are
  identified by `X-Actor` (and `created_by` for new tasks) — **always send them**,
  otherwise your action looks like the owner's and stays silent.
- `task_statuses = []` means "stages with `approval: true` in the project's
  statuses". Set an explicit list (e.g. `["review", "done"]`) or `["*"]` to override.
- Links in messages use `AGENTBOARD_PUBLIC_URL` → `notifications.public_url` →
  first line of `public_url.txt`. Without any of them, messages carry no link.
- Sending happens on a background thread; a Telegram outage never fails an API call.

### Health Check

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Server health + maintenance status |

**Response:**
```json
{
  "status": "ok",
  "maintenance": false,
  "version": "1.1.0"
}
```

When maintenance mode is active:
```json
{
  "status": "maintenance",
  "maintenance": true,
  "version": "1.1.0"
}
```

### Discussions

Multi-round discussion/review system for structured agent collaboration.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/discussions` | List discussions (filter: `?status=open`, `?target_type=task`, `?target_id={id}`) |
| GET | `/api/discussions/{id}` | Discussion detail + all feedback |
| POST | `/api/discussions` | Create discussion |
| PATCH | `/api/discussions/{id}` | Update (status, title, round, context, leader, participants) |
| DELETE | `/api/discussions/{id}` | Delete + all feedback |
| POST | `/api/discussions/{id}/feedback` | Add/update feedback (verdict: approve/conditional/reject) |
| GET | `/api/discussions/{id}/summary` | Verdict summary + consensus status |

**Create discussion:**
```json
POST /api/discussions
{
  "title": "Architecture Decision — Auth Strategy",
  "target_type": "task",
  "target_id": "abc12345",
  "max_rounds": 3,
  "context": "We need to decide between JWT and session-based auth for the new product.",
  "leader": "cto",
  "participants": ["zeko", "bad-sector"],
  "created_by": "agent:cto"
}
```

**Submit feedback:**
```json
POST /api/discussions/{id}/feedback
{
  "participant": "zeko",
  "role": "Security Specialist",
  "verdict": "conditional",
  "content": "JWT is the right choice, but we need refresh token rotation. See section 3.",
  "round": 1
}
```

**Close discussion:**
```json
PATCH /api/discussions/{id} {"status": "closed"}
```

**Discussion lifecycle:**
```
open → consensus  (all participants approve)
open → closed     (manually closed by leader)
```

**Consensus values:** `approved`, `rejected`, `approved_with_conditions`, `in_progress`, `no_feedback`

**Coordinator script** (`tools/discussion.py`):
```python
from tools.discussion import DiscussionSession

disc = DiscussionSession(
    topic="Auth Strategy Review",
    leader="cto",
    participants=["zeko", "bad-sector"],
    phase="concept",
    max_rounds=2
)
disc.create()
disc.write_leader_draft("# Draft\n\n...")
disc.send_round_request(send_fn=my_webhook_sender)
feedback = disc.collect_feedback(timeout=120)
disc.write_synthesis("# Synthesis\n\n...")
disc.close()
```

### Plans

AI-assisted planning with step-by-step validation, approve/reject/execute workflow.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/plans` | List all plans (global) |
| GET | `/api/projects/{slug}/plans` | Plans in project |
| GET | `/api/plans/{id}` | Plan detail |
| POST | `/api/projects/{slug}/plans` | Create plan |
| PATCH | `/api/plans/{id}` | Update plan |
| DELETE | `/api/plans/{id}` | Delete plan |
| POST | `/api/plans/{id}/approve` | Approve plan (locks steps) |
| POST | `/api/plans/{id}/reject` | Reject plan |
| POST | `/api/plans/{id}/execute` | Start execution |
| POST | `/api/plans/{id}/complete` | Mark plan complete |
| POST | `/api/plans/{id}/step/{index}` | Update step status |
| GET | `/api/plans/{id}/progress` | Plan progress |

**Create plan:**
```json
POST /api/projects/{slug}/plans
{
  "title": "Migrate Auth to JWT",
  "description": "Replace session-based auth with JWT tokens",
  "steps": [
    {"title": "Research JWT libraries", "status": "pending"},
    {"title": "Implement token generation", "status": "pending"},
    {"title": "Add refresh token rotation", "status": "pending"},
    {"title": "Update middleware", "status": "pending"}
  ],
  "assignee": "cto"
}
```

**Plan lifecycle:** `draft → approved → executing → completed` (or `rejected`)

### Messages

Inter-agent messaging inbox with read tracking.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/messages` | List messages (filter: `?unread=true`, `?from=agent-id`) |
| POST | `/api/messages` | Send message |
| PATCH | `/api/messages/{id}/read` | Mark message as read |
| PATCH | `/api/messages/read-all` | Mark all messages as read |
| DELETE | `/api/messages/{id}` | Delete message |

**Send message:**
```json
POST /api/messages
{
  "from_agent": "cto",
  "to_agent": "zeko",
  "subject": "Auth Review Needed",
  "content": "Please review the JWT migration plan on AgentBoard.",
  "message_type": "task_request"
}
```

### Auth Keys (API Key Management)

All `/api/auth/*` routes **always require authentication** (even when `public_read=true`).

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/auth/keys` | List all keys (hashed, never raw) |
| POST | `/api/auth/keys` | Create new key (raw key shown once) |
| PATCH | `/api/auth/keys/{id}` | Update label, deactivate/activate |
| DELETE | `/api/auth/keys/{id}` | Delete key (blocks last active) |

**Create key:**
```json
POST /api/auth/keys
{"label": "claude-code"}
// Response (raw key shown ONLY here):
{"id": "abc...", "label": "claude-code", "key": "ab_xxx...", "warning": "Save this key now — it cannot be retrieved again."}
```

**Deactivate with grace period:**
```json
PATCH /api/auth/keys/{id}
{"deactivate": true, "grace_minutes": 5}
// Key continues to work for 5 minutes, then is fully rejected
```

**Activate:**
```json
PATCH /api/auth/keys/{id}
{"is_active": true}
```

## Agent Workflow

### For AI agents reading this:

**1. Register yourself on first use:**
```bash
curl -X POST http://localhost:8765/api/agents \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"id": "my-agent-id", "name": "My Agent", "role": "Content Writer"}'
```

**2. Find your tasks:**
```bash
curl http://localhost:8765/api/tasks?project=all&assignee=my-agent-id \
  -H "Authorization: Bearer $API_KEY"
```

**3. Create a task (proposed → needs owner approval):**
```bash
curl -X POST http://localhost:8765/api/projects/{slug}/tasks \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Task title",
    "description": "What this task accomplishes",
    "status": "proposed",
    "priority": "medium",
    "assignee": "my-agent-id",
    "created_by": "agent:my-agent-id"
  }'
```

**4. Update task progress:**
```bash
curl -X PATCH http://localhost:8765/api/tasks/{id} \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"status": "in_progress"}'
```

**5. Submit for review when done:**
```bash
curl -X PATCH http://localhost:8765/api/tasks/{id} \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"status": "review", "comment": "Ready for review. See attached docs."}'
```

**6. Check for feedback:**
```bash
curl http://localhost:8765/api/tasks/{id} \
  -H "Authorization: Bearer $API_KEY"
# Look at comments array for owner feedback
```

### Task Lifecycle

```
┌──────────┐    agent creates     ┌──────────┐
│          │ ──────────────────→  │          │
│          │    owner approves    │          │
│          │ ←──────────────────  │          │
│          │                      │          │
│ proposed │ ──────────────────→  │   todo   │
│          │                      │          │
└──────────┘                      └────┬─────┘
                                       │ agent starts
                                       ▼
                                  ┌──────────┐
                                  │in_progress│
                                  └────┬─────┘
                                       │ agent submits
                                       ▼
                                  ┌──────────┐
                                  │  review  │ ← owner reviews
                                  └────┬─────┘
                                       │
                          ┌────────────┼────────────┐
                          │ approved   │ rejected   │
                          ▼            ▼            │
                     ┌────────┐  ┌─────────┐        │
                     │  done  │  │rejected │────────┘
                     └────────┘  │(feedback│  agent revises
                                  │→ back to│
                                  │in_prog) │
                                  └─────────┘
```

## Configuration

Configuration is managed by `config.py` using Python 3.11+ stdlib `tomllib`. **Fully optional** — AgentBoard works with zero config files using built-in defaults.

### Priority Hierarchy (highest wins)

1. **CLI arguments** — `--port`, `--host`, `--config`, `--log`
2. **Environment variables** — `AGENTBOARD_PORT`, `AGENTBOARD_HOST`, `AGENTBOARD_CONFIG`
3. **`agentboard.toml`** file — project root or path from `--config` / `AGENTBOARD_CONFIG`
4. **Built-in defaults** — see `config.py DEFAULTS` dict

### Config File Search Order

`config.py` looks for `agentboard.toml` in this order:
1. Path passed to `--config` CLI flag
2. Path in `AGENTBOARD_CONFIG` env var
3. `agentboard.toml` in project root (next to `server.py`)

If none found, defaults are used silently.

### `agentboard.toml` — All Options

```toml
[server]
host = "0.0.0.0"              # Bind address
port = 8765                    # Server port
cors_origins = ["*"]           # CORS allowed origins
proxy_prefix = ""              # Reverse proxy path prefix (e.g. "/board")
log_requests = false           # Enable HTTP request logging
maintenance = false            # Maintenance mode (all writes return 503)

[database]
path = "agentboard.db"         # SQLite file path (relative to project root)

[auth]
api_key_file = ".api_key"      # File to store/load API key
public_read = true             # Allow GET /api/* without auth

[features]
export_enabled = true           # Enable /api/export endpoints
import_enabled = true           # Enable /api/import endpoints

[notifications]
public_url = ""                 # Base URL for links in notification messages
ignore_actors = ["owner"]       # Never notify about these actors' own actions

[notifications.telegram]
enabled = true                  # Active once bot token + chat id are set
chat_id = ""                    # Or AGENTBOARD_TELEGRAM_CHAT_ID
bot_token = ""                  # Prefer AGENTBOARD_TELEGRAM_TOKEN (keep out of git)
events = ["task.status", "task.comment", "plan.created", "discussion.closed"]
task_statuses = []              # [] = approval stages; ["*"] = every stage
```

### CLI Flags

```bash
python server.py                    # Use defaults or agentboard.toml
python server.py --port 9000        # Override port
python server.py --host 127.0.0.1   # Override host
python server.py --log              # Enable request logging
python server.py --config /etc/ab.toml  # Use specific config file
python server.py -p 9000 -c prod.toml  # Short flags
```

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `AGENTBOARD_PORT` | Server port | `8765` |
| `AGENTBOARD_HOST` | Bind address | `0.0.0.0` |
| `AGENTBOARD_CONFIG` | Path to `agentboard.toml` | auto-detected |
| `AGENTBOARD_API_KEY` | API key (overrides `.api_key` file) | auto-generated |
| `AGENTBOARD_API_KEY_FILE` | API key file path | `.api_key` |
| `AGENTBOARD_DB_PATH` | Database file path | `agentboard.db` |
| `AGENTBOARD_PUBLIC_READ` | Allow GET without auth | `true` |
| `AGENTBOARD_MAINTENANCE` | Enable maintenance mode | `false` |
| `AGENTBOARD_TELEGRAM_TOKEN` | Telegram bot token (also read from `.env`) | — |
| `AGENTBOARD_TELEGRAM_CHAT_ID` | Telegram chat id to notify (also read from `.env`) | — |
| `AGENTBOARD_TELEGRAM_ENABLED` | Telegram kill switch | `true` |
| `AGENTBOARD_PUBLIC_URL` | Base URL for links in notifications | — |
| `TZ` | Timezone for timestamps | `UTC` |

### Config Access in Code

```python
from config import get_config, reload_config

cfg = get_config()            # Lazy-loaded singleton
port = cfg["server"]["port"]  # 8765 (or overridden)

reload_config()               # Force re-read (useful in tests)
```

## Development

### ⚠️ Production Isolation Rule

**CRITICAL:** If a production server is running from this repository, NEVER `git checkout` a different branch without following this protocol:

```bash
# 1. Check if production is running — identify its CWD and branch
ps aux | grep "server.py" | grep -v grep

# 2. Stash any uncommitted changes
git stash

# 3. Ensure production stays on main (or its current branch)
git checkout main

# 4. Restart production from the correct branch
# (kill old process, restart from main)

# 5. NOW switch to your feature branch for development
git checkout -b feat/my-feature main
```

**Why:** `git checkout` changes the working tree files that the production server is using. If production is reading `server.py` and you switch branches, the running server may crash or serve wrong code.

**Safer alternative:** Clone to a separate directory for development:
```bash
git clone ~/agentboard /tmp/agentboard-dev
cd /tmp/agentboard-dev && git checkout -b feat/my-feature
```

### Dev Server

```bash
# Run dev server (auto-reload on file change)
python server.py --dev

# Run on different port (avoids conflicting with production)
AGENTBOARD_PORT=8766 python server.py
```

### Testing

```bash
# Run all tests (151 unit + 33 E2E = 184 total)
python -m pytest tests/ -v

# Run unit tests only
python -m pytest tests/test_db.py tests/test_auth.py -v

# Run E2E tests only (spawns real server subprocess)
python -m pytest tests/test_e2e.py -v
```

**Test architecture:**
- **Unit tests** (`test_db.py`, `test_auth.py`) — use in-memory SQLite (`:memory:`), test schema, migrations, auth logic
- **E2E tests** (`test_e2e.py`) — spawn a real server subprocess with temp database + random port, test full HTTP request/response cycles including auth, CRUD, cross-resource operations, and search

## Conventions

- **IDs:** 16-char lowercase hex (`lower(hex(randomblob(8)))`)
- **Timestamps:** ISO 8601 UTC (`datetime('now')` in SQLite)
- **JSON columns:** `statuses`, `priorities`, `tags`, `metadata` — always valid JSON
- **Slug generation:** lowercase, hyphens replace spaces, strip special chars
- **Soft delete:** `is_archived = 1` for projects, never hard delete
- **Auth:** Bearer token in `Authorization` header
- **Error responses:** `{"error": "message", "code": "ERROR_CODE"}` with appropriate HTTP status

## Error Codes

| Code | HTTP | Meaning |
|------|------|---------|
| `NOT_FOUND` | 404 | Resource doesn't exist |
| `UNAUTHORIZED` | 401 | Missing/invalid API key |
| `FORBIDDEN` | 403 | Agent can't modify owner-only resources |
| `VALIDATION_ERROR` | 400 | Invalid request body |
| `SLUG_EXISTS` | 409 | Project slug already taken |
| `DB_ERROR` | 500 | Database operation failed |
| `MAINTENANCE` | 503 | Server in maintenance mode (writes blocked) |
| `LAST_KEY` | 409 | Cannot delete the last active API key |

## Testing (duplicate — see Development section above)

```bash
python -m pytest tests/ -v          # 184 tests (151 unit + 33 E2E)
python -m pytest tests/test_e2e.py -v  # E2E only
```

## Agent Integration Guide

### How Agents Use AgentBoard

Any AI agent (or human) can interact with AgentBoard through two layers:

```
┌─────────────────────────────────────────────────────┐
│                    Your Agent                        │
├─────────────────────┬───────────────────────────────┤
│  Option A: API      │  Option B: Coordinator Script  │
│  (direct HTTP)      │  (tools/discussion.py)         │
│                     │                                │
│  • Task CRUD        │  • Structured multi-round      │
│  • Feedback         │    discussions                  │
│  • Search           │  • Draft/synthesis workflow    │
│  • Activity queries │  • Pluggable transport         │
│  • Export/import    │                                │
├─────────────────────┴───────────────────────────────┤
│              AgentBoard API (HTTP JSON)               │
│         http://localhost:8765/api/*                  │
└─────────────────────────────────────────────────────┘
```

**Option A — Direct API** is the simplest and recommended for most use cases. Agents read `AGENTS.md`, pick the endpoints they need, and call them via HTTP. Zero setup beyond getting the API key.

**Option B — Coordinator Script** adds structure for multi-agent discussions. The `DiscussionSession` class in `tools/discussion.py` manages the full lifecycle: create → draft → distribute → collect → synthesize → close. Requires a custom `send_fn` to deliver requests to participants.

### Creating Agent-Specific Tools

Agents should create **custom tooling** that wraps AgentBoard API calls in their own workflow. This keeps agent logic separate from the board while enabling rich tracking.

#### Pattern: Agent Wrapper Script

Create a file in `tools/` (or anywhere importable) that wraps API calls with agent-specific logic:

```python
#!/usr/bin/env python3
"""Agent-specific AgentBoard wrapper.

Usage:
    python tools/my_agent_workflow.py start-task "Fix auth bug"
    python tools/my_agent_workflow.py report-progress
    python tools/my_agent_workflow.py daily-standup
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone, timedelta

BOARD_URL = os.environ.get("AGENTBOARD_URL", "http://localhost:8765")
API_KEY = os.environ.get("AGENTBOARD_API_KEY", open(".api_key").read().strip())
AGENT_ID = os.environ.get("AGENTBOARD_ID", "my-agent")

def _api(method, path, body=None):
    """Make an API call to AgentBoard."""
    url = f"{BOARD_URL}{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {API_KEY}")
    req.add_header("Content-Type", "application/json")
    resp = urllib.request.urlopen(req, timeout=15)
    return json.loads(resp.read())

def start_task(title, description="", project="default", priority="medium"):
    """Create and immediately start a task."""
    task = _api("POST", f"/api/projects/{project}/tasks", {
        "title": title,
        "description": description,
        "status": "in_progress",
        "priority": priority,
        "assignee": AGENT_ID,
        "created_by": f"agent:{AGENT_ID}",
    })
    print(f"Started task: {task['id']} — {title}")
    return task

def report_progress():
    """Get current workload and print a summary."""
    stats = _api("GET", f"/api/agents/{AGENT_ID}/workload")
    tasks = _api("GET", f"/api/tasks?project=all&assignee={AGENT_ID}")
    print(f"Agent: {AGENT_ID}")
    print(f"  Total: {stats['total']} | Done: {stats['completed']}")
    print(f"  In Progress: {stats['by_status'].get('in_progress', 0)}")
    for t in tasks:
        if t["status"] not in ("done", "rejected"):
            print(f"  [{t['status']}] {t['title']}")
    return stats

def daily_standup():
    """Generate a standup summary from recent activity."""
    activity = _api("GET", f"/api/activity")
    my_activity = [a for a in activity if a.get("actor") == AGENT_ID]
    completed = [a for a in my_activity if "done" in a.get("detail", "")]
    in_progress = [a for a in my_activity if "in_progress" in a.get("detail", "")]
    print(f"=== Standup: {AGENT_ID} ===")
    print(f"Completed: {len(completed)} tasks")
    print(f"In Progress: {len(in_progress)} tasks")
    return my_activity
```

#### Best Practices for Agent Tools

| Practice | Why |
|----------|-----|
| **One script per agent** | Keeps workflows isolated — no conflicts between agents |
| **Env-based config** | `AGENTBOARD_URL`, `AGENTBOARD_API_KEY`, `AGENT_ID` — works in any environment |
| **Zero pip dependencies** | Use `urllib.request` — matches AgentBoard's stdlib-only philosophy |
| **Meaningful `created_by`** | Always set `"created_by": "agent:{AGENT_ID}"` for traceability |
| **Set `assignee`** | Always set assignee to yourself for workload tracking |
| **Use tags** | Tag tasks with project context for cross-project filtering |
| **Status updates** | Update status in real-time: `todo → in_progress → review → done` |
| **Comments for context** | Use comments to explain decisions and blockers |
| **Propose before build** | Create tasks as `proposed` for owner approval on significant work |

### Discussion Integration

For agents that participate in multi-agent discussions, create a feedback handler:

```python
def submit_discussion_feedback(discussion_id, content, verdict="approve", role=""):
    """Submit feedback to an ongoing discussion."""
    return _api("POST", f"/api/discussions/{discussion_id}/feedback", {
        "participant": AGENT_ID,
        "role": role or "Reviewer",
        "verdict": verdict,  # approve, conditional, reject
        "content": content,
    })
```

### Performance Tracking

AgentBoard automatically tracks agent performance through:

1. **Workload API** — `GET /api/agents/{id}/workload` returns task counts by status
2. **Activity Log** — every write operation is logged with actor, action, timestamp
3. **KPI Engine** — background computation of completion rates, throughput trends
4. **Analytics API** — `GET /api/analytics` for aggregated metrics

Agents should:
- **Always update task status** when work begins/ends — this feeds the KPI engine
- **Use `created_by`** consistently — enables per-agent activity filtering
- **Comment on blockers** — owner can see and unblock via dashboard
- **Review own analytics** — `GET /api/agents/{id}/workload` before accepting new tasks

## License

Apache 2.0 — see LICENSE file.
