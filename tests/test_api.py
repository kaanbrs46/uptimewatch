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
