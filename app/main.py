"""NEC AI Attendance Calling Agent — FastAPI Application.

Main entry point. Initializes the database, mounts routes,
and serves the dashboard.
"""

# Force UTF-8 on Windows to handle Telugu/Unicode text in logs and responses
import sys, io
if sys.platform == "win32":
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
        else:
            setattr(sys, stream_name, io.TextIOWrapper(
                stream.buffer, encoding="utf-8", errors="replace",
                write_through=True,
            ))

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.routes import router
from app.utils import setup_logging
from app.auto_retry import start_auto_retry

# Configure logging
setup_logging()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    logger.info("application_starting")
    init_db()
    logger.info(
        "application_started",
        database=settings.database_url.split("/")[-1],
        public_url=settings.public_base_url,
    )
    retry_task = start_auto_retry()
    yield
    retry_task.cancel()
    logger.info("application_shutting_down")


app = FastAPI(
    title="NEC AI Attendance Calling Agent",
    description="Automated AI-powered attendance calling system for Narasaraopet Engineering College",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global exception handler for 500 errors
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    import traceback, sys
    try:
        tb = traceback.format_exc()
        sys.stderr.write(f"\n=== UNHANDLED EXCEPTION ===\nPath: {request.url.path}\nError: {exc}\nTraceback:\n{tb}\n=== END ===\n")
        sys.stderr.flush()
    except Exception:
        pass
    try:
        logger.error("unhandled_exception", path=str(request.url.path), error=str(exc)[:200])
    except Exception:
        pass
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(f"Internal Server Error: {str(exc)[:200]}", status_code=500)


# API routes
app.include_router(router, prefix="/api")



