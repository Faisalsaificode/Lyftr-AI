
import hmac
import hashlib
import logging
from typing import Optional
from datetime import datetime, timezone

from fastapi import FastAPI, Request, Response, HTTPException, Query, Header
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import ValidationError

from ..config import get_settings
from .models import (
    WebhookMessage, WebhookResponse, ErrorResponse,
    MessagesResponse, MessageItem, StatsResponse, SenderCount,
    HealthResponse
)
from ..storage import db
from ..logging_utils import setup_logging, get_logger, generate_request_id, RequestLogContext
from ..metrics import metrics, record_http_request, record_webhook_result


setup_logging()
logger = get_logger(__name__)


app = FastAPI(
    title="Lyftr Webhook API",
    description="Production-style FastAPI service for ingesting WhatsApp-like messages",
    version="1.0.0"
)


@app.on_event("startup")
async def startup_event():
   
    settings = get_settings()
    
    
    if not settings.is_webhook_secret_set():
        logger.error("WEBHOOK_SECRET is not set - application may not be ready")
    
    
    try:
        db.init_schema()
        logger.info("Database schema initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
   
    request_id = generate_request_id()
    request.state.request_id = request_id
    
    
    log_ctx = RequestLogContext(
        request_id=request_id,
        method=request.method,
        path=request.url.path
    )
    
    with log_ctx:
        response = await call_next(request)
        
        
        latency_ms = log_ctx.get_latency_ms()
        record_http_request(request.url.path, response.status_code, latency_ms)
        
        
        webhook_data = getattr(request.state, "webhook_log_data", {})
        log_ctx.set_extra(**webhook_data)
        
        
        log_level = logging.ERROR if response.status_code >= 400 else logging.INFO
        log_ctx.log_request(logger, response.status_code, log_level)
        
        return response


def verify_signature(body: bytes, signature: str, secret: str) -> bool:
    
    expected = hmac.new(
        secret.encode('utf-8'),
        body,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected.lower(), signature.lower())




@app.get("/health/live", response_model=HealthResponse, tags=["Health"])
async def health_live():
 
    return {"status": "ok"}


@app.get("/health/ready", response_model=HealthResponse, tags=["Health"])
async def health_ready():
   
    settings = get_settings()
    
    
    if not settings.is_webhook_secret_set():
        return JSONResponse(
            status_code=503,
            content={"status": "not ready", "reason": "WEBHOOK_SECRET not set"}
        )
    
    
    if not db.is_ready():
        return JSONResponse(
            status_code=503,
            content={"status": "not ready", "reason": "database not ready"}
        )
    
    return {"status": "ok"}




@app.post("/webhook", response_model=WebhookResponse, tags=["Webhook"])
async def webhook(
    request: Request,
    x_signature: Optional[str] = Header(None, alias="X-Signature")
):
    """
    Ingest inbound WhatsApp-like messages.
    
    Requires valid HMAC-SHA256 signature in X-Signature header.
    Idempotent: duplicate message_id will return 200 without inserting.
    """
    settings = get_settings()
    
    
    body = await request.body()
    
    
    webhook_log_data = {
        "message_id": None,
        "dup": False,
        "result": None
    }
    
    
    if not x_signature:
        webhook_log_data["result"] = "invalid_signature"
        request.state.webhook_log_data = webhook_log_data
        record_webhook_result("invalid_signature")
        raise HTTPException(
            status_code=401,
            detail="invalid signature"
        )
    
    if not verify_signature(body, x_signature, settings.webhook_secret):
        webhook_log_data["result"] = "invalid_signature"
        request.state.webhook_log_data = webhook_log_data
        record_webhook_result("invalid_signature")
        raise HTTPException(
            status_code=401,
            detail="invalid signature"
        )
    
    
    try:
        import json
        json_body = json.loads(body)
        message = WebhookMessage(**json_body)
    except json.JSONDecodeError as e:
        webhook_log_data["result"] = "validation_error"
        request.state.webhook_log_data = webhook_log_data
        record_webhook_result("validation_error")
        raise HTTPException(
            status_code=422,
            detail=f"Invalid JSON: {str(e)}"
        )
    except ValidationError as e:
        webhook_log_data["result"] = "validation_error"
        request.state.webhook_log_data = webhook_log_data
        record_webhook_result("validation_error")
        raise HTTPException(
            status_code=422,
            detail=e.errors()
        )
    
    webhook_log_data["message_id"] = message.message_id
    
    
    success, is_duplicate = db.insert_message(
        message_id=message.message_id,
        from_msisdn=message.from_,
        to_msisdn=message.to,
        ts=message.ts,
        text=message.text
    )
    
    webhook_log_data["dup"] = is_duplicate
    webhook_log_data["result"] = "duplicate" if is_duplicate else "created"
    request.state.webhook_log_data = webhook_log_data
    
    record_webhook_result("duplicate" if is_duplicate else "created")
    
    return {"status": "ok"}


@app.get("/messages", response_model=MessagesResponse, tags=["Messages"])
async def get_messages(
    limit: int = Query(50, ge=1, le=100, description="Number of messages to return"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    from_: Optional[str] = Query(None, alias="from", description="Filter by sender"),
    since: Optional[str] = Query(None, description="Filter messages since timestamp (ISO-8601 UTC)"),
    q: Optional[str] = Query(None, description="Free-text search in message text")
):

    messages, total = db.get_messages(
        limit=limit,
        offset=offset,
        from_filter=from_,
        since=since,
        q=q
    )
    
    
    data = [
        MessageItem(
            message_id=m["message_id"],
            from_=m["from"],
            to=m["to"],
            ts=m["ts"],
            text=m["text"]
        )
        for m in messages
    ]
    
    return MessagesResponse(
        data=data,
        total=total,
        limit=limit,
        offset=offset
    )




@app.get("/stats", response_model=StatsResponse, tags=["Analytics"])
async def get_stats():
   
    stats = db.get_stats()
    
    
    messages_per_sender = [
        SenderCount(from_=s["from"], count=s["count"])
        for s in stats["messages_per_sender"]
    ]
    return StatsResponse(
        total_messages=stats["total_messages"],
        senders_count=stats["senders_count"],
        messages_per_sender=messages_per_sender,
        first_message_ts=stats["first_message_ts"],
        last_message_ts=stats["last_message_ts"]
    )
@app.get("/metrics", tags=["Observability"])
async def get_metrics():
    return PlainTextResponse(
        content=metrics.export(),
        media_type="text/plain; charset=utf-8"
    )




@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail}
    )
