# CloudPulse AI — Complete System Guide for the Team

CloudPulse AI is an **AI-powered cloud monitoring, crash prediction, and auto-remediation platform**. In plain words, it acts like an automated operations engineer for your web services:

1. **Watches** live server health every few seconds (CPU, memory, traffic, latency, errors, restarts, and cloud spend).
2. **Predicts** load 15, 30, and 60 minutes ahead so you can catch slowdowns *before* customers experience downtime.
3. **Explains why** an issue is happening using **SHAP** and **LIME** translated into plain English.
4. **Drafts the fix** automatically via a **LangGraph AI Agent** (generating Kubernetes YAML or Terraform HCL) and can open a **GitHub draft Pull Request**.
5. **Verifies recovery** by comparing live readings before and after deployment, and lets you test a real outage and recovery on a live storefront (**CloudCart Store** on port `3011`).
6. **Answers questions** through an **AI Runbook Assistant** powered by hybrid document retrieval (**RAG**) and local **Ollama (`qwen2.5:0.5b`)**.

---

## 1. Complete Tech Stack (What Is Used & Where)

| Layer | Technologies & Exact Versions | Role in the Project | Source Location |
|---|---|---|---|
| **Frontend UI** | **Next.js `16.4.6`** (App Router), **React `19.3.1`**, **TypeScript `~5.6.3`**, **Recharts `^3.7.0`** | Interactive dashboard (`Live Health`, `Alerts`, `Auto-Fixes`, `Costs`, `Assistant`) with live charts and WebSocket updates | `frontend/` (`package.json`) |
| **Backend API & Workers** | **Python 3.11**, **FastAPI `0.115.0`**, **Uvicorn `0.30.0`**, **Pydantic `2.9.0`**, **asyncpg `0.29.0`**, **httpx `0.27.0`**, **websockets `13.0`** | REST endpoints, WebSocket streaming, async Redis worker, 30s monitor loop, database migrations | `backend/` (`requirements.txt`) |
| **Database & Queue** | **TimescaleDB `2.17.2` (PostgreSQL 16)**, **Redis `7`** | Hypertables & 1m/5m/1h rollups, relational state (`alerts`, `agent_runs`, `billing_hours`, `chat_turns`), Streams queue, Pub/Sub, 30s cache | `docker-compose.yml` & `backend/app/db/` |
| **Machine Learning & XAI** | **PyTorch `2.4.0`**, **Prophet `1.1.6`**, **cmdstanpy `1.2.5`**, **scikit-learn `1.5.2`**, **NumPy `1.26.4`**, **Pandas `2.2.3`**, **LIME `0.2.0.1`**, exact grouped **Shapley (SHAP)** | 15/30/60-min forecasting, Isolation Forest + Z-score + IQR anomaly detection, SHAP & LIME explanations | `ml/` (`requirements-inference.txt`) |
| **AI Remediation Agents** | **LangGraph `0.2.76`**, **LangChain Core `0.3.39`**, **Jinja2 `3.1.6`**, **PyYAML `6.0.2`**, **PyGithub `2.6.1`** | State-machine decision graph (`planner`, `executor`, `verifier`), HCL/YAML template rendering, GitHub draft PR automation | `agents/` (`requirements.txt`) |
| **RAG Search & LLM** | **ChromaDB `0.5.23`**, **sentence-transformers `3.4.1`** (`all-MiniLM-L6-v2` & `TinyBERT`), **rank-bm25 `0.2.2`**, **transformers `4.46.3`**, **Ollama (`qwen2.5:0.5b`)**, optional **OpenAI** | Hybrid dense + sparse runbook search, cross-encoder reranking, natural-language answers | `rag/` (`requirements.txt`) & `backend/app/language.py` |
| **Data Producers** | **Python stdlib** (`simulator/`), **SQLite** (checkout ledger), **boto3 `1.35.99`** (AWS collector) | Synthetic traffic/crash/billing simulators, live `CloudCart` storefront crash drill, real AWS CloudWatch & Cost Explorer ingestion | `simulator/`, `collector/` |
| **Container Runtime** | **Docker & Docker Compose** | Orchestrates all 13 services in isolated containers with healthchecks and named volumes | `docker-compose.yml` |

---

## 2. Running Services & Port Map

