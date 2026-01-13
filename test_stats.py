import hmac
import hashlib
import json
import os
import pytest
from fastapi.testclient import TestClient


os.environ["WEBHOOK_SECRET"] = "testsecret"
os.environ["DATABASE_URL"] = "sqlite:///test_stats.db"

from app.main import app
from app.storage import db
@pytest.fixture(autouse=True)
def setup_and_teardown():
   
    db.init_schema()
    yield
    try:
        os.remove("test_stats.db")
    except FileNotFoundError:
        pass
@pytest.fixture
def client():
   
    return TestClient(app)
def compute_signature(body: str, secret: str = "testsecret") -> str:
    return hmac.new(
        secret.encode('utf-8'),
        body.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
def insert_message(client, message_id: str, from_: str, to: str, ts: str, text: str = None):
    payload = {
        "message_id": message_id,
        "from": from_,
        "to": to,
        "ts": ts
    }
    if text:
        payload["text"] = text
    
    body = json.dumps(payload)
    signature = compute_signature(body)
    
    response = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Signature": signature
        }
    )
    assert response.status_code == 200
class TestStatsEmpty:
    def test_empty_stats(self, client):
        response = client.get("/stats")
        data = response.json()
        assert response.status_code == 200
        assert data["total_messages"] == 0
        assert data["senders_count"] == 0
        assert data["messages_per_sender"] == []
        assert data["first_message_ts"] is None
        assert data["last_message_ts"] is None
class TestStatsTotalMessages:
    def test_total_messages_count(self, client):
        for i in range(5):
            insert_message(
                client, f"m{i}", "+919876543210", "+14155550100",
                f"2025-01-15T10:0{i}:00Z"
            )
        response = client.get("/stats")
        data = response.json()
        assert data["total_messages"] == 5
class TestStatsSendersCount:  
    def test_unique_senders_count(self, client):
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z")
        insert_message(client, "m2", "+919876543210", "+14155550100", "2025-01-15T10:01:00Z")
        insert_message(client, "m3", "+911234567890", "+14155550100", "2025-01-15T10:02:00Z")
        insert_message(client, "m4", "+911111111111", "+14155550100", "2025-01-15T10:03:00Z")
        response = client.get("/stats")
        data = response.json()
        assert data["senders_count"] == 3
class TestStatsMessagesPerSender:
    def test_messages_per_sender_sorted_desc(self, client):
        for i in range(3):
            insert_message(
                client, f"s1_m{i}", "+919876543210", "+14155550100",
                f"2025-01-15T10:0{i}:00Z"
            )
        insert_message(client, "s2_m0", "+911234567890", "+14155550100", "2025-01-15T11:00:00Z")
        for i in range(2):
            insert_message(
                client, f"s3_m{i}", "+911111111111", "+14155550100",
                f"2025-01-15T12:0{i}:00Z"
            )
        response = client.get("/stats")
        data = response.json()
        counts = [s["count"] for s in data["messages_per_sender"]]
        assert counts == [3, 2, 1]
    def test_messages_per_sender_limit_10(self, client):
        for i in range(15):
            phone = f"+9100000000{i:02d}"
            insert_message(
                client, f"m{i}", phone, "+14155550100",
                f"2025-01-15T10:00:00Z"
            )
        response = client.get("/stats")
        data = response.json()
        assert len(data["messages_per_sender"]) <= 10
class TestStatsTimestampRange:
    def test_timestamp_range(self, client):
        insert_message(client, "m2", "+919876543210", "+14155550100", "2025-01-15T11:00:00Z")
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T09:00:00Z")
        insert_message(client, "m3", "+919876543210", "+14155550100", "2025-01-15T15:00:00Z")
        response = client.get("/stats")
        data = response.json()
        assert data["first_message_ts"] == "2025-01-15T09:00:00Z"
        assert data["last_message_ts"] == "2025-01-15T15:00:00Z"
class TestStatsResponseShape:
    def test_response_contains_required_fields(self, client):
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z")
        response = client.get("/stats")
        data = response.json()
        assert "total_messages" in data
        assert "senders_count" in data
        assert "messages_per_sender" in data
        assert "first_message_ts" in data
        assert "last_message_ts" in data
        sender = data["messages_per_sender"][0]
        assert "from" in sender
        assert "count" in sender
