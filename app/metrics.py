from time import perf_counter

from prometheus_client import Counter, Histogram


requests = Counter("secureship_http_requests_total", "HTTP requests", ["method", "route", "status"])
duration = Histogram("secureship_http_request_duration_seconds", "HTTP request duration", ["method", "route"])


class MetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] == "/metrics":
            return await self.app(scope, receive, send)
        start = perf_counter()
        status = 500

        async def tracked_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        finally:
            matched_route = scope.get("route")
            route = matched_route.path if matched_route is not None else "unmatched"
            method = scope["method"] if scope["method"] in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"} else "OTHER"
            requests.labels(method, route, str(status)).inc()
            duration.labels(method, route).observe(perf_counter() - start)
