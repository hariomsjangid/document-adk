# Validation report

Validated on 2026-10-21 with Python 3.12 and google-adk 1.39.1.

- `python -m pytest -q`: **13 passed**.
- Actual ADK Runner exercised with a deterministic scripted model: orchestrator delegates via AgentTool, specialist executes a function tool, tool receives the server-bound principal, final orchestrator event is emitted.
- ADK DatabaseSessionService creates and reads SQLite sessions and isolates user IDs.
- FastAPI request tests exercise uploads, completion, search, permissions and deletion approvals.
- Cross-tenant reads, spoofed tenant headers and insufficient roles are denied.
- Revoked document ACL overrides stale search candidate IDs.
- Duplicate upload completion creates one outbox event.
- Delete approvals bind tenant, requester, document revision and require explicit confirmation.
- Partial outbox delivery retries without redoing a successfully checkpointed sink.
- HTTP adapter contract tests verify Elasticsearch mandatory filters and tombstone revision guards, and ClickHouse tenant parameters / duplicate-safe counts.
- Compose YAML parsed successfully (six services).
- OpenAPI generated successfully (12 paths), included in docs/openapi.json.

Not executed:

- Live Gemini/Vertex AI calls (no model credentials supplied).
- Docker Compose services or real PostgreSQL/Elasticsearch/ClickHouse/Redis integration: Docker is unavailable in this execution environment.
- PingFederate issuer integration, production group provisioning or token revocation.
- Load, penetration, prompt-injection evaluation, availability-zone or regional recovery tests.

Warnings observed: upstream FastAPI TestClient HTTPX deprecation; ADK internal runner plugin-argument deprecation. Neither caused a test failure. The installed environment snapshot is in requirements.lock.txt; it is not a cross-platform hash-verified supply-chain lock.
