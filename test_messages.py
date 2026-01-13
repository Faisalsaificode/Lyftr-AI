
import hmac
import hashlib
import json
import os
import pytest
from fastapi.testclient import TestClient

# Set test environment variables before importing app
os.environ["WEBHOOK_SECRET"] = "testsecret"
os.environ["DATABASE_URL"] = "sqlite:///test_messages.db"

from app.main import app
from app.storage import db


@pytest.fixture(autouse=True)
def setup_and_teardown():
    db.init_schema()
    yield
    try:
        os.remove("test_messages.db")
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


class TestMessagesPagination:
    def test_default_pagination(self, client):
        # Insert a message
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z", "Hello")
        
        response = client.get("/messages")
        data = response.json()
        
        assert response.status_code == 200
        assert data["limit"] == 50
        assert data["offset"] == 0
        assert data["total"] == 1
        assert len(data["data"]) == 1
    
    def test_custom_limit_offset(self, client):
        # Insert multiple messages
        for i in range(5):
            insert_message(
                client, f"m{i}", "+919876543210", "+14155550100",
                f"2025-01-15T10:0{i}:00Z", f"Message {i}"
            )
        
        response = client.get("/messages?limit=2&offset=1")
        data = response.json()
        
        assert data["limit"] == 2
        assert data["offset"] == 1
        assert data["total"] == 5
        assert len(data["data"]) == 2
    
    def test_limit_max_100(self, client):
        response = client.get("/messages?limit=200")
        assert response.status_code == 422
    
    def test_limit_min_1(self, client):
        response = client.get("/messages?limit=0")
        assert response.status_code == 422


class TestMessagesFilters:
    def test_filter_by_from(self, client):
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z")
        insert_message(client, "m2", "+911234567890", "+14155550100", "2025-01-15T10:01:00Z")
        
        response = client.get("/messages?from=%2B919876543210")  # URL encoded +
        data = response.json()
        
        assert data["total"] == 1
        assert data["data"][0]["from"] == "+919876543210"
    
    def test_filter_by_since(self, client):
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T09:00:00Z")
        insert_message(client, "m2", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z")
        insert_message(client, "m3", "+919876543210", "+14155550100", "2025-01-15T11:00:00Z")
        
        response = client.get("/messages?since=2025-01-15T10:00:00Z")
        data = response.json()
        
        assert data["total"] == 2
    
    def test_filter_by_text_search(self, client):
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z", "Hello World")
        insert_message(client, "m2", "+919876543210", "+14155550100", "2025-01-15T10:01:00Z", "Goodbye")
        
        response = client.get("/messages?q=Hello")
        data = response.json()
        
        assert data["total"] == 1
        assert "Hello" in data["data"][0]["text"]
    
    def test_text_search_case_insensitive(self, client):
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z", "HELLO World")
        
        response = client.get("/messages?q=hello")
        data = response.json()
        
        assert data["total"] == 1


class TestMessagesOrdering:
    
    def test_ordering_ts_asc(self, client):
        insert_message(client, "m3", "+919876543210", "+14155550100", "2025-01-15T12:00:00Z")
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z")
        insert_message(client, "m2", "+919876543210", "+14155550100", "2025-01-15T11:00:00Z")
        
        response = client.get("/messages")
        data = response.json()
        
        timestamps = [m["ts"] for m in data["data"]]
        assert timestamps == sorted(timestamps)
    
    def test_ordering_message_id_secondary(self, client):
        insert_message(client, "mB", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z")
        insert_message(client, "mA", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z")
        insert_message(client, "mC", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z")
        
        response = client.get("/messages")
        data = response.json()
        
        message_ids = [m["message_id"] for m in data["data"]]
        assert message_ids == ["mA", "mB", "mC"]


class TestMessagesResponseShape:
    
    def test_response_contains_required_fields(self, client):
        insert_message(client, "m1", "+919876543210", "+14155550100", "2025-01-15T10:00:00Z", "Hello")
        
        response = client.get("/messages")
        data = response.json()
        
        assert "data" in data
        assert "total" in data
        assert "limit" in data
        assert "offset" in data
        
        message = data["data"][0]
        assert "message_id" in message
        assert "from" in message
        assert "to" in message
        assert "ts" in message
        assert "text" in message
    
    def test_empty_messages(self, client):
        response = client.get("/messages")
        data = response.json()
        
        assert data["data"] == []
        assert data["total"] == 0
