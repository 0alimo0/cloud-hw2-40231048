"""Optional Redis backend and Prometheus metrics for the lab queue."""

import os
from time import perf_counter

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from .queue import clean_name
from .server import QueueUnavailable, serve


QUEUE_KEY = "lab:queue"
BUCKETS = (0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1, 3)


class QueueMetrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        labels = ("method", "route", "status")
        self.requests = Counter(
            "http_requests_total", "HTTP requests", labels, registry=self.registry
        )
        self.errors = Counter(
            "http_request_errors_total", "HTTP responses with an error status",
            labels, registry=self.registry,
        )
        self.latency = Histogram(
            "http_request_duration_seconds", "HTTP processing time",
            labels, buckets=BUCKETS, registry=self.registry,
        )
        self.db_latency = Histogram(
            "queue_redis_operation_duration_seconds", "Redis command time from the app",
            ("command", "result"), buckets=BUCKETS, registry=self.registry,
        )
        self.length = Gauge(
            "queue_length", "Length of the shared queue", registry=self.registry
        )

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        labels = (method, route, str(status))
        self.requests.labels(*labels).inc()
        self.latency.labels(*labels).observe(seconds)
        if status >= 400:
            self.errors.labels(*labels).inc()


class RedisQueue:
    def __init__(self, client: Redis, metrics: QueueMetrics) -> None:
        self.client = client
        self.metrics = metrics

    def execute(self, command: str, *args: str):
        started = perf_counter()
        result = "ok"
        try:
            return self.client.execute_command(command, QUEUE_KEY, *args)
        except RedisError as error:
            result = "error"
            raise QueueUnavailable from error
        finally:
            self.metrics.db_latency.labels(command, result).observe(perf_counter() - started)

    def join(self, name: str) -> int:
        return int(self.execute("RPUSH", clean_name(name)))

    def take(self) -> str:
        name = self.execute("LPOP")
        if name is None:
            raise LookupError("empty")
        return name

    def render_metrics(self) -> tuple[bytes, str]:
        try:
            self.metrics.length.set(int(self.execute("LLEN")))
        except QueueUnavailable:
            self.metrics.length.set(float("nan"))
        return generate_latest(self.metrics.registry), CONTENT_TYPE_LATEST


def main() -> None:
    client = Redis.from_url(
        os.environ["REDIS_URL"],
        decode_responses=True,
        socket_timeout=1,
        socket_connect_timeout=1,
        retry=Retry(NoBackoff(), 0),
    )
    metrics = QueueMetrics()
    backend = RedisQueue(client, metrics)
    serve(
        "0.0.0.0", int(os.environ.get("PORT", "8000")), "/data",
        backend=backend, observe=metrics.observe, render_metrics=backend.render_metrics,
    )


if __name__ == "__main__":
    main()