| Container Name | Service | Host Port / URL | What It Does |
|---|---|---|---|
| `cloudpulse-ai-frontend-1` | `frontend` | `http://localhost:3010` (`FRONTEND_PORT`) | Next.js operator dashboard (`Live Health`, `Alerts`, `Auto-Fixes`, `Costs`, `Assistant`) |
| `cloudpulse-ai-review-site-1` | `review-site` | `http://localhost:3011/` & `http://localhost:3011/review` | Live **CloudCart Store** e-commerce app & interactive crash-recovery drill (`--profile review`) |
| `cloudpulse-ai-backend-1` | `backend` | `http://localhost:8000` (`http://localhost:8000/docs`) | FastAPI REST API + WebSocket server (`/ws/metrics`, `/ws/alerts`) |
| `cloudpulse-ai-ml-service-1` | `ml-service` | `http://localhost:8001` (`http://localhost:8001/docs`) | CPU inference server for Prophet, PyTorch LSTM, Isolation Forest, SHAP, and LIME |
| `cloudpulse-ai-worker-1` | `worker` | Internal | Reads batches from Redis Stream, saves to TimescaleDB, publishes WebSocket updates |
| `cloudpulse-ai-monitor-1` | `monitor` | Internal | Scans every 30s for high load/restarts, opens alerts, triggers LangGraph fixes, auto-opens GitHub PRs, verifies rollouts |
| `cloudpulse-ai-rag-service-1` | `rag-service` | Internal (`:8003`) | Indexes `rag/data/` docs and serves hybrid Chroma + BM25 + TinyBERT search |
| `cloudpulse-ai-ollama-1` | `ollama` | Internal (`:11434`) | Local LLM server running `qwen2.5:0.5b` (`--profile language`) |
| `cloudpulse-ai-timescaledb-1` | `timescaledb` | Internal (`5432`, dev host `55432`) | PostgreSQL 16 + TimescaleDB storage |
| `cloudpulse-ai-redis-1` | `redis` | Internal (`6379`, dev host `56379`) | Message queue (`metrics` stream), live Pub/Sub channels, 30s forecast cache |
| `cloudpulse-ai-simulator-1` | `simulator` | Internal | Sends synthetic telemetry every 10s (`api-gateway / sim-01`) |
| `cloudpulse-ai-billing-1` | `billing` | Internal | Seeds 30 days of illustrative hourly charges (`billing-demo`) |
| `cloudpulse-ai-aws-collector-1` | `aws-collector` | Internal | Polls real AWS CloudWatch & Cost Explorer when AWS credentials are configured in `.env` |

---

## 3. End-to-End Architecture & Data Flow

```mermaid
flowchart LR
    SIM["Simulator / Demo Replay"] --> API["FastAPI Backend (:8000)"]
    AWS["AWS Real Collector (CloudWatch + CE)"] --> API
    REV["CloudCart Storefront (:3011)"] --> API
    BILL["Billing Simulator"] --> API

    API --> RS["Redis Stream: metrics"]
    RS --> W["Ingestion Worker"]
    W --> DB[("TimescaleDB (PostgreSQL 16)")]
    W --> PUB["Redis Pub/Sub"]
    PUB --> API
    API --> UI["Next.js Dashboard (:3010)"]

    MON["Monitor Loop (30s)"] --> DB
    MON --> ML["ML Inference Service (:8001)"]
    MON --> LG["LangGraph Remediation Agent"]
    API --> ML
    API --> LG
    LG --> DB
    LG --> GH["GitHub Draft PR (Optional)"]

    API --> RAG["RAG Service (Chroma + BM25 + TinyBERT)"]
    API --> LLM["Ollama qwen2.5:0.5b / OpenAI / Template"]
```

