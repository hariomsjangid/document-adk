"""Run against a local API; no model credential required."""
import httpx
import time
from uuid import uuid4
c = httpx.Client(base_url="http://127.0.0.1:8000", headers={"Authorization": "Bearer dev-alice"}, trust_env=False)
def checked(r):
    r.raise_for_status()
    return r.json()
d = checked(c.post("/v1/documents/upload-sessions", headers={"Idempotency-Key": str(uuid4())}, json={"title": "Supplier contract"}))
print("UPLOAD", d)
print(checked(c.put(d["upload_path"], headers={"Content-Type": "text/plain"}, content="Supplier contract: termination requires 30 days notice. Renewal is annual.")))
print(checked(c.post(d["complete_path"])))
for attempt in range(15):
    r = c.post("/v1/search", json={"query":"termination"})
    if r.status_code == 200 and r.json()["items"]:
        print("SEARCH", r.json()); break
    time.sleep(2)
print("USAGE", checked(c.get("/v1/analytics/usage")))
print("DOC ID", d["document_id"])
