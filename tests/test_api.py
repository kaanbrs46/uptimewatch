import pytest
from fastapi.testclient import TestClient
from app import main

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('UPTIME_DB', str(tmp_path / 'test.db'))
    return TestClient(main.app)

def add(client):
    return client.post('/api/monitors',json={'name':'Example','url':'https://example.com'} )

def test_create_and_duplicate(client):
    assert add(client).status_code == 201
    assert add(client).status_code == 409
    assert client.get('/api/monitors').json()[0]['status'] is None

def test_checks_and_history(client, monkeypatch):
    monitor = add(client).json()['id']
    responses = iter([{'status':'up','status_code':200,'latency_ms':42,'error':None},{'status':'down','status_code':503,'latency_ms':70,'error':None}])
    async def fake_probe(url): return next(responses)
    monkeypatch.setattr(main,'probe',fake_probe)
    for _ in range(2): assert client.post(f'/api/monitors/{monitor}/check').status_code == 200
    row = client.get('/api/monitors').json()[0]
    assert row['uptime_percent'] == 50 and row['status'] == 'down'
    assert len(client.get(f'/api/monitors/{monitor}/checks').json()) == 2
    assert client.delete(f'/api/monitors/{monitor}').status_code == 200
    assert client.get(f'/api/monitors/{monitor}/checks').status_code == 404

def test_invalid_input(client):
    assert client.post('/api/monitors',json={'name':'a','url':'not a url'}).status_code == 422
    assert client.post('/api/monitors',json={'name':' ','url':'https://example.com'}).status_code == 400
    assert client.get('/api/monitors/123/checks').status_code == 404

def test_private_address_rejected():
    import asyncio
    with pytest.raises(ValueError,match='public IP'):
        asyncio.run(main.ensure_public_url('http://127.0.0.1/'))

def test_dashboard(client):
    assert 'UptimeWatch' in client.get('/').text
    assert client.get('/static/app.js').status_code == 200


def test_scheduled_check_generates_one_alert_and_recovery(client, monkeypatch):
    import asyncio
    monitor = add(client).json()["id"]

    async def down(url):
        return {"status": "down", "status_code": 503, "latency_ms": 20, "error": None}

    monkeypatch.setattr(main, "probe", down)
    asyncio.run(main.check_due_monitors(300))
    asyncio.run(main.check_due_monitors(300))
    assert len(client.get(f"/api/monitors/{monitor}/checks").json()) == 1
    alerts = client.get("/api/notifications").json()
    assert [alert["status"] for alert in alerts] == ["down"]
    assert client.post(f"/api/notifications/{alerts[0]['id']}/acknowledge").status_code == 200

    async def up(url):
        return {"status": "up", "status_code": 200, "latency_ms": 15, "error": None}

    monkeypatch.setattr(main, "probe", up)
    assert client.post(f"/api/monitors/{monitor}/check").status_code == 200
    assert [alert["status"] for alert in client.get("/api/notifications").json()] == ["up"]


def test_probe_connects_by_validated_ip_with_original_tls_name(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager

    async def resolve(url):
        return "93.184.215.14"

    class Client:
        def __init__(self, **kwargs):
            assert not kwargs["follow_redirects"] and not kwargs["trust_env"]

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        @asynccontextmanager
        async def stream(self, method, url, headers, extensions):
            assert url.host == "93.184.215.14"
            assert headers["Host"] == extensions["sni_hostname"] == "example.com"
            yield type("Response", (), {"status_code": 200})()

    monkeypatch.setattr(main, "ensure_public_url", resolve)
    monkeypatch.setattr(main.httpx, "AsyncClient", Client)
    assert asyncio.run(main.probe("https://example.com/"))["status"] == "up"
