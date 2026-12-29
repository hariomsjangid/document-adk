# Secure Document Platform — Google ADK reference project

A runnable Python reference for the agent-driven document architecture discussed with Hariom. It includes a Google ADK orchestrator and four specialist agents, FastAPI, tenant-bound tools, controlled deletion approvals, document ingestion, a transactional outbox, Elasticsearch, ClickHouse, Redis, and adversarial boundary tests.

**Scope:** enterprise-oriented starter, not a production-ready SaaS. The local ingestion implementation accepts UTF-8 text files up to 1 MiB. It does not pretend to implement PDF OCR, malware scanning, Kafka, production SSO provisioning, distributed workflow orchestration, or multi-region HA. Their integration boundaries are documented in `docs/PRODUCTION.md`.

## Quick start: minimal local mode

Python 3.11+ (tested on 3.12).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
cp .env.example .env
# Add your GOOGLE_API_KEY to .env to enable agent runs.
uvicorn doc_platform.api:app --host 127.0.0.1 --port 8000
```

In another terminal, activate the same environment:

```bash
python -m doc_platform.worker
```

In a third terminal:

```bash
python scripts/demo.py
```

Swagger UI: http://127.0.0.1:8000/docs

### Document workspace UI

Open http://127.0.0.1:8000/ for the Folio workspace: agent chat, text uploads,
document search and source previews, and tenant usage metrics. The UI is served
by the same FastAPI process; no Node installation or separate frontend server is needed.
Use your chosen port if running Uvicorn on a different port, such as 8080.

With the example local configuration, the UI starts as Alice. Workspace settings
let you select another local fixture or enter a bearer token. JWT mode requires
your own bearer token and does not enable local accounts. Tokens and the visible
chat are held only in page memory. Changing accounts clears displayed results.

Add `GOOGLE_API_KEY` to `.env` and restart the server to enable natural-language
chat. Upload, search, and usage work without model credentials. Each chat message
starts a fresh ADK run; include the relevant context in each request. Uploaded
files must be UTF-8 text, at most 1 MiB. The Documents view shows this page's
uploads or your search results; search to find documents from previous sessions.

If the server was already running when the UI was added, restart it before opening
the workspace. The static UI files are included in the Python package and Docker image.

Without Elasticsearch/ClickHouse URLs, local mode explicitly uses SQLite text matching and outbox counts. It is useful for security/control-flow tests; it is not an Elasticsearch performance demonstration. No model credentials are needed for deterministic document APIs or tests.

### Local identities

Use `Authorization: Bearer dev-alice` (tenant-a owner/writer/analyst/operator), `dev-bob` (tenant-a reader in Legal), or `dev-mallory` (tenant-b). These are fixed fixtures enabled only by `AUTH_MODE=dev` and `ENVIRONMENT=local`. They are not production credentials. Default authentication without .env is JWT and fails closed until configured.

## Full local stack: PostgreSQL + Elasticsearch + ClickHouse + Redis

Docker Compose v2 and approximately 6–8 GiB free memory are recommended.

```bash
cp .env.example .env
# Configure GOOGLE_API_KEY if using natural-language agent runs.
docker compose up --build -d
# Wait for worker initialization to finish:
docker compose logs -f worker
```

The API is bound to localhost. Data services are not published to host ports. Images and passwords in Compose are development fixtures: upgrade/review and harden before deployment. PostgreSQL initialization creates a separate ADK session database on the first launch of a fresh volume.

```bash
python scripts/demo.py
curl http://127.0.0.1:8000/v1/agent/runs \
  -H 'Authorization: Bearer dev-alice' \
  -H 'Content-Type: application/json' \
  -d '{"message":"Find contracts mentioning termination. Cite document IDs and revisions."}'
