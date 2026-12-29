# Reference architecture

```mermaid
flowchart TD
  User[Client] --> API[FastAPI and token validation]
  API --> Root[ADK orchestrator]
  Root --> D[Document Agent]
  Root --> S[Search Agent]
  Root --> A[Analytics Agent]
  Root --> R[Reconciliation Agent]
  D --> Tools[Principal-bound application tools]
  S --> Tools
  A --> Tools
  R --> Tools
  API --> Tools
  Tools --> DB[PostgreSQL metadata and outbox]
  Tools --> Files[Private local object volume]
  Tools --> Cache[Redis candidate cache]
  Tools --> ES[Elasticsearch]
  Tools --> CH[ClickHouse]
  DB --> W[Outbox worker]
  W --> ES
  W --> CH
```

## Example journey

1. `scripts/demo.py` uses explicit local identity Alice to create an upload session.
2. It sends actual bytes over PUT, then completes the upload.
3. Metadata and an outbox event commit together. No cross-store distributed transaction is claimed.
4. The worker projects current document revision and writes an analytical event.
5. The user asks the orchestrator a question. AgentTool delegates to Search Agent.
6. Search tool resolves candidate IDs and checks current ACLs before releasing excerpts.
7. The final response cites document ID/revision. Model behavior needs evaluation; it is not proven by instructions alone.

Deletion is a separate workflow: agent proposes -> application shows resource/revision -> authenticated user explicitly confirms -> tombstone + event. The agent cannot call confirmation.
