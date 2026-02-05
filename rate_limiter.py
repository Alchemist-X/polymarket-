"""Adaptive rate limiter with automatic throttle detection for Polymarket search API."""

import logging
import time
from dataclasses import dataclass, field
from typing import Dict, Optional

logger = logging.getLogger(__name__)


@dataclass
class AdaptiveRateLimiter:
    """
    Dynamic rate limiter that adjusts request frequency based on API responses.
    
    Configured for Polymarket search endpoint (350 req/10s = 35 req/s max).
    We start conservatively and adjust based on responses.
    
    - Automatically backs off when throttled (429/503)
    - Gradually speeds up after consecutive successes
    - Respects Retry-After headers when provided
    """

    current_delay: float = 0.3
    min_delay: float = 0.1
    max_delay: float = 30.0
    backoff_factor: float = 2.0
    recovery_factor: float = 0.95
    success_threshold: int = 20

    _consecutive_success: int = field(default=0, init=False)
    _last_request_time: float = field(default=0, init=False)
    _total_requests: int = field(default=0, init=False)
    _throttle_count: int = field(default=0, init=False)
    _start_time: float = field(default=0, init=False)

    def __post_init__(self):
        self._start_time = time.time()

    def wait(self) -> None:
        """Wait before making a request."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.current_delay:
            sleep_time = self.current_delay - elapsed
            time.sleep(sleep_time)
        self._last_request_time = time.time()
        self._total_requests += 1

    def on_success(self) -> None:
        """Call this after a successful request."""
        self._consecutive_success += 1

        if self._consecutive_success >= self.success_threshold:
            new_delay = max(self.min_delay, self.current_delay * self.recovery_factor)
            if new_delay < self.current_delay:
                logger.debug(f"Speeding up: {self.current_delay:.3f}s -> {new_delay:.3f}s")
                self.current_delay = new_delay
            self._consecutive_success = 0

    def on_throttle(self, retry_after: Optional[int] = None) -> None:
        """Call this when a throttle response (429/503) is received."""
        self._consecutive_success = 0
        self._throttle_count += 1

        if retry_after:
            self.current_delay = min(self.max_delay, retry_after + 1)
        else:
            self.current_delay = min(
                self.max_delay, self.current_delay * self.backoff_factor
            )

        logger.warning(
            f"Throttled! Slowing to: {self.current_delay:.2f}s "
            f"(total throttles: {self._throttle_count})"
        )

    def stats(self) -> Dict:
        """Return current statistics."""
        elapsed = time.time() - self._start_time
        rate = self._total_requests / elapsed if elapsed > 0 else 0
        return {
            "total_requests": self._total_requests,
            "throttle_count": self._throttle_count,
            "current_delay": round(self.current_delay, 3),
            "consecutive_successes": self._consecutive_success,
            "elapsed_seconds": round(elapsed, 1),
            "requests_per_second": round(rate, 2),
        }
