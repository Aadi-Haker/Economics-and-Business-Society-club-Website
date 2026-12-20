import json
import logging
import os
import subprocess
import sys
from io import StringIO
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.observability import MetricsRoute, RequestMetrics, RequestMetricsMiddleware


def test_request_metrics_collect_counters_and_histogram_buckets():
    metrics = RequestMetrics()

    metrics.begin()
    metrics.finish("GET", "/api/v1/events", 200, 0.01)
    metrics.begin()
    metrics.finish("GET", "/api/v1/events", 503, 1.2)

    output = metrics.render()

    assert 'ccrc_http_requests_total{method="GET",route="/api/v1/events",status="200"} 1' in output
    assert 'ccrc_http_requests_total{method="GET",route="/api/v1/events",status="503"} 1' in output
    assert 'ccrc_http_request_duration_seconds_bucket{method="GET",route="/api/v1/events",status="200",le="0.025"} 1' in output
    assert 'ccrc_http_request_duration_seconds_count{method="GET",route="/api/v1/events",status="503"} 1' in output
    assert "ccrc_http_requests_in_flight 0" in output


def test_request_metrics_use_route_templates_not_client_supplied_path_values():
    metrics = RequestMetrics()
    app = FastAPI()
    app.router.route_class = MetricsRoute
    app.add_middleware(RequestMetricsMiddleware, metrics=metrics)

    @app.get("/items/{item_id}")
    def get_item(item_id: int):
        return {"item_id": item_id}

    client = TestClient(app)
    assert client.get("/items/123").status_code == 200
    assert client.get("/items/456").status_code == 200

    output = metrics.render()
    assert 'ccrc_http_requests_total{method="GET",route="/items/{item_id}",status="200"} 2' in output
    assert "/items/123" not in output
    assert "/items/456" not in output


def test_request_logs_are_structured_and_response_has_request_id():
    app = FastAPI()
    app.router.route_class = MetricsRoute
    app.add_middleware(RequestMetricsMiddleware, metrics=RequestMetrics())

    @app.get("/items/{item_id}")
    def get_item(item_id: int):
        return {"item_id": item_id}

    log_output = StringIO()
    handler = logging.StreamHandler(log_output)
    logger = logging.getLogger("ccrc.http")
    logger.addHandler(handler)
    try:
        response = TestClient(app).get("/items/123?token=private-value")
    finally:
        logger.removeHandler(handler)
        handler.close()

    record = json.loads(log_output.getvalue())
    assert response.status_code == 200
    assert response.headers["x-request-id"] == record["request_id"]
    assert len(record["request_id"]) == 32
    assert record["route"] == "/items/{item_id}"
    assert record["status"] == 200
    assert "private-value" not in log_output.getvalue()


def test_postgresql_connection_pool_settings_are_configurable_and_bounded():
    environment = os.environ.copy()
    environment.update(
        DATABASE_URL="postgresql+psycopg://user:password@database:5432/ccrc_ebs",
        DB_POOL_SIZE="7",
        DB_MAX_OVERFLOW="3",
        DB_POOL_TIMEOUT_SECONDS="12",
    )
    command = (
        "from backend.app.database import engine; "
        "print(engine.pool.size(), engine.pool._max_overflow, engine.pool._timeout)"
    )
    result = subprocess.run(
        [sys.executable, "-c", command],
        cwd=Path(__file__).resolve().parents[2],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "7 3 12"

    environment["DB_POOL_SIZE"] = "0"
    invalid = subprocess.run(
        [sys.executable, "-c", "import backend.app.database"],
        cwd=Path(__file__).resolve().parents[2],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert invalid.returncode != 0
    assert "DB_POOL_SIZE must be an integer between 1 and 100" in invalid.stderr