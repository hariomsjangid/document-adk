"""Real HTTP adapters. Empty URLs select explicit local SQL fallbacks."""
import json
import httpx
import redis
from .config import settings

class Projections:
    def __init__(self):
        self.s = settings()
        self.http = httpx.Client(timeout=5.0, trust_env=False)
        self.cache = redis.Redis.from_url(self.s.redis_url, socket_timeout=0.25,
                                          socket_connect_timeout=0.25) if self.s.redis_url else None

    def cached(self, key):
        try:
            value = self.cache.get(key) if self.cache else None
            return json.loads(value) if value else None
        except (redis.RedisError, ValueError):
            return None

    def put_cache(self, key, value):
        if self.cache:
            try: self.cache.setex(key, 20, json.dumps(value))
            except redis.RedisError: pass

    def ensure(self):
        if self.s.elasticsearch_url:
            r = self.http.put(self.s.elasticsearch_url + "/documents", json={"mappings": {"properties": {
              "tenant": {"type":"keyword"}, "owner": {"type":"keyword"},
              "groups": {"type":"keyword"}, "status": {"type":"keyword"},
              "title": {"type":"text"}, "text": {"type":"text"}, "revision": {"type":"long"}}}})
            if r.status_code != 400 or r.json().get("error", {}).get("type") != "resource_already_exists_exception":
                r.raise_for_status()
        if self.s.clickhouse_url:
            sql = """CREATE TABLE IF NOT EXISTS document_events (
              event_id String, tenant String, kind String, document_id String,
              occurred_at DateTime64(3, 'UTC')) ENGINE = MergeTree
              PARTITION BY toYYYYMM(occurred_at) ORDER BY (tenant, occurred_at, event_id)"""
            self.http.post(self.s.clickhouse_url, content=sql).raise_for_status()

    def index(self, d):
        if self.s.elasticsearch_url:
            # Tombstone retained; delayed retries cannot resurrect deleted content.
            body = {"tenant": d.tenant, "owner": d.owner, "groups": d.groups,
                    "status": d.status, "title": d.title if d.status == "AVAILABLE" else "",
                    "text": d.text if d.status == "AVAILABLE" else "", "revision": d.revision}
            r = self.http.put(self.s.elasticsearch_url + "/documents/_doc/" + d.id,
                             params={"version": d.revision, "version_type": "external_gte"}, json=body)
            if r.status_code != 409: r.raise_for_status()

    def candidates(self, p, query):
        if not self.s.elasticsearch_url: return None
        key = "search:" + __import__('hashlib').sha256(json.dumps(
            [p.tenant, p.subject, sorted(p.groups), query]).encode()).hexdigest()
        ids = self.cached(key)
        if ids is not None: return ids
        body = {"size": 100, "_source": False, "query": {"bool": {
          "must": [{"multi_match": {"query": query, "fields": ["title^2", "text"]}}],
          "filter": [{"term": {"tenant": p.tenant}}, {"term": {"status": "AVAILABLE"}},
          {"bool": {"should": [{"term": {"owner": p.subject}}, {"terms": {"groups": sorted(p.groups)}}],
                    "minimum_should_match": 1}}]}}}
        r = self.http.post(self.s.elasticsearch_url + "/documents/_search", json=body)
        r.raise_for_status()
        ids = [h["_id"] for h in r.json()["hits"]["hits"]]
        self.put_cache(key, ids)
        return ids

    def analytics_event(self, e):
        if self.s.clickhouse_url:
            row = {"event_id": e.id, "tenant": e.tenant, "kind": e.kind,
                   "document_id": e.document_id, "occurred_at": e.occurred_at}
            r = self.http.post(self.s.clickhouse_url,
               params={"query": "INSERT INTO document_events FORMAT JSONEachRow", "date_time_input_format": "best_effort"},
               content=json.dumps(row) + "\n")
            r.raise_for_status()

    def usage(self, tenant, days):
        if not self.s.clickhouse_url: return None
        sql = """SELECT kind, uniqExact(event_id) AS count FROM document_events
          WHERE tenant = {tenant:String} AND occurred_at >= now() - toIntervalDay({days:UInt32})
          GROUP BY kind ORDER BY kind FORMAT JSON"""
        r = self.http.post(self.s.clickhouse_url, params={"param_tenant": tenant, "param_days": days}, content=sql)
        r.raise_for_status()
        return r.json()["data"]
