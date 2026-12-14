# Operator guide

## Show a website going offline and recovering

Start the local stack with the optional classroom store. Use the default local review setting, `GITHUB_AUTO_DRAFT=false`.

```sh
docker compose --profile review up --build -d --wait
```

1. Open the [live incident review](http://localhost:3011/review). The embedded storefront should show **HTTP 200**. Open the [storefront](http://localhost:3011/) separately if you want to show the visitor's view on another screen.
2. Click **Start crash demo**. The demo stops its own checkout process and injects a startup fault on retry. The storefront and a $10 test checkout return **HTTP 503**. CloudPulse receives the observed restart count and HTTP probes. The simulator supplies the CPU, memory and traffic history so the forecast can start immediately.
3. When **Awaiting approval** appears, read the explanation and expand the generated Kubernetes patch. Click **Approve local restart**. The demo supervisor starts a replacement checkout process with the startup fault cleared. Watch the storefront return **HTTP 200**. The timeline records both worker IDs. The outage duration includes the time spent waiting for approval.
4. Under **Checkout evidence**, compare the $10 order with the receipt for the same order ID. The test client retries, and the local SQLite ledger records each order ID once. **$0.00 unfulfilled** describes this test order. The drill has no payment processor or real sales data.
5. Keep the page open or come back after at least six complete post-rollout minutes. **Verified** means CloudPulse found zero recent restarts and healthy CPU and memory predictions. If the laptop sleeps, the forecast needs ten consecutive minutes of fresh readings after the gap. The receipt and timeline survive a container restart. If verification was pending, the controller resumes monitoring the same checkout. Starting another drill replaces the displayed timeline. CloudPulse retains its alert and agent run under the displayed service name.

The generated Kubernetes patch is available for inspection. The approved action in this demonstration restarts only the child process in the classroom store container. The main CloudPulse dashboard stays available. To change the classroom store's port, set `REVIEW_SITE_PORT` before starting Compose.

## Replay an incident

Start the stack from the repository root. Defaults and optional model setup are in the [README](../README.md). These commands use Python's standard library and send data to the local API.

```sh
python -m simulator.demo --scenario traffic_spike --recover
python -m simulator.demo --scenario pod_crash_loop --recover
python -m simulator.demo --scenario cost_anomaly
```

The traffic and restart replays backfill 65 minutes, wait for storage, scan the source and return a proposal. Each service has a distinct name. With `--recover`, the script records a simulated rollout and submits subsequent normal minutes as they complete. The traffic verifier typically needs several minutes. Restart verification needs six complete post-rollout counter buckets. Each run prints its actual outcome. The billing replay adds a service with a 75 GiB transfer charge in its most recently completed hour. Adding billing replays increases the dashboard totals.

For a continuous stream, edit `SIMULATOR_SCENARIO` in `.env` and run `docker compose up -d simulator billing`. Available modes include normal, traffic_spike, resource_exhaustion, disk_exhaustion, cost_anomaly and pod_crash_loop. Set `SIMULATOR_INTERVAL_SECONDS` between 1 and 30. A single batch can be inspected with `python simulator/generator.py --scenario traffic_spike --count 1 --stdout`.

## Investigate and review

1. Under **Metrics**, select the service and instance. The history controls set the chart window. The forecast table compares the current observation and the next three horizons. A 409 warm-up message clears once enough contiguous observations arrive.
2. Under **Alerts**, find the service name. Each card describes what happened and gives the readings from the time of the alert. **Explain alert** explains a restart count or compares a forecast with the estimate using typical recent readings. Expand **See the AI calculations (SHAP and LIME)** for the individual contributions and unusual-pattern weights. **Mark as seen** records that someone has looked at the alert and keeps it open for investigation.
3. Under **Reviews**, expand the generated file. High CPU can produce a Kubernetes HPA or an AWS target-tracking policy. A Kubernetes restart proposal changes the pod-template annotation for a particular alert. The sample service inventory supplies a named container and reviewed memory settings for a Deployment patch, or a Terraform resource address and memory-oriented EC2 instance type. Unmapped memory targets use an HPA on Kubernetes and require investigation on Terraform. [Example target inventory](../agents/targets.json)
4. For real repositories, inspect the target mapping first. Deployment patches belong in the deployment's existing strategic-merge overlay. An HPA needs a matching Deployment and resource requests. An autoscaling policy needs an existing ASG name. The EC2 override belongs in the same module as the existing resource. Check replacement or downtime in the Terraform plan. Preview the draft, review, merge and deploy through your normal process. The local demo can record a simulated rollout directly.
5. Record the rollout and inspect **Before**, **After** and the verification mode. The monitor retries while new data arrives. CPU and memory verification require a lower reading, no anomaly and forecasts below the 90% threshold. Restart verification also requires zero recent restarts and healthy CPU and memory predictions.

## Explore billing and runbooks

**Costs** groups daily compute, storage and transfer charges. A recommendation requires 24 complete hours below 5% peak CPU, seven days of mean hourly peak CPU below 20% for the larger SKU, or 30 days without volume I/O. Requesting a review records the request. The transfer anomaly compares a complete hour with the previous seven days and requires both a threefold increase and at least one extra dollar.

In **Assistant**, ask “What should I check when Kubernetes reports CrashLoopBackOff?” Expand **Sources** to inspect the cited excerpt and path. Providing a service name adds its latest alert to the available evidence. The browser remembers its session ID and the API retains the last 100 turns for history retrieval. The Yes/No controls record feedback. To index your own runbooks, add UTF-8 Markdown, plain text, log, YAML or JSON documents under `rag/data/` and call `POST /api/v1/rag/index`. With a hosted language model configured, excerpts are sent to that provider.

## Run the checks

From a running local stack with automatic PR publication disabled, run the backend, database, Redis and end-to-end tests with this command. The end-to-end test uses a fake GitHub repository for draft creation and merge status. Metrics, billing, storage, model inference and document retrieval use local services.

```sh
docker compose run --rm stack-tests
```

Run the packaged ML suite in POSIX shells or PowerShell from the repo root:

```sh
docker run --rm -v "${PWD}/ml/tests:/workspace/ml/tests:ro" cloudpulse-ml:dev python -m unittest discover -s ml/tests -v
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run build
```

For host development use Python 3.11, Node 20.19 or later and the development Compose override to expose Redis and TimescaleDB. Run `python -m pip install -r backend/requirements.txt pytest pytest-asyncio` and `python -m pytest tests/unit`. To train the ML models independently, install CPU PyTorch and `ml/requirements-inference.txt`, then run `python -m ml.training.train --output ml/artifacts`.

## Troubleshooting

- If charts stay empty, check `docker compose logs --tail 50 simulator worker backend` and confirm the dashboard's origin matches `CORS_ORIGINS`.
- If the forecast is waiting, select a source receiving fresh data. A gap restarts the warm-up. The traffic replay supplies a contiguous history.
- If verification is waiting, keep the source sending normal counter and utilization samples after the recorded rollout time.
- If the assistant reports an unavailable index, inspect `docker compose logs rag-service`. If language generation times out on a small host, the default template mode keeps retrieval and cited responses available.

[Watch the recorded local loop](demo.webm)