### How a Single Metric Travels Through the Codebase
1. **Collection**: A producer (`simulator/generator.py`, `collector/aws_collector.py`, or `simulator/review_site.py`) builds a JSON array of up to 256 readings and sends `POST http://backend:8000/api/v1/metrics`.
2. **Buffering (`metrics.py`)**: FastAPI validates timestamps, service names, and finite numeric values using Pydantic (`MetricBatch`), writes the batch to the Redis Stream `metrics` (`XADD`), and immediately responds `HTTP 202 Accepted`. Because it does not wait for disk SQL writes, traffic bursts never slow down ingestion.
3. **Durable Storage (`worker.py`)**: The background worker reads from consumer group `metric-writers` (`XREADGROUP`), reclaims stalled items after 30s (`XAUTOCLAIM`), inserts rows into the TimescaleDB `metrics` hypertable with `ON CONFLICT DO NOTHING` (so retries never create duplicates), and publishes the committed rows to Redis Pub/Sub channel `metrics:persisted`.
4. **Live Browser Rendering (`websocket.py` → `useMetrics.ts`)**: The FastAPI WebSocket `/ws/metrics` forwards `metrics:persisted` messages straight to every connected browser tab, so charts update in real time without polling.

---

## 4. How Frontend and Backend Connect

The Next.js frontend (`http://localhost:3010`) and FastAPI backend (`http://localhost:8000`) run on separate ports and connect via two mechanisms configured in `.env`:

1. **REST API (`NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`)**
   * All pages call `api()` in `frontend/src/lib/api.ts` using `fetch` with `cache: "no-store"` so users always see live database state.
   * FastAPI enables `CORSMiddleware` in `backend/app/main.py` for origins listed in `CORS_ORIGINS` (`http://localhost:3010`).
   * **Important**: `NEXT_PUBLIC_*` variables are compiled into the Next.js bundle at build time, so changing API/WS URLs requires `docker compose up --build -d frontend`.

2. **Real-Time WebSockets (`NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws`)**
   * **`/ws/metrics`** (`frontend/src/hooks/useMetrics.ts`): Subscribes *first*, then fetches recent raw history (`GET /metrics/{service}/history?bucket=raw`) so nothing is missed during connection setup. Reconnects automatically with exponential backoff (1s → 15s).
   * **`/ws/alerts`** (`TopNav.tsx` & `alerts/page.tsx`): Listens to Redis channel `alerts:updates` to refresh top-bar alert/fix badge counters and the Alerts page automatically.
   * `backend/app/api/websocket.py` validates the `Origin` header against `CORS_ORIGINS` before accepting any socket.

---

## 5. Detailed Walkthrough of Every Feature

### Feature 1: Live Business Health & System Signals (`/` — Live Health)
* **Files**: `frontend/src/app/page.tsx`, `frontend/src/hooks/useMetrics.ts`, `backend/app/api/routes/metrics.py`
* **What it shows**:
  * A plain-English **Health Verdict Banner** (`Healthy`, `Watch Closely`, or `Action Needed`) calculated from live CPU, RAM, error rate, latency, restarts, and open alerts.
  * A **Scan Now** button (`POST /api/v1/alerts/scan`) to run ML analysis on demand.
  * A **Source badge** (`Real AWS` vs `Demo Data`) read from `tags.source`.
  * **4 Live Charts**: Processor load (`cpu_utilization`), Working memory (`memory_usage`), Customer traffic (`request_rate`), and Inbound data flow (`network_in_bytes_per_second`), with a 90% red threshold marker on `%` bars.
  * **5 System Signals**: Response speed (`response_latency_ms`), Failed requests (`error_rate`), Restarts (`pod_restarts`), Disk activity (`disk_iops`), and Live connections (`active_connections`).

### Feature 2: 60-Minute Predictive ML & Anomaly Detection (`ml-service`)
* **Files**: `frontend/src/components/ForecastPanel.tsx`, `backend/app/api/routes/predictions.py`, `ml/features/engineering.py`, `ml/models/forecast.py`, `ml/models/anomaly.py`, `ml/inference/engine.py`
* **How forecasting works**:
  1. `load_history()` queries **completed UTC minutes** containing all 3 core signals (`cpu_utilization`, `memory_usage`, `request_rate`)—never partial current-minute buckets.
  2. `contiguous_tail()` discards older readings before any minute gap.
  3. **Prophet** (`10–59` consecutive minutes): Fits fast trend models per metric for immediate `+15`, `+30`, and `+60` minute predictions during warm-up.
  4. **PyTorch LSTM** (`60+` consecutive minutes): A 2-layer `128`-unit LSTM (`dropout=0.2`) uses 60-minute engineered feature windows (5m/15m/60m rolling averages, 1m change, acceleration, 60m/1440m/10080m lags, and 30m Z-scores) to predict scaled changes across all 3 horizons and 3 metrics.
  5. **Baseline comparison**: The UI lets you compare the primary LSTM forecast against **Prophet** and **Last reading** (persistence), and provides a **Refresh** button (`POST /api/v1/predictions/forecast`) to bypass the 30s Redis cache.
