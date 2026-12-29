"""Small durable outbox dispatcher; no Kafka required for the reference."""
import logging
import time
from sqlalchemy import select, or_
from . import db
from .db import Outbox, Document
from .adapters import Projections

log = logging.getLogger(__name__)
def dispatch_once(projections=None):
    sink = projections or Projections()
    with db.Session.begin() as s:
        e = s.scalar(select(Outbox).where(Outbox.done == False, Outbox.attempts < 10)
                     .order_by(Outbox.occurred_at).with_for_update(skip_locked=True).limit(1))
        if e is None: return False
        e.attempts += 1
        try:
            d = s.get(Document, e.document_id)
            if d is None: raise RuntimeError("Missing authoritative document")
            if not e.index_done:
                sink.index(d)
                e.index_done = True
            if not e.analytics_done:
                sink.analytics_event(e)
                e.analytics_done = True
            e.done, e.error = True, ""
        except Exception as exc:
            # Do not retain content, URLs or credentials in error records.
            e.error = type(exc).__name__
            log.warning("projection_retry", extra={"event_id": e.id, "error_type": e.error})
    return True

def main():
    logging.basicConfig(level=logging.INFO)
    db.init_db()
    sink = Projections()
    while True:
        try:
            sink.ensure()
            break
        except Exception:
            log.warning("Projection stores not ready; retrying")
            time.sleep(5)
    while True:
        dispatch_once(sink)
        time.sleep(1)

if __name__ == "__main__": main()
