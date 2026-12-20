# Scalability plan and evidence

## Current implementation

The repository currently ships a single-host Compose topology: one Nginx container, one FastAPI container, one PostgreSQL container, and one Redis container. The API is private behind Nginx; PostgreSQL and Redis are single instances. Redis backs rate limiting only. There is no CDN, distributed response cache, job queue, autoscaler, WebSocket feature, Prometheus server, Grafana dashboard, or configured backup/failover service. These are known capacity and availability limits, not hidden assumptions.

The API now exports per-process request totals, in-flight request count, and latency histograms at `/metrics`, grouped by registered route template, method, and status. `/api/v1/health/live` checks only process responsiveness; `/api/v1/health/ready` checks PostgreSQL and configured Redis. These metrics do not measure CPU, memory, SQL latency/throughput, cache hit rate, or queue health. Scrape `/metrics` only over the private API network; Nginx intentionally does not proxy it.

The included `load-tests/k6-local-smoke.js` is deliberately restricted to HTTP loopback targets and at most five virtual users for 30 seconds. It is a functional smoke test, not a capacity, stress, soak, failover, or 200,000-user test. It should not be pointed at public or third-party hosts.

## Provisional workload model (assumptions, not measured capacity)

Use this explicit starting workload when planning an authorized staging test. Replace the activity ratio and request mix with production-like, privacy-safe traffic observations before making a capacity claim.

| Metric | Provisional target | Assumption / acceptance |
| --- | ---: | --- |
| Connected browser users | 200,000 | Mostly static/browser connections; this is not 200,000 API requests per second or 200,000 app-to-database connections. |
| Active API users | 10,000 (5%) | Activity model for initial sizing only. |
| HTTP request rate | 1,000 RPS sustained | One dynamic API request per active user every 10 seconds. |
| HTTP request rate | 3,000 RPS burst | 3× sustained rate for a five-minute burst. |
| Requests per minute | 60,000 sustained; 180,000 burst | RPS × 60; static files should be served at the edge/CDN in the production design. |
| Database transactions | 1,000 TPS sustained; 3,000 TPS burst | Conservative one-transaction-per-API-request planning assumption; validate the real transaction/query mix in staging. |
| Background jobs | 100 jobs/s sustained; 300 jobs/s burst | Provisional queue acceptance target, not supported by the current synchronous email implementation. Require backlog drain within five minutes after the burst. |
| WebSockets | 0 | No WebSocket feature is present; do not provision one without a product requirement. |
| API latency / errors | P95 ≤ 500 ms, P99 ≤ 1 s, errors < 1% at sustained load | Peak-load acceptance should be P95 ≤ 1 s, P99 ≤ 2 s, errors < 1%; report every stage and do not hide overload responses. |
| Availability / recovery | 99.9% monthly, RTO ≤ 4 h, RPO ≤ 15 min | Objectives only; the current single-host topology and unverified backups do not meet or prove them. |

This is a testable workload hypothesis, not a forecast or benchmark result. If the true API request frequency is `f` per active user per second and active fraction is `a`, expected average API RPS is `200,000 × a × f`; measure read/write ratios and SQL statements per request before sizing database capacity.

## Controlled validation gates

Run the full progression only against an isolated staging deployment that the organization owns and has explicitly authorized for load testing. Before each run, set quotas and cost limits, verify monitoring and rollback, and agree on abort thresholds with the infrastructure owner. Increase load progressively through 1k, 5k, 10k, 25k, 50k, 100k, 150k, and 200k virtual users; include ramp, spike, endurance/soak, and recovery/failover runs. Stop a stage on sustained error growth, resource saturation, database connection exhaustion, or breached latency thresholds. A five-user local smoke result must never be reported as evidence for any of these stages.

Capture workload shape, successful RPS, achieved concurrent users, P50/P95/P99, error percentage (including 429/503), app CPU/memory, database active/idle connections and transaction/query latency, Redis health, queue depth/age, and total test duration/cost. Repeat after each bottleneck fix. No high-volume load run or 200k-user claim is included in this repository change.

## Required production architecture work

1. Select the cloud/provider and managed services; terminate TLS at a redundant L7 load balancer and serve versioned static assets through a CDN.
2. Deploy at least two stateless API instances across failure domains. Keep database migrations in a single controlled release job rather than racing them across replicas. Use rolling deployments, readiness gates, resource limits, and autoscaling based on request rate/latency and CPU/memory.
3. Use managed PostgreSQL with explicit connection budgeting (or a pooler), backups/PITR, tested restore, and read replicas only after read workload evidence supports them. The current per-process default is 5 pooled + 5 overflow connections; sum `replicas × workers × 10` plus other clients against the database connection limit before rollout.
4. Decide whether email/reporting work requires a durable queue. If introduced, define job idempotency, retries, dead-letter handling, user-visible status, and worker/backlog autoscaling before moving work out of request handlers.
5. Add authenticated/private Prometheus scraping, dashboards and alerts for host, database, Redis, and queue metrics; add structured centralized logs and trace correlation. Current metrics cover only HTTP requests.
6. Exercise the acceptance gates above in staging and publish the measured report, cost, limitations, and recovery evidence before declaring a supported capacity.