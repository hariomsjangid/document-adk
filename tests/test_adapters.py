import json
from types import SimpleNamespace
import httpx
from doc_platform.adapters import Projections
from doc_platform.config import settings
from doc_platform.security import Principal

def test_search_pushes_tenant_and_acl_filter(monkeypatch):
    monkeypatch.setattr(settings(), 'elasticsearch_url', 'http://es')
    seen = []
    def handle(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={'hits':{'hits':[{'_id':'d1'}]}})
    p = Projections()
    p.http = httpx.Client(transport=httpx.MockTransport(handle))
    assert p.candidates(Principal('t1','u1',frozenset({'reader'}),frozenset({'legal'})), 'notice') == ['d1']
    filters = seen[0]['query']['bool']['filter']
    assert {'term':{'tenant':'t1'}} in filters
    assert filters[2]['bool']['minimum_should_match'] == 1

def test_index_tombstone_and_external_version(monkeypatch):
    monkeypatch.setattr(settings(), 'elasticsearch_url', 'http://es')
    def handle(r):
        assert r.url.params['version'] == '9'
        assert r.url.params['version_type'] == 'external_gte'
        assert json.loads(r.content)['text'] == ''
        assert json.loads(r.content)['status'] == 'DELETED'
        return httpx.Response(200, json={})
    p = Projections();p.http = httpx.Client(transport=httpx.MockTransport(handle))
    p.index(SimpleNamespace(id='d1',tenant='t1',owner='u1',groups=[],revision=9,status='DELETED',title='sensitive',text='secret'))

def test_analytics_parameterized_and_deduplicated(monkeypatch):
    monkeypatch.setattr(settings(), 'clickhouse_url', 'http://ch')
    def handle(r):
        assert r.url.params['param_tenant'] == "tenant' OR 1=1"
        sql = r.content.decode()
        assert "tenant' OR 1=1" not in sql
        assert 'uniqExact(event_id)' in sql
        return httpx.Response(200, json={'data':[{'kind':'DocumentAvailable','count':1}]})
    p=Projections();p.http=httpx.Client(transport=httpx.MockTransport(handle))
    assert p.usage("tenant' OR 1=1",7)[0]['count']==1
