# Monitoring

- Liveness: `GET /api/v1/health/live`
- Readiness: `GET /api/v1/health/ready`
- Prometheus-compatible metrics: `GET /metrics` (production requires a bearer `METRICS_TOKEN`; this route is intentionally private and not exposed through the Compose Nginx proxy).

Health endpoints intentionally omit secrets and internal connection details. `/api/v1/health/ready` actively checks PostgreSQL and Redis, requires a fresh Redis heartbeat from the separate polling worker in production, and reports database-backed dead-letter counts. The worker refreshes its heartbeat every poll with a 30-second expiry; configure the worker with the same `REDIS_URL` as the API. Alert on repeated readiness failures, HTTP 5xx growth, worker restarts/dead-letter growth, failed backups, disk exhaustion, and audit-chain verification failures. No external monitoring provider, alert destination, or production endpoint is configured or verified in this repository.
