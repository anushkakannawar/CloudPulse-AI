# CloudPulse AI

**CloudPulse AI** is an AI-powered cloud monitoring, overload forecasting, explainable alerting, and autonomous remediation platform. It helps engineers and business owners answer three questions during an incident: **Which service is under pressure? What evidence explains it? Did the fix actually restore healthy metrics after rollout?**

[Complete Team Guide](docs/COMPLETE_PROJECT_GUIDE.md) · [Implementation Plan](IMPLEMENTATION_PLAN.md) · [Architecture](docs/architecture.md) · [API Reference](docs/api-reference.md) · [Recorded Demo](docs/demo.webm)

---

## Core Capabilities

- **Live Health Dashboard (`http://localhost:3010`)**: Streams real-time server metrics (CPU, RAM, traffic, network, latency, error rate, disk IOPS, connections, and restarts) over WebSockets with instant **Scan Now** health checks and a `90%` alert threshold indicator.
- **60-Minute Predictive ML (`ml-service :8001`)**: Forecasts CPU, memory, and request rate **+15, +30, and +60 minutes ahead** using **Prophet** during warm-up (10–59 consecutive minutes) and a trained **PyTorch LSTM** (`60+` minutes), alongside **Isolation Forest + Z-score + IQR** anomaly detection.
- **Explainable AI (`Alerts`)**: Explains every forecast alert with **exact grouped Shapley values (SHAP)**, **local LIME weights**, and plain-English takeaways so operators see *why* load is projected to spike before approving changes.
- **Autonomous Remediation & GitHub Draft PRs (`Auto-Fixes`)**: A **LangGraph** workflow drafts **Kubernetes YAML** (`hpa.yaml`, `resources.patch.yaml`, `restart.patch.yaml`) and **Terraform HCL** (`scaling.tf`, `instance_override.tf`) fixes, optionally opens **GitHub draft PRs** with full SHAP/LIME evidence, and verifies post-rollout recovery (`Before → After`).
- **Cloud Spend & Waste Finder (`Costs`)**: Analyzes compute, storage, and transfer spend over 30 days, flags `3×` outbound transfer spikes, and identifies idle servers, oversized instances, and unused storage volumes.
- **Hybrid RAG Incident Assistant (`Assistant`)**: Combines **ChromaDB** (`all-MiniLM-L6-v2`) semantic search, **BM25** keyword search, **Reciprocal Rank Fusion**, and **TinyBERT** reranking with live alert/SHAP context and local **Ollama (`qwen2.5:0.5b`)** (or optional OpenAI) to answer incident questions with cited sources.
- **Live Storefront Crash & Recovery Demo (`http://localhost:3011/`)**: Runs **CloudCart Store** with a real checkout worker process (`HTTP 200` ↔ `HTTP 503`) and SQLite order ledger; approving the restart fix in CloudPulse (`:3010/runs`) recovers the crashed storefront automatically.
- **Real AWS Collector (`collector/aws_collector.py`)**: Optional `boto3` service that discovers running EC2, ECS, ALB, and RDS resources, ingests CloudWatch metrics, probes live HTTP URLs, and syncs real daily AWS Cost Explorer spend.

---

## Tech Stack

- **Frontend**: Next.js 16, React 19, TypeScript, Recharts
- **Backend & Workers**: Python 3.11, FastAPI, Uvicorn, Pydantic, `asyncpg`, `httpx`, WebSockets
- **Database & Queue**: TimescaleDB (PostgreSQL 16 hypertables + `1m`/`5m`/`1h` continuous aggregates), Redis 7 (Streams + Pub/Sub + cache)
- **ML & XAI**: PyTorch (2-layer LSTM), Prophet, scikit-learn (Isolation Forest), LIME, exact Shapley (SHAP)
- **Agents & RAG**: LangGraph, Jinja2, PyYAML, PyGithub, ChromaDB, `sentence-transformers` (`all-MiniLM-L6-v2` + `TinyBERT`), `rank-bm25`, Ollama (`qwen2.5:0.5b`)
- **Cloud & Containers**: Docker, Docker Compose, GitHub Actions, `boto3`

---

## Getting Started

Use Docker with Compose v2.17+ and Linux containers. The first build downloads CPU PyTorch and pinned retrieval weights, trains the demo forecast models, and builds the dashboard. Python 3.11 is needed if running host replay scripts.

```powershell
Copy-Item .env.example .env
docker compose up --build -d --wait
```

*(In bash/macOS/Linux, use `cp .env.example .env`.)*

If you enable local Ollama (`COMPOSE_PROFILES=language,review` in `.env.example`), pull the model once after starting:

```powershell
docker compose exec ollama ollama pull qwen2.5:0.5b
```

