# Lyftr Webhook API

A production-style FastAPI service that ingests inbound WhatsApp-like messages with HMAC-SHA256 signature verification, pagination, filtering, analytics, and Prometheus metrics.

## Features

- **Webhook Ingestion**: POST /webhook with HMAC-SHA256 signature verification
- **Idempotent Processing**: Duplicate messages return 200 without creating duplicates
- **Message Listing**: GET /messages with pagination and filters (from, since, q)
- **Analytics**: GET /stats with sender counts and timestamp ranges
- **Health Probes**: GET /health/live and /health/ready for container orchestration
- **Prometheus Metrics**: GET /metrics with request counters and latency histograms
- **Structured JSON Logs**: One JSON line per request with request_id, latency, and webhook-specific fields

## Quick Start

### Running with Docker Compose

```bash
# Set required environment variable
export WEBHOOK_SECRET="your-secret-key"

# Start the service
make up

# View logs
make logs

# Stop the service
make down
```

The API will be available at http://localhost:8000

### Running Locally (Development)

```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
export WEBHOOK_SECRET="your-secret-key"
export DATABASE_URL="sqlite:///app.db"
export LOG_LEVEL="DEBUG"

# Run the server
make dev
# or: uvicorn app.main:app --reload
```

## API Endpoints

### Health Probes

| Endpoint | Description |
|----------|-------------|
| `GET /health/live` | Returns 200 if app is running |
| `GET /health/ready` | Returns 200 if DB is ready and WEBHOOK_SECRET is set |

### Webhook

**POST /webhook**

Ingest an inbound message. Requires HMAC-SHA256 signature.

```bash
# Compute signature
BODY='{"message_id":"m1","from":"+919876543210","to":"+14155550100","ts":"2025-01-15T10:00:00Z","text":"Hello"}'
SIG=$(echo -n "$BODY" | openssl dgst -sha256 -hmac "$WEBHOOK_SECRET" | cut -d' ' -f2)

# Send request
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Signature: $SIG" \
  -d "$BODY"
```

**Request Body:**
```json
{
  "message_id": "m1",
  "from": "+919876543210",
  "to": "+14155550100",
  "ts": "2025-01-15T10:00:00Z",
  "text": "Hello"
}
```

**Response:** `{"status": "ok"}`

### Messages

**GET /messages**

List stored messages with pagination and filters.

```bash
# Basic listing
curl http://localhost:8000/messages

# With pagination
curl "http://localhost:8000/messages?limit=10&offset=0"

# Filter by sender
curl "http://localhost:8000/messages?from=%2B919876543210"

# Filter by timestamp
curl "http://localhost:8000/messages?since=2025-01-15T09:00:00Z"

# Text search
curl "http://localhost:8000/messages?q=Hello"
```

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | int | 50 | Results per page (1-100) |
| `offset` | int | 0 | Pagination offset |
| `from` | string | - | Filter by sender (exact match) |
| `since` | string | - | Filter by timestamp (ISO-8601 UTC) |
| `q` | string | - | Text search (case-insensitive) |

**Response:**
```json
{
  "data": [
    {
      "message_id": "m1",
      "from": "+919876543210",
      "to": "+14155550100",
      "ts": "2025-01-15T10:00:00Z",
      "text": "Hello"
    }
  ],
  "total": 1,
  "limit": 50,
  "offset": 0
}
```

### Stats

**GET /stats**

Get message analytics.

```bash
curl http://localhost:8000/stats
```

**Response:**
```json
{
  "total_messages": 123,
  "senders_count": 10,
  "messages_per_sender": [
    {"from": "+919876543210", "count": 50},
    {"from": "+911234567890", "count": 30}
  ],
  "first_message_ts": "2025-01-10T09:00:00Z",
  "last_message_ts": "2025-01-15T10:00:00Z"
}
```

### Metrics

**GET /metrics**

Prometheus-style metrics.

```bash
curl http://localhost:8000/metrics
```

**Sample Output:**
```
# HELP http_requests_total Counter metric
# TYPE http_requests_total counter
http_requests_total{path="/webhook",status="200"} 15
http_requests_total{path="/webhook",status="401"} 2

# HELP webhook_requests_total Counter metric
# TYPE webhook_requests_total counter
webhook_requests_total{result="created"} 10
webhook_requests_total{result="duplicate"} 5

# HELP request_latency_ms Histogram metric
# TYPE request_latency_ms histogram
request_latency_ms_bucket{le="100",path="/webhook"} 20
request_latency_ms_bucket{le="+Inf",path="/webhook"} 25
```

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `WEBHOOK_SECRET` | Yes | - | Secret key for HMAC-SHA256 signature verification |
| `DATABASE_URL` | No | `sqlite:////data/app.db` | SQLite database URL |
| `LOG_LEVEL` | No | `INFO` | Log level (DEBUG, INFO, WARNING, ERROR) |

## Design Decisions

### HMAC Signature Verification

The signature is computed as:
```
signature = hex(HMAC-SHA256(secret=WEBHOOK_SECRET, message=<raw request body bytes>))
```

- Uses constant-time comparison (`hmac.compare_digest`) to prevent timing attacks
- Signature verification happens before any JSON parsing or validation
- Invalid signatures return 401 immediately without database access

### Pagination Contract

The `/messages` endpoint uses offset-based pagination:
- `limit`: Number of results to return (1-100, default 50)
- `offset`: Number of results to skip (0+, default 0)
- `total`: Total count of matching records (ignoring pagination)

Results are ordered by `ts ASC, message_id ASC` for deterministic ordering.

### Stats Computation

Stats are computed directly from SQL queries for efficiency:
- `total_messages`: COUNT(*) from messages table
- `senders_count`: COUNT(DISTINCT from_msisdn)
- `messages_per_sender`: GROUP BY with ORDER BY count DESC, LIMIT 10
- `first_message_ts` / `last_message_ts`: MIN/MAX aggregations

### Metrics Design

Metrics follow Prometheus conventions:
- **Counters**: `http_requests_total`, `webhook_requests_total`
- **Histograms**: `request_latency_ms` with bucket boundaries
- Labels include `path`, `status`, and `result` for filtering

### Structured Logging

Each request generates one JSON log line with:
- `ts`: ISO-8601 server timestamp
- `request_id`: Unique 8-character identifier
- `method`, `path`, `status`, `latency_ms`: Request metadata
- For webhooks: `message_id`, `dup`, `result`

## Testing

```bash
# Run all tests
make test

# Run with coverage
make test-coverage
```

## Project Structure

```
/app
├── main.py            # FastAPI app, middleware, routes
├── models.py          # Pydantic models for validation
├── storage.py         # SQLite database operations
├── logging_utils.py   # JSON logger configuration
├── metrics.py         # Prometheus metrics helpers
└── config.py          # Environment variable loading

/tests
├── test_webhook.py    # Webhook endpoint tests
├── test_messages.py   # Messages endpoint tests
└── test_stats.py      # Stats endpoint tests

Dockerfile             # Multi-stage Docker build
docker-compose.yml     # Container orchestration
Makefile               # Build and run targets
README.md              # This file
```
