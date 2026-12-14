# CloudPulse AI

CloudPulse helps an infrastructure engineer answer three questions during an incident. Which resource is under pressure? What evidence supports changing it? Did the measurements improve after rollout?

The local stack streams simulated telemetry into TimescaleDB, forecasts CPU, memory and request rate, explains alerts, and prepares infrastructure changes for review. The same dashboard exposes estimated billing waste and answers runbook questions with source excerpts. All seven implementation phases have a local demonstration. [Implementation plan](IMPLEMENTATION_PLAN.md) · [Recorded walkthrough](docs/demo.webm)

## Getting started

Use Docker with Compose v2.17 or later and Linux containers. The first build downloads CPU PyTorch and two pinned retrieval models, trains the forecast model and builds the dashboard. It needs network access and several GB of disk space. Python 3.11 is needed for the host replay commands.

```sh
cp .env.example .env
docker compose up --build -d --wait
```

In PowerShell use `Copy-Item .env.example .env` on a fresh checkout. Open the [dashboard](http://localhost:3000) and [interactive API](http://localhost:8000/docs). To use port 3010, set both `FRONTEND_PORT=3010` and `CORS_ORIGINS=http://localhost:3010` in `.env`. When changing the API port, also change the public HTTP and WebSocket URLs and rebuild the frontend. Compose binds the public ports to loopback. This demo has no user accounts or access controls.

The first metric batch appears within a sampling interval. Billing seeds 30 days of example charges. A new source needs 10 consecutive complete minutes for Prophet and 60 for the LSTM. Run a traffic replay to supply a full history immediately.

```sh
python -m simulator.demo --scenario traffic_spike --recover
```

Open **Alerts** to inspect the CPU alert and **Reviews** to see the proposed Kubernetes change. The replay records a simulated rollout, supplies new normal readings in real time and verifies the result. Each invocation uses a fresh service name unless you pass `--service`. Stop the stack with `docker compose down`. Named volumes retain the database, queued samples and knowledge index.

If the Docker build cannot download retrieval weights, prefetch them on the host and retry. The image build checks the pinned weight digests before using the cache.

```sh
python rag/fetch_models.py --output rag/model-cache
docker compose up --build -d --wait
```

## What runs locally

- **Metrics** shows live samples, historical charts and 15-, 30- and 60-minute forecasts with LSTM, Prophet and persistence comparisons.
- **Costs** shows spend by day and category, transfer spikes and ranked idle, right-sizing and unused-volume reviews. The default 30-day ledger totals $380.88 and yields three recommendations worth an estimated $290.10 per month at illustrative rates.
- **Alerts** retains the triggering observations. Forecast alerts show grouped SHAP contributions, local LIME weights and a plain-language explanation. Repeated pod restarts show the observed counter change.
- **Reviews** displays LangGraph proposals, generated HCL or Kubernetes YAML, rollback instructions, publication status and measurements before and after rollout.
- **Assistant** retrieves runbook, incident and cloud-document excerpts with hybrid search and reranking. Conversations, source excerpts, service context and answer feedback are available from the dashboard.

## Optional integrations

For a classroom demonstration, add the review profile to start a separate local storefront. Its review page shows the HTTP outage, CloudPulse's restart proposal and the receipt for a retried test order. [Run the live crash demo](docs/user-guide.md#show-a-website-going-offline-and-recovering)

The default configuration uses evidence templates for prose. To run the supported local language model, set `COMPOSE_PROFILES=language`, `OLLAMA_BASE_URL=http://ollama:11434` and `OLLAMA_MODEL=qwen2.5:0.5b` in `.env`, then run:

```sh
docker compose up -d ollama
docker compose exec ollama ollama pull qwen2.5:0.5b
docker compose up -d backend worker monitor
```

Alternatively, setting `OPENAI_API_KEY` selects the hosted provider and sends the relevant evidence there. `OPENAI_MODEL` selects the model. Answers fall back to cited extracts if generation fails or produces missing or out-of-range citation numbers.

To publish a draft PR from **Reviews**, configure `GITHUB_TOKEN`, `GITHUB_REPO_OWNER` and `GITHUB_REPO_NAME` for the destination repository. The token needs contents and pull-request write access. `GITHUB_AUTO_DRAFT=true` enables automatic draft publication for active high-severity proposals. Recreate the backend and monitor after changing these settings. A human merges, deploys and records the rollout. A published run checks the GitHub merge before accepting the deployment record. Local reviews support an explicitly labelled simulated rollout.

## Evaluation and scope

Training uses nine days of seeded simulator output. On 12 forecast origins from the following day, persistence had the lowest mean absolute error for eight of nine metric/horizon combinations. Prophet led for 60-minute memory. The assistant ships with representative documents. Its retrieval score ranks evidence and has no calibration as an answer-correctness probability. Cloud billing, infrastructure and recovery in the walkthrough are simulated. [Model evaluation](ml/artifacts/evaluation.json)

## Project structure

- `backend/app/` contains the FastAPI routes, ingestion worker, monitor and database migrations.
- `simulator/` contains the telemetry generator, hourly ledger and reproducible incident replays.
- `ml/` contains feature engineering, model training, evaluation, inference and explanations.
- `agents/` contains the LangGraph workflow, service inventory, IaC templates and GitHub adapter.
- `rag/` contains the starter corpus, indexer, retrieval service and model downloader.
- `frontend/` contains the Next.js dashboard. `tests/` contains the backend, integration and operations-loop suites.

[Architecture](docs/architecture.md) · [API reference](docs/api-reference.md) · [User guide and test commands](docs/user-guide.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