### Live URLs
- **CloudPulse Dashboard**: [http://localhost:3010](http://localhost:3010)
- **CloudCart Storefront & Crash Demo**: [http://localhost:3011/](http://localhost:3011/) and [http://localhost:3011/review](http://localhost:3011/review)
- **Backend & ML OpenAPI Docs**: [http://localhost:8000/docs](http://localhost:8000/docs) and [http://localhost:8001/docs](http://localhost:8001/docs)

---

## Running Demonstrations

### 1. Traffic Spike → Terraform Autoscaling → Verification
```powershell
python -m simulator.demo --scenario traffic_spike --target terraform --recover
```
1. Open **Live Health** (`http://localhost:3010`) to watch metrics and the 60-minute overload forecast.
2. Open **Alerts** and click **Explain Why** to inspect SHAP and LIME contributions.
3. Open **Auto-Fixes** to inspect the generated Terraform `scaling.tf`, GitHub draft PR (if configured), and verified **Before → After** recovery.
4. Open **Assistant** and ask `"What caused the spike?"` for a cited explanation.

### 2. Live Storefront Crash & Recovery (`:3011` ↔ `:3010`)
1. Open `http://localhost:3011/` (**CloudCart Store**) and place a test `$10.00` order (`HTTP 200`).
2. Open `http://localhost:3011/review` and click **Start crash demo** (`HTTP 503` outage).
3. Approve the restart fix in CloudPulse **Auto-Fixes** (`http://localhost:3010/runs`) or on `:3011/review` and watch `http://localhost:3011/` recover to `HTTP 200`.

### 3. Cost Anomaly Replay
```powershell
python -m simulator.demo --scenario cost_anomaly
```

---

## Optional Integrations (`.env`)

- **GitHub Draft PRs**: Set `GITHUB_TOKEN` (Fine-grained PAT with **Contents** and **Pull requests** write access), `GITHUB_REPO_OWNER`, `GITHUB_REPO_NAME`, and `GITHUB_AUTO_DRAFT=true`, then run `docker compose up -d backend worker monitor`.
- **Hosted LLM (OpenAI)**: Set `OPENAI_API_KEY` and `OPENAI_MODEL` (otherwise uses local Ollama if `OLLAMA_BASE_URL` is set, or deterministic plain-English templates).
- **Real AWS Data**: Set `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_REGION`, then stop the synthetic simulators with `docker compose stop simulator billing`.

If Docker cannot download retrieval weights during build, prefetch them on the host first:

```sh
python rag/fetch_models.py --output rag/model-cache
docker compose up --build -d --wait
```

---

## Testing

```powershell
# Full backend, TimescaleDB, Redis, RAG, and E2E operations loop tests
docker compose run --rm stack-tests

# ML features, Prophet/LSTM, SHAP/LIME, and anomaly unit tests
docker run --rm -v "${PWD}/ml/tests:/workspace/ml/tests:ro" cloudpulse-ml:dev python -m unittest discover -s ml/tests -v

# Real AWS collector unit tests
docker compose run --rm --no-deps -v "${PWD}/tests:/app/tests:ro" aws-collector sh -c "pip install -q pytest && python -m pytest -q tests/unit/test_aws_collector.py"

# Frontend ESLint
npm --prefix frontend run lint
```

---

## Evaluation & Scope

Training uses nine days of seeded simulator output. On 12 forecast origins from the following day, persistence had the lowest mean absolute error for eight of nine metric/horizon combinations, while Prophet led for 60-minute memory. The assistant ships with representative runbooks and attaches live alert snapshots. By default, telemetry, billing, and local recovery drills are simulated at zero cloud cost unless external AWS/GitHub credentials are configured. [Model evaluation](ml/artifacts/evaluation.json)

---

## Project Structure

- `frontend/` — Next.js 16 dashboard (`Live Health`, `Alerts`, `Auto-Fixes`, `Costs`, `Assistant`)
- `backend/app/` — FastAPI routes, Redis Stream worker, 30s monitor, alert prose, LLM adapter, and SQL migrations
- `ml/` — Feature engineering, Prophet + PyTorch LSTM training/inference, Isolation Forest anomaly detection, and SHAP/LIME explainers
- `agents/` — LangGraph workflow, service target inventory, Kubernetes/Terraform Jinja2 templates, and GitHub draft PR adapter
- `rag/` — Runbook corpus (`rag/data/`), Chroma + BM25 + TinyBERT retrieval service, and model downloader
- `collector/` — Real AWS CloudWatch & Cost Explorer collector (`boto3`)
- `simulator/` — Continuous telemetry generator, 30-day billing simulator, CLI incident replays, and `CloudCart` crash storefront
- `tests/` — Unit, integration, and end-to-end test suites

[Complete Team Guide](docs/COMPLETE_PROJECT_GUIDE.md) · [Architecture](docs/architecture.md) · [API Reference](docs/api-reference.md) · [User Guide](docs/user-guide.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)
