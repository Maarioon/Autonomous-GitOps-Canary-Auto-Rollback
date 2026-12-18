"""Webhook sink that records GitOps lifecycle events (sync, canary abort, revert)."""
import logging
from collections import deque
from datetime import datetime, timezone

from fastapi import FastAPI
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("GitOpsAuditReceiver")

app = FastAPI(title="CloudScale GitOps Audit Receiver")
audit_history: deque = deque(maxlen=1000)
total_events = 0


class GitOpsEvent(BaseModel):
    app: str = Field(..., max_length=128)
    event_type: str = Field(..., max_length=64)
    revision: str = Field("", max_length=64)
    message: str = Field("", max_length=1000)


@app.get("/")
async def home():
    return {
        "service": "CloudScale GitOps Audit Receiver",
        "status": "running",
        "total_events_logged": total_events,
        "recent_events": list(audit_history)[-10:],
    }


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/webhook/gitops-events", status_code=202)
async def receive(event: GitOpsEvent):
    global total_events
    record = {"timestamp": datetime.now(timezone.utc).isoformat(), **event.model_dump()}
    audit_history.append(record)
    total_events += 1
    logger.info("%s | %s | rev=%s | %s", event.app, event.event_type, event.revision, event.message)
    return {"accepted": True, "id": total_events}
