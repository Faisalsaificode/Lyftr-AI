import hmac
import hashlib
import urllib.request
import json


secret = "testsecret"
url = "http://localhost:8000/webhook"


body = json.dumps({
    "message_id": "m1",
    "from": "+919876543210",
    "to": "+14155550100",
    "ts": "2025-01-15T10:00:00Z",
    "text": "Hello"
})


signature = hmac.new(
    secret.encode('utf-8'),
    body.encode('utf-8'),
    hashlib.sha256
).hexdigest()

print(f"Signature: {signature}")


req = urllib.request.Request(url, data=body.encode('utf-8'))
req.add_header('Content-Type', 'application/json')
req.add_header('X-Signature', signature)

try:
    response = urllib.request.urlopen(req)
    print(f"Status: {response.status}")
    print(f"Response: {response.read().decode('utf-8')}")
except urllib.error.HTTPError as e:
    print(f"Error: {e.code}")
    print(f"Response: {e.read().decode('utf-8')}")