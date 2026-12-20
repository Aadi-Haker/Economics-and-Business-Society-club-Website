import json
import logging
import threading
import time
from uuid import uuid4
from collections import defaultdict

from fastapi import Request
from fastapi.routing import APIRoute


HISTOGRAM_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
HTTP_LOGGER = logging.getLogger("ccrc.http")
HTTP_LOGGER.setLevel(logging.INFO)
HTTP_LOGGER.propagate = False
if not HTTP_LOGGER.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    HTTP_LOGGER.addHandler(handler)


class RequestMetrics:
    def __init__(self):
        self._lock = threading.Lock()
        self._in_flight = 0
        self._requests = defaultdict(int)
        self._duration_buckets = defaultdict(lambda: [0] * len(HISTOGRAM_BUCKETS))
        self._duration_sums = defaultdict(float)

    def begin(self):
        with self._lock:
            self._in_flight += 1

    def finish(self, method: str, route: str, status: int, duration_seconds: float):
        method = method.upper() if method.upper() in HTTP_METHODS else "OTHER"
        route = route or "__unmatched__"
        status = status if 100 <= status <= 599 else 500
        duration_seconds = max(float(duration_seconds), 0.0)
        labels = (method, route, str(status))
        with self._lock:
            self._in_flight = max(self._in_flight - 1, 0)
            self._requests[labels] += 1
            for index, boundary in enumerate(HISTOGRAM_BUCKETS):
                if duration_seconds <= boundary:
                    self._duration_buckets[labels][index] += 1
                    break
            self._duration_sums[labels] += duration_seconds

    @staticmethod
    def _escape_label(value: str) -> str:
        return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')

    def render(self) -> str:
        with self._lock:
            in_flight = self._in_flight
            requests = sorted(self._requests.items())
            histogram_buckets = {labels: tuple(counts) for labels, counts in self._duration_buckets.items()}
            histogram_sums = dict(self._duration_sums)

        lines = [
            "# HELP ccrc_http_requests_in_flight Current HTTP requests being handled by this process.",
            "# TYPE ccrc_http_requests_in_flight gauge",
            f"ccrc_http_requests_in_flight {in_flight}",
            "# HELP ccrc_http_requests_total Total HTTP requests, grouped by method, route template, and status.",
            "# TYPE ccrc_http_requests_total counter",
        ]
        for labels, count in requests:
            method, route, status = (self._escape_label(value) for value in labels)
            lines.append(
                f'ccrc_http_requests_total{{method="{method}",route="{route}",status="{status}"}} {count}'
            )

        lines.extend([
            "# HELP ccrc_http_request_duration_seconds HTTP request duration, grouped by method, route template, and status.",
            "# TYPE ccrc_http_request_duration_seconds histogram",
        ])
        for labels, request_count in requests:
            method, route, status = (self._escape_label(value) for value in labels)
            label_prefix = f'method="{method}",route="{route}",status="{status}"'
            buckets = histogram_buckets[labels]
            cumulative = 0
            for index, boundary in enumerate(HISTOGRAM_BUCKETS):
                cumulative += buckets[index]
                lines.append(
                    f'ccrc_http_request_duration_seconds_bucket{{{label_prefix},le="{boundary:g}"}} {cumulative}'
                )
            count = request_count
            lines.append(f'ccrc_http_request_duration_seconds_bucket{{{label_prefix},le="+Inf"}} {count}')
            lines.append(
                f'ccrc_http_request_duration_seconds_sum{{{label_prefix}}} {histogram_sums[labels]:.6f}'
            )
            lines.append(f'ccrc_http_request_duration_seconds_count{{{label_prefix}}} {count}')
        return "\n".join(lines) + "\n"


class MetricsRoute(APIRoute):
    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def route_with_metrics(request: Request):
            request.scope.setdefault("state", {})["metric_route"] = self.path
            return await original_handler(request)

        return route_with_metrics


class RequestMetricsMiddleware:
    def __init__(self, app, metrics: RequestMetrics):
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") == "/metrics":
            await self.app(scope, receive, send)
            return

        state = scope.setdefault("state", {})
        method = scope.get("method", "OTHER")
        request_id = uuid4().hex
        state["request_id"] = request_id
        status = 500
        started_at = time.perf_counter()
        self.metrics.begin()

        async def capture_status(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message.get("status", 500))
                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != b"x-request-id"
                ]
                headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            route = state.get("metric_route", "__unmatched__")
            duration_seconds = time.perf_counter() - started_at
            self.metrics.finish(method, route, status, duration_seconds)
            HTTP_LOGGER.info(json.dumps({
                "timestamp": time.time(),
                "request_id": request_id,
                "method": method,
                "route": route,
                "status": status,
                "duration_ms": round(duration_seconds * 1000, 3),
            }, separators=(",", ":")))