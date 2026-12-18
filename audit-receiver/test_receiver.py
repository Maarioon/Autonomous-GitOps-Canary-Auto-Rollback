from fastapi.testclient import TestClient

import gitops_audit_receiver as mod

client = TestClient(mod.app)


def setup_function():
    mod.audit_history.clear()
    mod.total_events = 0


def test_home_starts_empty():
    body = client.get("/").json()
    assert body["status"] == "running"
    assert body["total_events_logged"] == 0
    assert body["recent_events"] == []


def test_event_is_recorded():
    r = client.post("/webhook/gitops-events", json={"app": "payment-api", "event_type": "CANARY_ABORTED_AND_REVERTED", "revision": "main", "message": "reverted"})
    assert r.status_code == 202
    body = client.get("/").json()
    assert body["total_events_logged"] == 1
    assert body["recent_events"][0]["event_type"] == "CANARY_ABORTED_AND_REVERTED"
    assert "timestamp" in body["recent_events"][0]


def test_invalid_payload_rejected():
    assert client.post("/webhook/gitops-events", json={"app": "x"}).status_code == 422


def test_history_is_bounded():
    for i in range(1005):
        client.post("/webhook/gitops-events", json={"app": "a", "event_type": "E", "message": str(i)})
    assert len(mod.audit_history) == 1000
    assert mod.total_events == 1005