* **How anomaly detection works**:
  * Combines an **Isolation Forest** (`96` trees, `contamination=0.01`, trained on `[value, 5m_avg, 1m_change]`) with 30-minute **Z-score** (`> 3`) and **IQR fence** (`1.5 × IQR`).
  * `is_anomaly = forest_flag or (z_flag and outside_iqr)`.

### Feature 3: Alerts & Explainable AI (`/alerts`)
* **Files**: `frontend/src/app/alerts/page.tsx`, `backend/app/monitor.py`, `backend/app/api/routes/alerts.py`, `backend/app/alert_text.py`, `ml/inference/explain.py`
* **How alerts trigger**:
  * `monitor.py` wakes every 30 seconds, scans active services, and advances `analysis_cursors` so each minute is processed once.
  * **Warning (`MEDIUM`)**: Triggered when `is_anomaly` is true.
  * **High Priority (`HIGH`)**: Triggered when current or predicted `cpu_utilization` / `memory_usage` is `>= 90%`, or `pod_restarts` increases by `>= 2` over 6 consecutive 1-minute buckets.
  * **Lifecycle**: A `MEDIUM` alert upgrades to `ESCALATED` if a `HIGH` alert opens on the same metric, and automatically clears to `RESOLVED` when readings return to normal.
* **How Explainable AI works (`Explain Why`)**:
  * `GET /api/v1/alerts/{id}/explanation` sends the alert's **frozen historical window** to `ml-service POST /api/explain`.
  * **Exact Grouped Shapley Values (SHAP)**: Evaluates all $2^3 = 8$ subsets of `(cpu_utilization, memory_usage, request_rate)` against a preceding 60-minute median baseline to show exactly how many percentage points each signal raised or lowered the 30-minute forecast.
  * **Local LIME**: Generates `512` perturbations around `[metric, 5-minute mean, 1-minute change]` to show which local behavior looked unusual to the Isolation Forest (with $R^2$ local fit).
  * Results are cached in `alerts.explanation` so historical explanations stay immutable even after recovery.

### Feature 4: LangGraph Auto-Fixes, GitHub Draft PRs & Recovery Verification (`/runs`)
* **Files**: `agents/workflow.py`, `agents/targets.json`, `agents/templates/*.j2`, `agents/github_pr.py`, `backend/app/api/routes/agent_runs.py`, `frontend/src/app/runs/page.tsx`
* **How the AI Agent decides**:
  * On every active `HIGH` alert, `monitor.py` runs `workflow` across `AUTO_REMEDIATE_TARGETS` (`kubernetes,terraform`):
    * High CPU → **Kubernetes HPA** (`hpa.yaml`) + **Terraform ASG TargetTrackingScaling** (`scaling.tf`) targeting `65%` utilization.
    * High Memory → **Kubernetes memory patch** (`resources.patch.yaml`) / **Terraform EC2 override** (`instance_override.tf`) using `agents/targets.json`, or HPA fallback on unmapped Kubernetes services.
    * Repeated Restarts → **Kubernetes Deployment restart annotation** (`restart.patch.yaml`).
* **GitHub Draft PR Workflow**:
  * With `GITHUB_TOKEN`, `GITHUB_REPO_OWNER`, and `GITHUB_REPO_NAME` set in `.env`, `GET /api/v1/agents/config` reports `github_configured: true`.
  * If `GITHUB_AUTO_DRAFT=true`, `monitor.py` automatically publishes `LOCAL_REVIEW` runs using `SELECT ... FOR UPDATE` locking. Otherwise you click **Publish GitHub PR** in **Auto-Fixes**.
  * `github_pr.py` creates deterministic branch `cloudpulse/<run_id>`, commits the generated file, and opens a **draft PR** containing the plain-English reason, SHAP contributions, LIME weights, and rollback instructions.
