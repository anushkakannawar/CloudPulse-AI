# API reference

The backend serves JSON under `/api/v1`. The interactive reference includes request bodies, query limits, enum values and validation responses. [Backend OpenAPI](http://localhost:8000/docs) · [ML OpenAPI](http://localhost:8001/docs)

## Metrics and predictions

- `POST /metrics` accepts 1–256 observations under `metrics` and returns HTTP 202 with a Redis batch ID. Each observation has a timezone-aware `time`, `service`, `instance_id`, `metric_name`, finite numeric `value` and optional `tags`.
- `GET /metrics` lists sources observed in the last day. `GET /metrics/{service}` returns the most recent sample per instance and metric. Both latest and raw history support instance selection where applicable.
- `GET /metrics/{service}/history` supports `start`, `end`, `metric_name`, `limit` and `bucket=raw|1m|5m|1h`. Rolled-up buckets combine instances.
- `GET /predictions/{service}?instance_id=sim-01` returns a forecast cached for 30 seconds. `POST /predictions/forecast` accepts `{"service":"api-gateway","instance_id":"sim-01"}` and refreshes it. HTTP 409 indicates incomplete or stale data.
- The ML service on port 8001 serves `POST /api/predict`, `POST /api/anomaly`, `POST /api/explain` and `GET /api/evaluation`. Inputs use minute-ending timestamps and minute-average CPU, memory and request rate.

## Costs, alerts and proposals

- `POST /costs/billing` accepts a `charges` array of up to 4,000 resource-hours. `GET /costs/summary` returns category totals by day, total spend, potential monthly savings, recommendations and recent transfer spikes.
- `GET /costs/recommendations` ranks opportunities by estimated savings. `POST /costs/recommendations/{id}/apply` records a review request for an active opportunity.
- `GET /alerts` lists the newest 100 alerts. `POST /alerts/scan` runs the monitor for a `service` and `instance_id` and returns recent alerts for that source. `PUT /alerts/{id}/acknowledge` acknowledges an open alert. `GET /alerts/{id}/explanation` returns its evidence.
- `POST /agents/trigger` accepts `{"alert_id":"<uuid>","target":"kubernetes"}`. The target may also be `terraform`. Repeating an alert/target pair returns its existing run.
- `GET /agents/runs` lists the newest 100 proposals. `GET /agents/runs/{id}` includes the generated file, action, state, rollback and any verification evidence.
- `POST /agents/runs/{id}/publish` opens or retrieves the draft PR. `POST /agents/runs/{id}/deployment` records rollout time. Local and published runs distinguish simulated and confirmed deployments. `POST /agents/runs/{id}/verify` checks subsequent observations. HTTP 409 indicates a pending prerequisite such as an unmerged PR or insufficient new samples.

## Assistant and live updates

- `POST /rag/chat` accepts `question` and optional `session_id`, `request_id` and `service`. Reuse a request UUID when retrying the same turn. Responses include the answer, numbered sources with excerpts and offsets, retrieval score, generator, session and turn IDs.
- `GET /rag/chat/{session}/history` returns up to 100 turns in chronological order. `POST /rag/messages/{id}/feedback` accepts `{"rating":"positive"}` or `negative`. `POST /rag/index` refreshes the corpus.
- `WS /ws/metrics` streams persisted batches. `WS /ws/alerts` announces changes so the client can reload the list. These socket paths and `GET /health` are rooted at the host, outside the API prefix.
