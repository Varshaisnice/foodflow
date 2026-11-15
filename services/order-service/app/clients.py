"""Synchronous REST clients with timeouts and a simple circuit breaker.

If a downstream service keeps failing, its breaker opens and calls fail fast
for CIRCUIT_RESET_SECONDS instead of piling up slow requests (fault isolation).
"""
import logging
import threading
import time

import httpx

from app.core.config import settings

log = logging.getLogger("order.clients")


class ServiceUnavailable(Exception):
    pass


class CircuitBreaker:
    CLOSED, OPEN, HALF_OPEN = "CLOSED", "OPEN", "HALF_OPEN"

    def __init__(self, name: str, failure_threshold: int, reset_seconds: int):
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_seconds = reset_seconds
        self.state = self.CLOSED
        self.failures = 0
        self.opened_at = 0.0
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            if self.state == self.OPEN:
                if time.monotonic() - self.opened_at >= self.reset_seconds:
                    self.state = self.HALF_OPEN  # let one trial request through
                    return True
                return False
            return True

    def record_success(self) -> None:
        with self._lock:
            self.failures = 0
            self.state = self.CLOSED

    def record_failure(self) -> None:
        with self._lock:
            self.failures += 1
            if self.state == self.HALF_OPEN or self.failures >= self.failure_threshold:
                if self.state != self.OPEN:
                    log.warning("Circuit for %s OPEN after %s failures", self.name, self.failures)
                self.state = self.OPEN
                self.opened_at = time.monotonic()


class ServiceClient:
    def __init__(self, name: str, base_url: str):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.breaker = CircuitBreaker(name, settings.CIRCUIT_FAILURE_THRESHOLD, settings.CIRCUIT_RESET_SECONDS)
        self._client = httpx.Client(
            timeout=settings.HTTP_TIMEOUT_SECONDS,
            headers={"X-Internal-Key": settings.INTERNAL_API_KEY},
        )

    def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        if not self.breaker.allow():
            raise ServiceUnavailable(f"{self.name} is temporarily unavailable (circuit open)")
        try:
            resp = self._client.request(method, f"{self.base_url}{path}", **kwargs)
        except httpx.HTTPError as exc:
            self.breaker.record_failure()
            log.warning("%s %s %s failed: %s", self.name, method, path, exc)
            raise ServiceUnavailable(f"{self.name} did not respond") from exc
        if resp.status_code >= 500:
            self.breaker.record_failure()
            raise ServiceUnavailable(f"{self.name} returned {resp.status_code}")
        self.breaker.record_success()
        return resp

    def get(self, path: str, **kw) -> httpx.Response:
        return self.request("GET", path, **kw)

    def post(self, path: str, **kw) -> httpx.Response:
        return self.request("POST", path, **kw)


restaurant_client = ServiceClient("restaurant-service", settings.RESTAURANT_SERVICE_URL)
inventory_client = ServiceClient("inventory-service", settings.INVENTORY_SERVICE_URL)
payment_client = ServiceClient("payment-service", settings.PAYMENT_SERVICE_URL)


def breaker_states() -> dict:
    return {c.name: c.breaker.state for c in (restaurant_client, inventory_client, payment_client)}