* **Rollout & Verification**:
  * Clicking **Confirm Deployed Merge** verifies `pr.is_merged()` via GitHub before setting `deployed_at` (`AWAITING_METRICS`); local mode uses **Apply Fix Locally (Simulate Rollout)**.
  * Once enough post-rollout minutes arrive (1m for CPU/RAM, 6m for restarts), `verify_run()` re-runs ML predictions and marks the run **`Fixed & Verified`** (`VERIFIED`) only if `after < before`, no anomaly is active, and all forecasts stay `< 90%`.

### Feature 5: Cloud Spend & Waste Finder (`/costs`)
* **Files**: `backend/app/api/routes/costs.py`, `frontend/src/app/costs/page.tsx`, `simulator/billing.py`
* **Why it matters in plain English**: Companies often waste money leaving big cloud servers running all night or forgetting old hard drives attached after deleting a server. Sudden outbound network spikes can also signal a bug or attack.
* **How it works**:
  * Every hour (or day), billing records arrive at `POST /api/v1/costs/billing` and are saved in `billing_hours`. It supports both demo cloud prices (`m5.xlarge`, `t3.medium`, `gp3`, `transfer`) and real AWS USD costs from Cost Explorer.
  * **3 Cost-Saving Checks** (projected over a 730-hour month, and only suggested when full observation windows exist so active servers aren't flagged by mistake):
    1. **Idle Server**: If a server's peak CPU stayed below **5%** for a full **24 hours**, CloudPulse suggests *"Stop idle instance"* (saves 100% of its monthly cost).
    2. **Oversized Server**: If an `m5.xlarge` server's average peak CPU stayed below **20%** for **7 full days (168 hours)**, CloudPulse suggests *"Resize to t3.medium"*.
    3. **Unused Disk Volume**: If a `gp3` storage disk had **0 reads/writes** for **30 full days (720 hours)**, CloudPulse suggests *"Review unused volume"*.
  * **Transfer Spike Alert**: For every hour in the last 24 hours, SQL compares outbound transfer spend against the average of the previous **168 hours (7 days)**. If it jumped by more than **3×** AND increased by at least **$1.00**, it flags a **Transfer Spike**.

### Feature 6: Hybrid RAG Assistant + Local Ollama AI (`/assistant`)
* **Files**: `rag/server.py`, `rag/data/*`, `backend/app/api/routes/assistant.py`, `backend/app/language.py`, `frontend/src/app/assistant/page.tsx`
* **Why it matters in plain English**: Normal chatbots guess or hallucinate answers. Here, the AI is **grounded**—it must read your actual runbooks and live alert numbers before answering, and show its exact sources `[1]`, `[2]`.
* **Step-by-step flow when you ask a question (like *"Why did it crash?"* or *"What caused the spike?"*)**:
  1. **Search Runbooks (`rag-service`)**: All Markdown/text runbooks in `rag/data/` are split into 960-character chunks. When you ask a question, `rag-service` searches two ways at once:
     * **Meaning search (Dense Vectors)**: Uses `all-MiniLM-L6-v2` embeddings inside **ChromaDB** to find passages with similar meaning even if you make a typo (like `"crahsed"`).
     * **Exact keyword search (Sparse)**: Uses **BM25** to match exact error words like `CrashLoopBackOff` or `OOMKilled`.
     * Both lists are merged with **Reciprocal Rank Fusion** and re-scored by a **TinyBERT** reranker, keeping up to the top 3 matching passages (`relevance >= 0.10`).
  2. **Attach Live Incident Evidence (`assistant.py`)**: If you selected a service—or asked a crash/spike question—the backend fetches the **latest alert** from PostgreSQL, converts it into friendly English (`friendly_alert_text()`), adds the top **SHAP** cause and the current **Auto-Fix** status, and places it as source `[1]`.
  3. **Write a Simple Answer (`Ollama qwen2.5:0.5b`)**: `narrate()` sends your question and the numbered sources to local **Ollama (`qwen2.5:0.5b`)** (or OpenAI if configured, or a clean template fallback). It checks that any `[n]` citation in the reply actually exists, then saves the turn in `chat_turns` so your chat history and **Yes/No** feedback persist across refreshes.

### Feature 7: Live Storefront Crash Demo (`http://localhost:3011/` & `/review`)
* **Files**: `simulator/review_site.py`, `simulator/review_store.py`, `simulator/review_pages/`
* **Why it exists**: Charts alone can feel abstract. This feature proves CloudPulse AI on a **real running e-commerce website** (**CloudCart Store**) on a separate port (`3011`) so anyone watching can see the website actually go down (`HTTP 503`), see a customer order fail, approve the fix in CloudPulse (`3010`), and watch the storefront come back online (`HTTP 200`).

#### How Port `3011` (Storefront) Connects to Port `3010` (CloudPulse)
Inside the `review-site` container, there are **two separate processes**:
1. **Public Storefront Server (`review_site.py`)** on port `3011` (`http://localhost:3011/` for customers, `http://localhost:3011/review` for the drill controller).
2. **Checkout Worker Process (`review_store.py`)** running privately on `127.0.0.1:8081` with a real SQLite receipt database (`/data/receipts.sqlite`).

Here is what happens step-by-step when you run the crash demo:
1. **Normal Shopping (`HTTP 200`)**: Opening `http://localhost:3011/` checks `127.0.0.1:8081/`. Because the checkout worker is alive, the store shows **Online · HTTP 200** and clicking **Buy Now ($10.00)** writes a real order receipt to SQLite.
2. **Simulating a Crash (`Start crash demo`)**:
   * `review_site.py` sends 65 minutes of normal warm-up metrics to CloudPulse (`POST /api/v1/metrics`) so the ML model can run immediately.
   * It then **kills the real checkout worker process** (`stop_worker()`), so **`http://localhost:3011/` genuinely returns `HTTP 503 Service Unavailable`** (*"Checkout is temporarily down"*). A `$10.00` test order also fails with `HTTP 503`.
   * It attempts two restarts with `--startup-fault` which crash immediately, raising `pod_restarts = 2`.
3. **CloudPulse (`:3010`) Detects & Prepares the Fix**:
   * `review_site.py` sends the real `pod_restarts` count and `site_http_status` (`503`) to `http://backend:8000/api/v1/metrics` every 5 seconds.
   * CloudPulse saves these to TimescaleDB and broadcasts over WebSockets straight to `http://localhost:3010`.
   * `POST /api/v1/alerts/scan` opens a **`HIGH` priority restart alert** on `/alerts`, and LangGraph generates `restart.patch.yaml` on `/runs` (**Auto-Fixes**).
4. **Fixing on `:3010` Recovers `:3011`**:
   * While waiting in `Awaiting approval`, `review_site.py` polls `GET /api/v1/agents/runs/{id}` every 5 seconds.
   * As soon as you click **Apply Fix Locally (Simulate Rollout)** on **`http://localhost:3010/runs`** (or **Approve local restart** on `http://localhost:3011/review`), `review_site.py` sees `deployed_at` is set and launches a **brand-new healthy checkout worker** (new OS PID) without `--startup-fault`.
   * `http://localhost:3011/` auto-refreshes every 3 seconds and immediately flips back to **`HTTP 200 · Store Online`**. The retried `$10.00` test order succeeds once in SQLite.
5. **Verification**: After 6 complete minutes with zero new restarts and healthy CPU/RAM predictions, CloudPulse marks the fix **`Fixed & Verified`** (`VERIFIED`) and clears the alert.

### Feature 8: Real AWS CloudWatch & Cost Explorer Collector
* **Files**: `collector/aws_collector.py`, `collector/Dockerfile`, `collector/requirements.txt`
* **How it works**: In standby until you add `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` to `.env`. Once credentials are present, it uses `boto3` to discover running **EC2**, **ECS**, **ALB**, and **RDS** resources in your AWS region, backfills 65 minutes of CloudWatch data, converts CloudWatch units (e.g., `NetworkIn` bytes/min → bytes/sec, `RequestCount` → req/sec, `TargetResponseTime` sec → ms), optionally probes live HTTP URLs (`AWS_PROBE_URLS`), and syncs real daily USD spend per AWS service from **AWS Cost Explorer**.

---

## 6. How to Answer the Professor: "Where Is All This Data Coming From?"

Be 100% transparent about what is **real running software** vs. **demo/simulated inputs**:

1. **Every piece of infrastructure, AI, and database logic is real**:
   * FastAPI, Redis Streams/PubSub, TimescaleDB hypertables, WebSockets, PyTorch LSTM + Prophet inference, exact Shapley (SHAP) and LIME calculations, LangGraph patch generation, ChromaDB + BM25 + TinyBERT RAG search, Ollama `qwen2.5:0.5b`, GitHub PR creation, and the AWS `boto3` collector are all real production-style services executing live.
2. **On Port `3011` (Storefront Crash Demo)**:
   * The `HTTP 200 → 503 → 200` outage, the killed Python checkout worker process, the `pod_restarts` counter, the `site_http_status` HTTP probe, and the `$10.00` SQLite order receipts are **real OS processes and real HTTP requests**.
   * Only the 65-minute CPU/RAM/traffic warm-up curve is synthesized so the LSTM neural network can start forecasting immediately without waiting 60 real minutes in a classroom demo.
3. **On Port `3010` (Background Traffic & Billing)**:
   * By default (with no AWS keys), `simulator/generator.py` and `simulator/billing.py` generate realistic server waveforms and AWS-style hourly bills so the project can be demonstrated safely offline at **$0 cloud cost**.
   * Adding AWS keys to `.env` switches ingestion to real AWS CloudWatch & Cost Explorer data without changing a single line of dashboard, ML, or agent code.

---

## 7. Team Ownership Map (Who Explains What)

- **Frontend Lead (`frontend/`)**: Next.js App Router pages, `Recharts` live charts, `useMetrics` WebSocket client, alert/fix filter tabs, and action buttons (`Scan Now`, `Refresh`, `Explain Why`, `Apply Fix Locally`, `Publish GitHub PR`, `Ask Assistant`).
- **Backend & Storage Lead (`backend/`)**: FastAPI routes and `lifespan`, `asyncpg` + TimescaleDB migrations/rollups, Redis Streams worker (`XAUTOCLAIM` idempotency), 30s monitor loop, cost optimization SQL, and Ollama/OpenAI narration.
- **ML & XAI Lead (`ml/`)**: Feature engineering (`contiguous_tail`, lags, rolling averages), Prophet warm-up + PyTorch LSTM forecasting, Isolation Forest + Z-score + IQR anomaly detection, and exact Shapley (SHAP) + LIME explanations.
- **DevOps, Agents & RAG Lead (`agents/`, `rag/`, `collector/`, `simulator/`)**: LangGraph state machine, Jinja2 Kubernetes/Terraform templates, GitHub draft PR automation, hybrid Chroma + BM25 + TinyBERT RAG server, `CloudCart` crash storefront, and AWS `boto3` collector.

---

## 8. Quick Demo & Verification Commands

### 8-Step Presentation Flow (Port `3010` + Port `3011`)
1. **Start everything**: `docker compose up -d --wait` (already includes `language` + `review` profiles via `.env`).
2. **Traffic Spike + Terraform Auto-Fix Demo**:
   ```powershell
   .venv\Scripts\python.exe -m simulator.demo --scenario traffic_spike --target terraform --recover
   ```
   Show climbing metrics & 60m overload forecast on **`http://localhost:3010`**, SHAP/LIME breakdown on **Alerts**, generated Terraform `scaling.tf` & GitHub draft PR on **Auto-Fixes**, verified recovery (`Before → After`), and ask **`What caused the spike?`** in **Assistant**.
3. **Live Storefront Crash Demo**:
   Open **`http://localhost:3011/`** (tab 1) and **`http://localhost:3011/review`** (tab 2) alongside **`http://localhost:3010`** (tab 3). Start the crash demo → show **`HTTP 503`** outage → approve the fix in CloudPulse **Auto-Fixes** (`:3010/runs`) → watch **`http://localhost:3011/`** recover to **`HTTP 200`**.

### Automated Test Suites
```powershell
# Backend, DB, Redis, RAG, and E2E operations loop tests (29 passed)
docker compose run --rm stack-tests

# ML features, LSTM/Prophet, SHAP/LIME, and anomaly unit tests (6 passed)
docker run --rm -v "${PWD}/ml/tests:/workspace/ml/tests:ro" cloudpulse-ml:dev python -m unittest discover -s ml/tests -v

# AWS CloudWatch & Cost Explorer collector unit tests (3 passed)
docker compose run --rm --no-deps -v "${PWD}/tests:/app/tests:ro" aws-collector sh -c "pip install -q pytest && python -m pytest -q tests/unit/test_aws_collector.py"

# Frontend ESLint & TypeScript check
npm --prefix frontend run lint
```
