"""In-memory Server-Sent Events (SSE) bus for real-time call status streaming.

The dashboard connects to /api/events and receives JSON events as they happen:
- call_initiated, call_ringing, call_answered, call_completed, etc.
- conversation_turn (parent spoke / agent responded)
- stats_updated
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import AsyncGenerator

import structlog

logger = structlog.get_logger(__name__)

# All connected SSE clients
_subscribers: list[asyncio.Queue] = []


async def publish(event_type: str, data: dict) -> None:
    """Broadcast an event to all connected SSE clients."""
    payload = {
        "type": event_type,
        "data": data,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    message = json.dumps(payload)
    dead = []
    for q in _subscribers:
        try:
            q.put_nowait(message)
        except asyncio.QueueFull:
            dead.append(q)
    for q in dead:
        _subscribers.remove(q)
    logger.info("event_published", event_type=event_type, subscribers=len(_subscribers))


def subscribe() -> asyncio.Queue:
    """Create a new subscription queue (max 50 buffered messages)."""
    q: asyncio.Queue = asyncio.Queue(maxsize=50)
    _subscribers.append(q)
    logger.info("sse_subscriber_added", total=len(_subscribers))
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    """Remove a subscription queue."""
    if q in _subscribers:
        _subscribers.remove(q)
        logger.info("sse_subscriber_removed", total=len(_subscribers))


async def event_stream(q: asyncio.Queue) -> AsyncGenerator[str, None]:
    """Yield SSE-formatted messages from a subscription queue."""
    try:
        # Send initial keepalive
        yield f"data: {json.dumps({'type': 'connected', 'timestamp': datetime.now(timezone.utc).isoformat()})}\n\n"
        while True:
            try:
                message = await asyncio.wait_for(q.get(), timeout=30)
                yield f"data: {message}\n\n"
            except asyncio.TimeoutError:
                # Send keepalive comment to prevent connection timeout
                yield ": keepalive\n\n"
    except asyncio.CancelledError:
        pass
    finally:
        unsubscribe(q)