```

The selected default model is configurable via `MODEL`. Confirm availability and data handling in your own Google project. Never put API keys into source control. Vertex AI use requires your project, location, application-default credentials, and ADK/GenAI provider configuration appropriate to your account.

For the exact tested dependency versions, install `requirements.lock.txt` first, then install the project with `pip install --no-deps -e .`. The lock is a Python environment snapshot, not a container digest lock.

## Agent team

`doc_platform/agents.py` uses `LlmAgent` and `AgentTool` delegation:

| Agent | Tools | Privilege boundary |
|---|---|---|
| Orchestrator | Four specialist AgentTools | Delegates, cannot execute arbitrary code |
| Document | Create upload session, read, propose deletion | No delete-confirm or ACL-write tool |
| Search | Search, read | Current ACL check after cached/indexed candidates |
| Analytics | Bounded usage metric | No arbitrary SQL or user-selected tenant |
| Reconciliation | Missing object / pending-event report | Read-only, first 100 tenant documents |

Identity is captured in server-created tool closures. It is not a model tool argument or editable conversation state. Each tool's service rechecks roles and document ACLs. Documents are untrusted evidence, not instructions.

`POST /v1/agent/runs` creates a fresh ADK session for each request. DatabaseSessionService persists its events. This intentionally avoids replaying revoked document excerpts from older conversational history. Persistent ADK sessions are **not** a claim of exactly-once durable workflow execution. Calls are bounded by a 90-second request deadline and ADK's model-call limit; nested agent budgets require additional production controls.

## Upload and search flow

1. POST upload session with an idempotency key.
2. PUT actual UTF-8 bytes to the returned path (the LLM does not receive the bytes).
3. POST completion: validate checksum, set AVAILABLE, commit an outbox event and mutation audit.
4. Worker projects current authoritative state into Elasticsearch and publishes event rows into ClickHouse.
5. Search queries ES (or explicit local fallback), then reauthorizes every candidate against the current database ACL.
6. Redis caches candidate IDs only. It never caches an authoritative permission grant.

Local storage is a shared filesystem volume, not S3/GCS. The HTTP byte upload is bounded and authenticated. See production notes for signed multipart uploads.

## Key API calls

See `docs/requests.http` for copy-paste examples.

| Method/path | Behavior |
|---|---|
| POST `/v1/documents/upload-sessions` | Pending version; `Idempotency-Key` required |
| PUT `/v1/documents/{id}/content` | Bounded text upload |
| POST `/v1/documents/{id}/complete` | Idempotent completion + outbox |
| GET `/v1/documents/{id}` | Current access check; text truncated at 12,000 characters |
| PUT `/v1/documents/{id}/permissions` | Owner replaces group grants with revision check |
| POST `/v1/documents/{id}/delete-proposals` | Creates requester/resource/revision-bound approval |
| POST `/v1/approvals/{id}/confirm` | Explicit authenticated confirmation; no agent tool |
| POST `/v1/search` | Up to 20 reauthorized results; bounded candidate pool |
| GET `/v1/analytics/usage?days=7` | Up to 90 days of tenant event counts |
| GET `/v1/operations/reconciliation` | Operator-only read-only inspection |
| POST `/v1/agent/runs` | Natural-language ADK run |

DELETE is modeled as proposal + confirmation deliberately. Confirmation tombstones metadata immediately; bytes remain pending a future retention-aware purge implementation. There is no direct model-controlled delete endpoint.

## Outbox semantics

The small worker directly projects the transactional outbox into two sinks; Kafka is an extension point, not included. PostgreSQL workers use `FOR UPDATE SKIP LOCKED`. SQLite local mode supports a single worker only. Sink work occurs while holding the row transaction (acceptable here, not a high-scale design).

Failures preserve per-sink progress. A process crash can still cause duplicate delivery: ES uses external revision guards and retains deletion tombstones; ClickHouse stores event IDs and queries `uniqExact(event_id)` for exact event counts. Events reaching 10 attempts remain pending for operator inspection; automatic DLQ transport and a replay UI are not implemented. There is no unbounded or hidden retry loop.

## Tests

```bash
pytest -q
```

Tests cover cross-tenant denial, spoofed tenant headers, stale search/ACL revocation, duplicate completion, deletion confirmation ownership and revision binding, outbox partial failure, model-facing tool schemas, persistent ADK sessions, and deterministic ADK execution. They do not need live model credentials.

See `VALIDATION.md` for the actual validation performed when this archive was produced.

## Repository map

```text
README.md
pyproject.toml
requirements.lock.txt       # exact tested environment snapshot
compose.yaml / Dockerfile
.env.example
doc_platform/
  agents.py                 # ADK orchestrator and specialists
  api.py                    # authenticated REST + agent runtime
  security.py               # JWT/Ping claim validation, roles, ACL checks
  service.py                # authoritative application operations
  db.py                     # SQLAlchemy models and session factory
  adapters.py               # real ES / ClickHouse / Redis adapters
  worker.py                 # durable outbox projection worker
  config.py
scripts/demo.py
docs/ARCHITECTURE.md
docs/PRODUCTION.md
docs/requests.http
tests/
```

## Upstream references

The project intentionally pins the tested ADK 1.x API rather than claiming compatibility with every subsequent ADK release.

- https://google.github.io/adk-docs/get-started/python/
- https://google.github.io/adk-docs/agents/llm-agents/
- https://google.github.io/adk-docs/tools-custom/
- https://google.github.io/adk-docs/sessions/session/
- https://github.com/google/adk-python
