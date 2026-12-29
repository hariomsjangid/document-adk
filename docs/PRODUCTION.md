# Production integration decisions

This repository is a functional reference. Do not label the Docker topology highly available or compliant.

## Implemented versus extension work

| Capability | Implemented | Production extension |
|---|---|---|
| Google ADK | Orchestrator, 4 specialists, tool delegation, persisted run sessions | Durable workflow engine, cancellation, admission budgets, evaluation gates |
| Identity | RS256 JWT issuer/audience/expiry verification, configurable JWKS | Ping claim mapping, lifecycle deprovisioning, trusted device posture, auth outage metrics |
| Tenant boundary | Verified principal and current document ACL in services | Database RLS with non-owner roles, independently reviewed permission service |
| Upload | UTF-8 only, 1 MiB, local objects, checksums | GCS/S3 resumable upload, quarantine, AV, sandboxed PDF parsing, OCR |
| Search | ES tenant/access prefilters + current ACL recheck | Chunk retrieval, stable cursors, rank preservation, calibrated citation evaluation |
| Analytics | ClickHouse event table and deduplicated event counts | Bounded semantic metric catalog, event completeness watermark, search/download telemetry |
| Events | Transactional outbox, per-sink retry progress | Kafka transport, leases, inbox dedup, backoff scheduling, DLQ/replay workflows |
| Cache | Redis candidate IDs, short TTL, fallback | Tenant quotas, overload protection, current membership invalidation |
| Audit | SQL audit records, no raw query text | Immutable archive, read audit durability policy, access review and retention |
| Reconciliation | Missing objects / pending outbox inspection | Full partitioned source-vs-index manifests, repair approvals |
| HA | Deployment design only | Multiple zones, replicas, region fencing and recovery drills |

## Authorization caveats

JWT groups/roles reflect issuance time. Current document ACLs are checked on every read, but immediate group membership revocation needs a live policy service or consistent membership version mechanism. Configure token lifetime/revocation accordingly. An access check protects its decision point; this reference does not promise revocation midway through a model answer already being generated. Before stringent confidential deployments, reauthorize every cited dependency at output release and define semantics for in-flight requests.

Group IDs on the permissions API are strings in this reference. Add a tenant-scoped identity-directory lookup before accepting grants in production. A tenant admin is not automatically a document reader.

## Durable orchestration

ADK DatabaseSessionService saves conversational events. It does not provide a transactional workflow/side-effect protocol. Integrate a durable scheduler (for example a reviewed Temporal-based service) with run ownership, step IDs, deadlines, cancellation and approvals. Make tools idempotent using durable operation identities across process restarts. The current agent endpoint creates a new run each request; retrying an entire timed-out run is not idempotent across runs. Inspect tool outcomes before resubmitting.

## Routing and partitioning

Tenant directory -> home region -> isolated cell -> service. Stateless API routing uses health-aware load balancing. Kafka keys should keep a document's events ordered. PostgreSQL tenant shards use an explicit directory; move large tenants deliberately. ES custom routing requires careful hot-tenant handling. ClickHouse time partitions are distinct from cluster shards. Redis uses its native placement mechanism. Hashing does not establish ownership or authorization.

## HA and failures

Run API/agents in multiple zones, reserve failover headroom, and isolate model/OCR/search concurrency. PostgreSQL and ADK DB require backup and restore tests. ES replicas serve node failures; complete search outages return 503 instead of overwhelming PostgreSQL. CH outages degrade analytics. Cache fallback needs production bulkheads; local reference has no distributed rate limiter. Outbox capacity needs admission thresholds.

Regional recovery must fence previous owners and verify document bytes, metadata and permission freshness. Do not route sensitive content into an unapproved model region/provider during fallback. Rebuild derived indexes from source plus retained events. RPO/RTO are goals measured in drills, not properties of a YAML file.

## Deployment

Use reviewed schema migrations instead of create_all. Roll out expand/migrate/contract schemas. Canary the agents using tool correctness, unauthorized-access tests, hallucination/citation scores, latency and cost. Reindex ES to new generation then atomically switch aliases. Database changes must remain compatible with rollback. Pin container digests and upgrade the illustrative image versions through a vulnerability-reviewed process.

## Security and model controls

No shell, arbitrary SQL, URL fetch, code execution, generic HTTP, or delete-confirm tool is exposed. Tool argument validation and RBAC are enforcement; prompts are supporting guidance. Add prompt-injection evaluations with hostile documents, budget limits across nested agents, human-review UI for high-impact actions, egress policy, secret management, TLS/mTLS, encryption/key rotation and DLP. Do not store secrets or document text in general operational logs. ADK session data can contain excerpts: encrypt, restrict and expire it.
