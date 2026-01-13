
import re
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, field_validator, Field


class WebhookMessage(BaseModel):
    
    message_id: str = Field(..., min_length=1)
    from_: str = Field(..., alias="from")
    to: str
    ts: str
    text: Optional[str] = Field(None, max_length=4096)
    
    @field_validator("from_", "to", mode="before")
    @classmethod
    def validate_e164(cls, v: str, info) -> str:
      
        if not v:
            raise ValueError(f"{info.field_name} must not be empty")
        # E.164: starts with +, followed by digits only
        if not re.match(r'^\+\d+$', v):
            raise ValueError(f"{info.field_name} must be in E.164 format (start with +, followed by digits)")
        return v
    
    @field_validator("ts")
    @classmethod
    def validate_timestamp(cls, v: str) -> str:
    
        if not v.endswith("Z"):
            raise ValueError("ts must be ISO-8601 UTC with Z suffix")
        try:
            datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("ts must be a valid ISO-8601 timestamp")
        return v
    
    class Config:
        populate_by_name = True


class WebhookResponse(BaseModel):
    status: str = "ok"


class ErrorResponse(BaseModel):
    
    detail: str


class MessageItem(BaseModel):

    message_id: str
    from_: str = Field(..., alias="from", serialization_alias="from")
    to: str
    ts: str
    text: Optional[str] = None
    
    class Config:
        populate_by_name = True


class MessagesResponse(BaseModel):
    data: List[MessageItem]
    total: int
    limit: int
    offset: int


class SenderCount(BaseModel):
    from_: str = Field(..., alias="from", serialization_alias="from")
    count: int
    
    class Config:
        populate_by_name = True


class StatsResponse(BaseModel):

    total_messages: int
    senders_count: int
    messages_per_sender: List[SenderCount]
    first_message_ts: Optional[str] = None
    last_message_ts: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
