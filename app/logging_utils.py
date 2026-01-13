import json
import logging
import sys
import uuid
from datetime import datetime, timezone
from typing import Optional, Any, Dict
from contextvars import ContextVar

from .config import get_settings
request_context: ContextVar[Dict[str, Any]] = ContextVar("request_context", default={})


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        if hasattr(record, "request_id"):
            log_data["request_id"] = record.request_id
        if hasattr(record, "method"):
            log_data["method"] = record.method
        if hasattr(record, "path"):
            log_data["path"] = record.path
        if hasattr(record, "status"):
            log_data["status"] = record.status
        if hasattr(record, "latency_ms"):
            log_data["latency_ms"] = record.latency_ms
        if hasattr(record, "message_id"):
            log_data["message_id"] = record.message_id
        if hasattr(record, "dup"):
            log_data["dup"] = record.dup
        if hasattr(record, "result"):
            log_data["result"] = record.result
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        return json.dumps(log_data)


def setup_logging():
    settings = get_settings()
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    log_level = getattr(logging, settings.log_level, logging.INFO)
    root_logger.setLevel(log_level)
    root_logger.addHandler(handler)
    for logger_name in ["uvicorn", "uvicorn.error", "uvicorn.access"]:
        logger = logging.getLogger(logger_name)
        logger.handlers = []
        logger.addHandler(handler)
        logger.setLevel(log_level)
    return root_logger
def get_logger(name: str = __name__) -> logging.Logger:
    return logging.getLogger(name)
def generate_request_id() -> str:
    return str(uuid.uuid4())[:8]
class RequestLogContext:
    def __init__(
        self,
        request_id: str,
        method: str,
        path: str
    ):
        self.request_id = request_id
        self.method = method
        self.path = path
        self.start_time = None
        self.extra_data: Dict[str, Any] = {}
    
    def __enter__(self):
        self.start_time = datetime.now(timezone.utc)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        pass
    
    def set_extra(self, **kwargs):
        self.extra_data.update(kwargs)
    
    def get_latency_ms(self) -> float:
        if self.start_time:
            delta = datetime.now(timezone.utc) - self.start_time
            return delta.total_seconds() * 1000
        return 0.0
    
    def log_request(self, logger: logging.Logger, status: int, level: int = logging.INFO):
        latency_ms = round(self.get_latency_ms(), 2)
        
        extra = {
            "request_id": self.request_id,
            "method": self.method,
            "path": self.path,
            "status": status,
            "latency_ms": latency_ms,
        }
        extra.update(self.extra_data)
        
        
        record = logger.makeRecord(
            logger.name,
            level,
            "",
            0,
            f"{self.method} {self.path} {status}",
            (),
            None
        )
        
        for key, value in extra.items():
            setattr(record, key, value)
        
        logger.handle(record)
