"""Retry with exponential backoff for API calls."""

import asyncio
import time
from typing import Callable, TypeVar, Optional, Any

import structlog

logger = structlog.get_logger(__name__)

T = TypeVar("T")


async def retry_with_backoff(
    func: Callable,
    *args,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    retryable_exceptions: tuple = (Exception,),
    **kwargs,
) -> Any:
    """
    Execute an async function with retry and exponential backoff.
    
    Args:
        func: Async function to execute
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay between retries (seconds)
        max_delay: Maximum delay between retries (seconds)
        retryable_exceptions: Tuple of exceptions to retry on
        
    Returns:
        Result of the function
        
    Raises:
        Last exception if all retries fail
    """
    last_exception = None

    for attempt in range(max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except retryable_exceptions as e:
            last_exception = e

            if attempt == max_retries:
                logger.error(
                    "retry_exhausted",
                    attempts=max_retries + 1,
                    error=str(e),
                )
                raise

            # Calculate delay with exponential backoff + jitter
            delay = min(base_delay * (2 ** attempt), max_delay)
            # Add jitter (±25%)
            jitter = delay * 0.25 * (2 * (hash(str(e)) % 100) / 100 - 1)
            actual_delay = max(0.1, delay + jitter)

            logger.warning(
                "retry_attempt",
                attempt=attempt + 1,
                max_retries=max_retries,
                delay=round(actual_delay, 2),
                error=str(e)[:200],
            )

            await asyncio.sleep(actual_delay)

    raise last_exception  # Should never reach here


def sync_retry_with_backoff(
    func: Callable,
    *args,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    retryable_exceptions: tuple = (Exception,),
    **kwargs,
) -> Any:
    """Synchronous version of retry_with_backoff."""
    last_exception = None

    for attempt in range(max_retries + 1):
        try:
            return func(*args, **kwargs)
        except retryable_exceptions as e:
            last_exception = e

            if attempt == max_retries:
                raise

            delay = min(base_delay * (2 ** attempt), max_delay)
            time.sleep(delay)

    raise last_exception
