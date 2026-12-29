from sqlalchemy import select, func
from doc_platform import db
from doc_platform.db import Outbox
from doc_platform.api import service
from doc_platform.worker import dispatch_once

def uploaded(c, headers):
    r = c.post("/v1/documents/upload-sessions", headers={**headers, "Idempotency-Key":"upload1"}, json={"title":"Private contract"})
    assert r.status_code == 201
    d = r.json()
    assert c.put(d["upload_path"], headers={**headers,"Content-Type":"text/plain"}, content="indemnity secret").status_code == 200
    assert c.post(d["complete_path"], headers=headers).status_code == 202
    return d["document_id"]

def test_auth_and_cross_tenant(client, alice):
    assert client.get("/v1/analytics/usage").status_code == 401
    ident = uploaded(client, alice)
    bad = {"Authorization":"Bearer dev-mallory", "X-Tenant-ID":"tenant-a"}
    assert client.get(f"/v1/documents/{ident}", headers=bad).status_code == 404
    assert client.post("/v1/search", headers=bad, json={"query":"secret"}).json()["items"] == []

def test_completion_idempotent(client, alice):
    ident = uploaded(client, alice)
    assert client.post(f"/v1/documents/{ident}/complete", headers=alice).status_code == 202
    with db.Session() as s:
        assert s.scalar(select(func.count()).select_from(Outbox)) == 1

def test_revocation_overrides_stale_search_candidates(client, alice, monkeypatch):
    ident = uploaded(client, alice)
    assert client.put(f"/v1/documents/{ident}/permissions", headers=alice,
        json={"groups":["legal"],"revision":2}).status_code == 200
    bob = {"Authorization":"Bearer dev-bob"}
    monkeypatch.setattr(service.projections, "candidates", lambda p,q:[ident])
    assert len(client.post("/v1/search",headers=bob,json={"query":"secret"}).json()["items"]) == 1
    assert client.put(f"/v1/documents/{ident}/permissions", headers=alice,
        json={"groups":[],"revision":3}).status_code == 200
    assert client.post("/v1/search",headers=bob,json={"query":"secret"}).json()["items"] == []

def test_delete_requires_bound_confirmation(client, alice):
    ident = uploaded(client, alice)
    a = client.post(f"/v1/documents/{ident}/delete-proposals",headers=alice).json()["approval_id"]
    assert client.get(f"/v1/documents/{ident}",headers=alice).status_code == 200
    assert client.post(f"/v1/approvals/{a}/confirm",headers={"Authorization":"Bearer dev-mallory"}).status_code == 404
    assert client.post(f"/v1/approvals/{a}/confirm",headers=alice).status_code == 200
    assert client.get(f"/v1/documents/{ident}",headers=alice).status_code == 404
    assert client.post(f"/v1/approvals/{a}/confirm",headers=alice).status_code == 200

def test_changed_document_invalidates_approval(client, alice):
    ident = uploaded(client, alice)
    a = client.post(f"/v1/documents/{ident}/delete-proposals",headers=alice).json()["approval_id"]
    client.put(f"/v1/documents/{ident}/permissions",headers=alice,json={"groups":[],"revision":2})
    assert client.post(f"/v1/approvals/{a}/confirm",headers=alice).status_code == 409

def test_outbox_partial_failure_recovers(client, alice):
    uploaded(client, alice)
    class Sink:
        indexes = 0
        attempts = 0
        def index(self,d): self.indexes += 1
        def analytics_event(self,e):
            self.attempts += 1
            if self.attempts == 1: raise TimeoutError()
    sink = Sink()
    assert dispatch_once(sink)
    assert dispatch_once(sink)
    assert not dispatch_once(sink)
    assert sink.indexes == 1
    with db.Session() as s:
        e = s.scalar(select(Outbox))
        assert e.done and e.attempts == 2

def test_read_only_user_cannot_upload_or_query_analytics(client):
    h = {"Authorization":"Bearer dev-bob", "Idempotency-Key":"x"}
    assert client.post("/v1/documents/upload-sessions",headers=h,json={"title":"X"}).status_code == 403
    assert client.get("/v1/analytics/usage",headers=h).status_code == 403
