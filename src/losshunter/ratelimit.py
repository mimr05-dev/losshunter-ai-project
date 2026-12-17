import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from losshunter.config import settings

WINDOW_SECONDS = 60


class SlidingWindowLimiter:
    """Counts requests per key in the last minute, in memory.

    One API process keeps its own counters. With several workers behind a load
    balancer, each worker enforces the limit separately.
    """

    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()
        self.calls = 0

    def allow(self, key: str, limit: int) -> tuple[bool, int]:
        # Returns whether the request is allowed and how many seconds to wait if not
        now = time.monotonic()
        with self.lock:
            bucket = self.hits[key]
            while bucket and now - bucket[0] > WINDOW_SECONDS:
                bucket.popleft()
            self.calls += 1
            if self.calls % 1000 == 0:
                self._prune(now)
            if len(bucket) >= limit:
                return False, int(WINDOW_SECONDS - (now - bucket[0])) + 1
            bucket.append(now)
            return True, 0

    def _prune(self, now: float) -> None:
        empty = [key for key, bucket in self.hits.items() if not bucket or now - bucket[-1] > WINDOW_SECONDS]
        for key in empty:
            del self.hits[key]

    def reset(self) -> None:
        with self.lock:
            self.hits.clear()


limiter = SlidingWindowLimiter()

LIMITS = {
    "default": lambda: settings.rate_limit_default,
    "auth": lambda: settings.rate_limit_auth,
    "chat": lambda: settings.rate_limit_chat,
    "upload": lambda: settings.rate_limit_upload,
}


def client_ip(request: Request) -> str:
    # The browser's address forwarded by the Nuxt server, or the direct caller's address
    forwarded = request.headers.get("x-forwarded-for", "") if settings.trust_forwarded_for else ""
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str = "default"):
    # FastAPI dependency that returns 429 when a client sends too many requests
    def dependency(request: Request) -> None:
        limit = LIMITS[bucket]()
        allowed, retry_after = limiter.allow(f"{bucket}:{client_ip(request)}", limit)
        if not allowed:
            raise HTTPException(status_code=429, detail="Too many requests. Slow down and try again.",
                                headers={"Retry-After": str(retry_after)})
    return dependency
