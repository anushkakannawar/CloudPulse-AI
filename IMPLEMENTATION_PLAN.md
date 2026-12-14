# CloudPulse AI — Implementation Plan

> **One-line pitch:** CloudPulse AI is an AI-powered DevOps platform that predicts cloud failures, optimizes infrastructure costs, explains its decisions, and autonomously fixes issues.

---

## Table of Contents

The seven phases below describe the original design. The working implementation runs all phases locally via Docker Compose—including a live crash-recovery storefront (`CloudCart Store` on `:3011`), local Ollama LLM (`qwen2.5:0.5b`), GitHub draft PR automation, and an optional real AWS CloudWatch & Cost Explorer collector (`collector/aws_collector.py`). [Complete team guide](docs/COMPLETE_PROJECT_GUIDE.md) · [Running architecture](docs/architecture.md) · [API reference](docs/api-reference.md) · [Operator guide](docs/user-guide.md)

1. [High-Level Architecture](#1-high-level-architecture)
2. [Detailed System Architecture](#2-detailed-system-architecture)
3. [User Flow Diagram](#3-user-flow-diagram)
4. [Technology Stack](#4-technology-stack)
5. [Project Workflow & Phased Plan](#5-project-workflow--phased-plan)
6. [Module Breakdown](#6-module-breakdown)
7. [Data Flow & Pipeline](#7-data-flow--pipeline)
8. [API Design](#8-api-design)
9. [Database Schema](#9-database-schema)
10. [Deployment Architecture](#10-deployment-architecture)
11. [Risk & Mitigation](#11-risk--mitigation)
12. [Timeline](#12-timeline)

---

## 1. High-Level Architecture

```mermaid
graph TB
    subgraph Cloud["☁️ Cloud Providers"]
        AWS["AWS"]
        Azure["Azure"]
    end

    subgraph Monitoring["📡 Monitoring Layer"]
        MC["Metrics Collector"]
        LC["Log Collector"]
        BC["Billing Collector"]
    end

    subgraph Core["🧠 CloudPulse AI Core"]
        PML["Predictive ML Engine"]
        CO["Cost Optimization Engine"]
        AD["Anomaly Detection"]
        XAI["Explainable AI Module"]
    end

    subgraph Agents["🤖 AI Agent Layer"]
        LG["LangGraph Orchestrator"]
        TF["Terraform Generator"]
        K8S["Kubernetes Generator"]
        GH["GitHub PR Creator"]
    end

    subgraph RAG["📚 RAG Assistant"]
        VDB["Vector Database"]
        DOC["Doc Indexer"]
        CHAT["Chat Interface"]
    end

    subgraph UI["🖥️ Dashboard"]
        DASH["Real-time Dashboard"]
        ALERT["Alert Manager"]
        HIST["Incident History"]
    end

    Cloud --> Monitoring
    Monitoring --> Core
    Core --> Agents
    Core --> RAG
    Core --> UI
    Agents --> GH
    GH --> Cloud
    RAG --> CHAT
```

---

## 2. Detailed System Architecture

```mermaid
graph TB
    subgraph Ingestion["🔌 Data Ingestion Layer"]
        CW["CloudWatch / Azure Monitor API"]
        PROM["Prometheus Exporter"]
        FLUENTD["Fluentd / Logstash"]
        BILLING["Cost Explorer API"]
    end

    subgraph MsgBus["📬 Message Bus"]
        KAFKA["Apache Kafka / Redis Streams"]
    end

    subgraph Storage["💾 Storage Layer"]
        TSDB["TimescaleDB (Time-Series)"]
        PG["PostgreSQL (Relational)"]
        S3["S3 / Blob Storage (Raw Logs)"]
        CHROMA["ChromaDB (Vector Store)"]
    end

    subgraph MLPipeline["🔬 ML Pipeline"]
        FE["Feature Engineering"]
        TRAIN["Model Training (LSTM / Prophet)"]
        INFER["Inference Engine"]
        DRIFT["Model Drift Detector"]
    end

    subgraph AICore["🧠 AI Core"]
        ANOMALY["Anomaly Detector (Isolation Forest)"]
        COST["Cost Analyzer"]
        EXPLAIN["SHAP / LIME Explainer"]
        DECIDE["Decision Engine"]
    end

    subgraph AgentLayer["🤖 LangGraph Agent"]
        PLAN["Planner Agent"]
        EXEC["Executor Agent"]
        VERIFY["Verifier Agent"]
        TFGEN["Terraform Code Generator"]
        K8SGEN["K8s Manifest Generator"]
        PRBOT["PR Bot"]
    end

    subgraph RAGLayer["📚 RAG Pipeline"]
        EMBED["Embedding Model (sentence-transformers)"]
        RETRIEVE["Retriever (Hybrid Search)"]
        RERANK["Re-ranker (Cross-encoder)"]
        GEN["Generator (LLM)"]
    end

    subgraph Frontend["🖥️ Frontend"]
        NEXT["Next.js Dashboard"]
        WS["WebSocket Server"]
        CHARTS["Real-time Charts (Recharts)"]
    end

    subgraph CICD["⚙️ CI/CD & Infra"]
        DOCKER["Docker"]
        GHA["GitHub Actions"]
        TF_REAL["Terraform State"]
    end

    CW --> KAFKA
    PROM --> KAFKA
    FLUENTD --> KAFKA
    BILLING --> KAFKA

    KAFKA --> TSDB
    KAFKA --> PG
    KAFKA --> S3

    TSDB --> FE
    FE --> TRAIN
    TRAIN --> INFER
    INFER --> DRIFT

    INFER --> ANOMALY
    INFER --> COST
    ANOMALY --> EXPLAIN
    COST --> EXPLAIN
    EXPLAIN --> DECIDE

    DECIDE --> PLAN
    PLAN --> EXEC
    EXEC --> TFGEN
    EXEC --> K8SGEN
    TFGEN --> PRBOT
    K8SGEN --> PRBOT
    PRBOT --> VERIFY

    S3 --> EMBED
    EMBED --> CHROMA
    CHROMA --> RETRIEVE
    RETRIEVE --> RERANK
    RERANK --> GEN

    DECIDE --> WS
    WS --> NEXT
    NEXT --> CHARTS
    GEN --> NEXT
```

---

## 3. User Flow Diagram

### 3.1 Primary Autonomous Loop

```mermaid
flowchart TD
    A["🔍 OBSERVE\nCollect metrics, logs, billing"] --> B["📊 PREDICT\nML forecasts resource usage"]
    B --> C{"⚠️ Anomaly\nDetected?"}
    C -- No --> A
    C -- Yes --> D["🧠 EXPLAIN\nGenerate human-readable reasoning"]
    D --> E["🤔 DECIDE\nDetermine remediation action"]
    E --> F{"🛡️ Auto-fix\nEnabled?"}
    F -- Yes --> G["⚙️ ACT\nGenerate Terraform/K8s changes"]
    F -- No --> H["📧 NOTIFY\nSend alert + recommendation"]
    G --> I["📝 Create GitHub PR"]
    I --> J["👨‍💻 Engineer Reviews & Approves"]
    J --> K["🚀 Deploy Changes"]
    K --> L["✅ VERIFY\nPost-deployment health check"]
    L --> M{"System\nHealthy?"}
    M -- Yes --> A
    M -- No --> N["🔄 ROLLBACK\nRevert changes + alert team"]
    N --> A
    H --> O["👨‍💻 Engineer takes\nmanual action"]
    O --> A

    style A fill:#1a1a2e,stroke:#e94560,color:#fff
    style B fill:#1a1a2e,stroke:#0f3460,color:#fff
    style D fill:#1a1a2e,stroke:#16213e,color:#fff
    style G fill:#1a1a2e,stroke:#533483,color:#fff
    style L fill:#1a1a2e,stroke:#0f3460,color:#fff
```

### 3.2 RAG Assistant User Flow

```mermaid
flowchart TD
    U["👨‍💻 Developer asks a question"] --> P["Parse query + extract intent"]
    P --> R["Retrieve from Vector DB"]
    R --> S1["Company Docs"]
    R --> S2["Cloud Provider Docs"]
    R --> S3["Past Incidents"]
    R --> S4["Logs & Runbooks"]
    S1 --> RR["Re-rank results"]
    S2 --> RR
    S3 --> RR
    S4 --> RR
    RR --> G["Generate contextual answer (LLM)"]
    G --> C["Cite sources + confidence score"]
    C --> U2["👨‍💻 Developer receives answer"]
    U2 --> FB{"Helpful?"}
    FB -- Yes --> STORE["Store as positive feedback"]
    FB -- No --> REFINE["Refine search + re-generate"]
    REFINE --> G
```

### 3.3 Dashboard User Flow

```mermaid
flowchart TD
    LOGIN["🔐 User Login (OAuth)"] --> DASH["📊 Dashboard Home"]
    DASH --> METRICS["Real-time Metrics View"]
    DASH --> ALERTS["Active Alerts Panel"]
    DASH --> COST["Cost Analytics"]
    DASH --> INCIDENTS["Incident History"]
    DASH --> RAG_UI["RAG Chat Assistant"]
    DASH --> SETTINGS["Settings & Configs"]

    METRICS --> DRILL["Drill-down into specific service"]
    ALERTS --> ACK["Acknowledge / Escalate"]
    ALERTS --> DETAIL["View AI Explanation"]
    DETAIL --> PR["View Generated PR"]
    COST --> RECO["View Cost Recommendations"]
    RECO --> APPLY["Apply Optimization"]
    INCIDENTS --> TIMELINE["View Incident Timeline"]
    RAG_UI --> ASK["Ask question about infrastructure"]
```

---

## 4. Technology Stack (Implemented)

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | Next.js `16.4.6`, React `19.3.1`, TypeScript, Recharts `3.7` | Dashboard (`Live Health`, `Alerts`, `Auto-Fixes`, `Costs`, `Assistant`) with live WebSocket charts |
| **Backend API** | FastAPI `0.115.0` (Python 3.11) | REST + WebSocket API server + database migrations |
| **Message Queue & Cache** | Redis `7` (Streams + Pub/Sub) | Async metric buffering, live browser broadcasts, 30s forecast cache |
| **Database** | TimescaleDB `2.17.2` (PostgreSQL 16) | Hypertables, `1m`/`5m`/`1h` continuous aggregates, alerts, agent runs, billing, chat history |
| **Vector & Sparse Search** | ChromaDB `0.5.23` + `rank-bm25` | Persistent vector store + keyword search inside `rag-service` |
| **ML & Forecasting** | scikit-learn `1.5.2`, Prophet `1.1.6`, PyTorch `2.4.0` LSTM | 15/30/60-min forecasting & Isolation Forest + Z-score + IQR anomaly detection (artifacts packaged in image) |
| **Explainable AI** | Exact grouped Shapley (SHAP), LIME `0.2.0.1` | Feature contributions to 30-min forecasts & local anomaly weights |
| **AI Agents** | LangGraph `0.2.76`, LangChain Core, Jinja2, PyYAML | Autonomous remediation planner/executor/verifier workflow for K8s & Terraform |
| **LLM** | Ollama (`qwen2.5:0.5b`, local) / OpenAI (`gpt-4o-mini`) / Template fallback | Natural-language alert summaries & RAG answers |
| **Embeddings & Reranking** | `sentence-transformers` (`all-MiniLM-L6-v2` + `TinyBERT`) | Hybrid semantic embeddings & cross-encoder reranking |
| **Git Integration** | PyGithub `2.6.1` | Automated branch creation & draft PRs with full SHAP/LIME evidence |
| **Producers & AWS** | `simulator/` (`generator`, `billing`, `review_site`) + `collector/` (`boto3`) | Synthetic incidents, live `:3011` crash-recovery storefront, and real AWS CloudWatch + Cost Explorer |
| **Containerization & CI** | Docker, Docker Compose, GitHub Actions | Local multi-service stack & automated unit/integration/e2e test runs |

---

## 5. Project Workflow & Phased Plan

### Phase 1 — Foundation & Monitoring (Weeks 1–5)

```mermaid
gantt
    title CloudPulse AI Development Timeline (6 Months)
    dateFormat  YYYY-MM-DD
    axisFormat  %b %d

    section Phase 1 - Foundation (Weeks 1–5)
    Project Setup & Repo Structure        :p1a, 2026-10-01, 5d
    Cloud Metrics Simulator               :p1b, after p1a, 8d
    Data Ingestion Pipeline               :p1c, after p1b, 7d
    TimescaleDB Schema & Storage          :p1d, after p1b, 5d
    Basic Dashboard (Next.js)             :p1e, after p1c, 7d
    Phase 1 Review & Buffer               :p1f, after p1e, 3d

    section Phase 2 - ML Engine (Weeks 6–10)
    Feature Engineering Pipeline          :p2a, after p1f, 7d
    LSTM / Prophet Training               :p2b, after p2a, 8d
    Anomaly Detection (Isolation Forest)  :p2c, after p2a, 7d
    Inference API                         :p2d, after p2b, 5d
    Phase 2 Review & Buffer               :p2e, after p2d, 3d

    section Phase 3 - Cost Optimization (Weeks 11–14)
    Billing Data Ingestion                :p3a, after p2e, 5d
    Cost Analysis Engine                  :p3b, after p3a, 8d
    Recommendation Generator             :p3c, after p3b, 5d
    Cost Dashboard UI                     :p3d, after p3c, 5d
    Phase 3 Review & Buffer               :p3e, after p3d, 3d

    section Phase 4 - Explainable AI (Weeks 15–18)
    SHAP Integration                     :p4a, after p3e, 7d
    LIME Integration                     :p4a2, after p4a, 5d
    Natural Language Explanation          :p4b, after p4a2, 5d
    Dashboard Explanation UI             :p4c, after p4b, 5d
    Phase 4 Review & Buffer               :p4d, after p4c, 3d

    section Phase 5 - AI Agents (Weeks 19–22)
    LangGraph Agent Setup                :p5a, after p4d, 7d
    Terraform/K8s Code Generation        :p5b, after p5a, 7d
    GitHub PR Automation                 :p5c, after p5b, 5d
    Verification Agent                   :p5d, after p5c, 5d
    Phase 5 Review & Buffer               :p5e, after p5d, 3d

    section Phase 6 - RAG Assistant (Weeks 23–25)
    Document Indexing Pipeline           :p6a, after p5e, 5d
    Hybrid Retrieval Engine              :p6b, after p6a, 5d
    Re-ranking & Answer Generation       :p6c, after p6b, 5d
    Chat Interface                       :p6d, after p6c, 5d

    section Phase 7 - Polish (Week 26)
    Integration Testing                  :pol1, after p6d, 5d
    Demo Scenarios & Documentation       :pol2, after pol1, 4d
    Final Demo Preparation               :pol3, after pol2, 3d
```

---

### Local delivery status

1. Monitoring streams 12 simulator metrics through Redis and TimescaleDB to the dashboard.
2. The CPU prediction service serves LSTM, Prophet and persistence comparisons, Isolation Forest scores and statistical anomaly signals. [Synthetic evaluation](ml/artifacts/evaluation.json)
3. The hourly billing ledger drives cost trends, transfer anomalies and ranked review requests.
4. Forecast alerts retain their triggering window, grouped SHAP values, LIME weights and explanation.
5. LangGraph prepares scaling, memory and restart changes. The GitHub adapter creates reviewable draft PRs. The operator records deployment and the verifier checks subsequent observations. The demo uses a simulated rollout.
6. The assistant combines a persistent Chroma index, BM25 and cross-encoder reranking with cited chat, history, service context and feedback.
7. Traffic, billing and pod restart replays exercise the stack. Integration tests cover draft publication through a GitHub test double. [Recorded walkthrough](docs/demo.webm) · [Reproduce the scenarios](docs/user-guide.md)

### Phase Details

#### Phase 1 — Foundation & Cloud Monitoring (Weeks 1–5)

| Task | Description | Deliverables |
|---|---|---|
| **1.1 Project Scaffolding** | Set up monorepo structure, Docker Compose, CI/CD | Repo with `backend/`, `frontend/`, `ml/`, `agents/`, `rag/` |
| **1.2 Cloud Metrics Simulator** | Python service that generates realistic AWS-like metrics (CPU, memory, network, disk, request count) with configurable patterns (normal, spike, degradation) | `simulator/` module with configurable scenarios |
| **1.3 Data Ingestion Pipeline** | FastAPI endpoints + Redis Streams consumers that receive metrics and store in TimescaleDB | Streaming pipeline with 1s–30s granularity |
| **1.4 TimescaleDB Setup** | Hypertable schema for metrics, continuous aggregates for rollups | DB migrations, 1m/5m/1h rollups |
| **1.5 Basic Dashboard** | Next.js app with real-time metric charts (CPU, memory, network), WebSocket updates | Live dashboard with 4-6 charts |

> [!IMPORTANT]
> The simulator is **critical** — it replaces the need for real AWS access during development. Design it to produce realistic patterns including traffic spikes, gradual degradation, and cost anomalies.

#### Phase 2 — Predictive ML Engine (Weeks 6–10)

| Task | Description | Deliverables |
|---|---|---|
| **2.1 Feature Engineering** | Extract rolling averages, rate-of-change, periodicity features, lag features from time-series data | Feature pipeline in `ml/features/` |
| **2.2 LSTM Time-Series Model** | Train an LSTM for multi-step CPU/memory/traffic forecasting (predict next 15/30/60 min) | Trained model, evaluation metrics |
| **2.3 Prophet Baseline** | Facebook Prophet as a baseline forecaster for comparison | Prophet model + comparison report |
| **2.4 Anomaly Detection** | Isolation Forest + statistical methods (Z-score, IQR) for real-time anomaly flagging | Anomaly detection service |
| **2.5 Inference API** | FastAPI endpoint that accepts current metrics and returns predictions + anomaly scores | `/api/predict` and `/api/anomaly` endpoints |

> [!TIP]
> Start with Prophet (simpler) and then layer LSTM on top. For the demo, having both and showing a comparison is very impressive to evaluators.

#### Phase 3 — Cost Optimization Engine (Weeks 11–14)

| Task | Description | Deliverables |
|---|---|---|
| **3.1 Billing Simulator** | Simulate AWS billing data (EC2 hourly costs, data transfer, storage costs) | Billing data generator |
| **3.2 Cost Analyzer** | Identify idle resources (CPU < 5% for 24h), over-provisioned instances, unused storage | Cost analysis module |
| **3.3 Recommendation Engine** | Generate specific recommendations: "Downsize `i3.xlarge` → `t3.medium` (save $142/month)" | Ranked recommendations with savings estimates |
| **3.4 Cost Dashboard** | Charts showing spend trends, waste breakdown, projected savings | Cost analytics page |

#### Phase 4 — Explainable AI (Weeks 15–18)

| Task | Description | Deliverables |
|---|---|---|
| **4.1 SHAP Integration** | Compute SHAP values for ML predictions to show feature importance | SHAP computation pipeline |
| **4.2 LIME Integration** | Local explanations for individual anomaly detections | LIME wrapper module |
| **4.3 NL Explanation Generator** | Convert SHAP/LIME outputs into natural language: *"Traffic increased 42% over 30 min, CPU expected to exceed 90%"* | LLM-powered explanation generator |
| **4.4 Explanation UI** | Dashboard component showing why each prediction/alert was made, with feature contribution charts | Interactive explanation panel |

#### Phase 5 — LangGraph AI Agents (Weeks 19–22)

| Task | Description | Deliverables |
|---|---|---|
| **5.1 Agent Architecture** | Design LangGraph state machine with Planner → Executor → Verifier nodes | Agent graph definition |
| **5.2 Planner Agent** | Takes anomaly + explanation → determines action type (scale, migrate, restart, alert-only) | Planning logic with decision tree |
| **5.3 Terraform Generator** | Jinja2 templates + LLM refinement to produce valid Terraform HCL for scaling, instance changes | Template library + generator |
| **5.4 K8s Manifest Generator** | Generate/modify K8s manifests (HPA, deployments, resource limits) | K8s manifest templates + generator |
| **5.5 GitHub PR Bot** | Automatically create a branch, commit generated IaC, open a PR with explanation in description | PyGithub integration |
| **5.6 Verification Agent** | Post-deployment health check: re-run predictions, compare before/after metrics | Verification service |

> [!WARNING]
> Never auto-apply changes to production. Always go through the PR workflow. This is both a safety measure and a feature that evaluators will appreciate.

#### Phase 6 — Hybrid RAG Assistant (Weeks 23–25)

| Task | Description | Deliverables |
|---|---|---|
| **6.1 Document Indexer** | Ingest and chunk: cloud docs, runbooks, past incident reports, internal docs | Indexing pipeline with configurable sources |
| **6.2 Embedding Pipeline** | Embed chunks using `sentence-transformers`, store in ChromaDB | Embedding service |
| **6.3 Hybrid Retrieval** | Combine dense (vector) + sparse (BM25) retrieval for robust search | Hybrid retriever |
| **6.4 Re-ranking** | Cross-encoder re-ranker to improve retrieval precision | Re-ranking module |
| **6.5 Answer Generation** | LLM generates answer with source citations and confidence score | RAG generation endpoint |
| **6.6 Chat UI** | Conversational interface in the dashboard with message history | Chat component |

#### Phase 7 — Polish & Demo (Week 26)

| Task | Description | Deliverables |
|---|---|---|
| **7.1 Integration Testing** | End-to-end tests: simulator → detection → prediction → agent → PR | Test suite |
| **7.2 Demo Scenarios** | Pre-built scenarios: traffic spike, cost anomaly, pod crash | Demo script with reproducible flows |
| **7.3 Documentation** | README, API docs, architecture docs, user guide | Complete documentation |
| **7.4 Video Demo** | Screen recording of the full autonomous loop | Demo video |

---

## 6. Module Breakdown

### Project Structure

```
CloudPulse-AI/
├── backend/                          # FastAPI backend
│   ├── app/
│   │   ├── main.py                   # FastAPI app entry point
│   │   ├── config.py                 # Environment configuration
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   │   ├── metrics.py        # Metrics ingestion & query endpoints
│   │   │   │   ├── predictions.py    # ML prediction endpoints
│   │   │   │   ├── alerts.py         # Alert management endpoints
│   │   │   │   ├── costs.py          # Cost analysis endpoints
│   │   │   │   ├── agents.py         # Agent trigger & status endpoints
│   │   │   │   ├── rag.py            # RAG chat endpoints
│   │   │   │   └── auth.py           # Authentication endpoints
│   │   │   └── websocket.py          # WebSocket handler for real-time updates
│   │   ├── models/                   # Pydantic models & DB models
│   │   │   ├── metrics.py
│   │   │   ├── alerts.py
│   │   │   ├── predictions.py
│   │   │   └── users.py
│   │   ├── services/                 # Business logic layer
│   │   │   ├── metric_service.py
│   │   │   ├── alert_service.py
│   │   │   ├── cost_service.py
│   │   │   └── notification_service.py
│   │   └── db/
│   │       ├── database.py           # DB connection & session
│   │       └── migrations/           # Alembic migrations
│   ├── requirements.txt
│   └── Dockerfile
│
├── ml/                               # Machine Learning module
│   ├── features/
│   │   ├── engineering.py            # Feature extraction pipeline
│   │   └── preprocessor.py           # Data cleaning & normalization
│   ├── models/
│   │   ├── lstm_forecaster.py        # LSTM time-series model
│   │   ├── prophet_forecaster.py     # Prophet baseline model
│   │   ├── anomaly_detector.py       # Isolation Forest + Z-score
│   │   └── cost_predictor.py         # Cost trend predictor
│   ├── explainability/
│   │   ├── shap_explainer.py         # SHAP value computation
│   │   ├── lime_explainer.py         # LIME explanations
│   │   └── nl_generator.py           # Natural language explanation generator
│   ├── training/
│   │   ├── train_lstm.py             # LSTM training script
│   │   ├── train_anomaly.py          # Anomaly model training
│   │   └── evaluate.py              # Model evaluation & comparison
│   ├── inference/
│   │   └── engine.py                 # Real-time inference engine
│   └── artifacts/                    # Saved models, scalers, encoders
│
├── agents/                           # LangGraph AI Agents
│   ├── graph/
│   │   ├── state.py                  # Agent state definition
│   │   ├── nodes.py                  # Graph nodes (planner, executor, verifier)
│   │   └── workflow.py               # LangGraph workflow definition
│   ├── tools/
│   │   ├── terraform_tool.py         # Terraform generation tool
│   │   ├── kubernetes_tool.py        # K8s manifest generation tool
│   │   ├── github_tool.py            # GitHub PR creation tool
│   │   └── verification_tool.py      # Post-deploy verification tool
│   ├── templates/
│   │   ├── terraform/                # Jinja2 Terraform templates
│   │   │   ├── autoscaling.tf.j2
│   │   │   ├── instance_resize.tf.j2
│   │   │   └── cost_optimize.tf.j2
│   │   └── kubernetes/              # K8s manifest templates
│   │       ├── hpa.yaml.j2
│   │       ├── deployment.yaml.j2
│   │       └── resource_limits.yaml.j2
│   └── prompts/                      # Agent system prompts
│       ├── planner_prompt.py
│       ├── executor_prompt.py
│       └── verifier_prompt.py
│
├── rag/                              # RAG Assistant
│   ├── indexer/
│   │   ├── document_loader.py        # Load docs from various sources
│   │   ├── chunker.py                # Text chunking strategies
│   │   └── embedder.py               # Embedding pipeline
│   ├── retriever/
│   │   ├── dense_retriever.py        # Vector similarity search
│   │   ├── sparse_retriever.py       # BM25 keyword search
│   │   ├── hybrid_retriever.py       # Combined retrieval
│   │   └── reranker.py               # Cross-encoder re-ranking
│   ├── generator/
│   │   ├── answer_generator.py       # LLM answer generation
│   │   └── citation_builder.py       # Source citation formatting
│   └── data/
│       ├── cloud_docs/               # AWS/Azure documentation
│       ├── runbooks/                 # Internal runbooks
│       └── incidents/               # Past incident reports
│
├── simulator/                        # Cloud Infrastructure Simulator
│   ├── generator.py                  # Metric data generator
│   ├── scenarios/
│   │   ├── normal.py                 # Normal operation pattern
│   │   ├── traffic_spike.py          # Traffic spike scenario
│   │   ├── resource_exhaustion.py    # Gradual resource exhaustion
│   │   ├── cost_anomaly.py           # Billing anomaly
│   │   └── pod_crash_loop.py         # K8s pod crash loop
│   └── config.py                     # Simulator configuration
│
├── frontend/                         # Next.js Dashboard
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx              # Dashboard home
│   │   │   ├── metrics/page.tsx      # Metrics deep-dive
│   │   │   ├── alerts/page.tsx       # Alert management
│   │   │   ├── costs/page.tsx        # Cost analytics
│   │   │   ├── incidents/page.tsx    # Incident history
│   │   │   ├── assistant/page.tsx    # RAG chat
│   │   │   └── settings/page.tsx     # Configuration
│   │   ├── components/
│   │   │   ├── charts/               # Recharts components
│   │   │   ├── alerts/               # Alert cards & panels
│   │   │   ├── explanation/          # XAI visualization
│   │   │   ├── chat/                 # RAG chat interface
│   │   │   └── layout/              # Navigation, sidebar, header
│   │   ├── hooks/
│   │   │   ├── useWebSocket.ts       # Real-time data hook
│   │   │   ├── useMetrics.ts         # Metrics data hook
│   │   │   └── useAlerts.ts          # Alert data hook
│   │   └── lib/
│   │       ├── api.ts                # API client
│   │       └── types.ts              # TypeScript types
│   ├── package.json
│   └── Dockerfile
│
├── docker-compose.yml                # Full stack orchestration
├── docker-compose.dev.yml            # Development overrides
├── .github/
│   └── workflows/
│       ├── ci.yml                    # CI pipeline
│       └── deploy.yml                # CD pipeline
├── docs/
│   ├── architecture.md
│   ├── api-reference.md
│   └── user-guide.md
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
└── README.md
```

---

## 7. Data Flow & Pipeline

### 7.1 Metrics Ingestion Pipeline

```mermaid
sequenceDiagram
    participant SIM as Cloud Simulator
    participant API as FastAPI
    participant REDIS as Redis Streams
    participant WORKER as Stream Consumer
    participant TSDB as TimescaleDB
    participant WS as WebSocket
    participant UI as Dashboard

    SIM->>API: POST /api/metrics (batch)
    API->>REDIS: Publish to 'metrics' stream
    API-->>SIM: 202 Accepted

    WORKER->>REDIS: Consume from 'metrics' stream
    WORKER->>TSDB: INSERT into metrics hypertable
    WORKER->>WS: Broadcast to connected clients
    WS->>UI: Real-time metric update
```

### 7.2 Prediction & Alert Pipeline

```mermaid
sequenceDiagram
    participant CRON as Scheduler (30s interval)
    participant ML as ML Inference Engine
    participant TSDB as TimescaleDB
    participant XAI as Explainable AI
    participant DECIDE as Decision Engine
    participant AGENT as LangGraph Agent
    participant GH as GitHub
    participant NOTIFY as Notification Service
    participant UI as Dashboard

    CRON->>TSDB: Fetch recent metrics (last 1h)
    TSDB-->>CRON: Time-series data
    CRON->>ML: Run prediction + anomaly detection
    ML-->>CRON: Prediction result + anomaly score

    alt Anomaly Detected
        CRON->>XAI: Generate explanation
        XAI-->>CRON: Feature contributions + NL explanation
        CRON->>DECIDE: Evaluate severity & action
        
        alt Severity HIGH + Auto-fix enabled
            DECIDE->>AGENT: Trigger remediation workflow
            AGENT->>GH: Create PR with IaC changes
            GH-->>AGENT: PR URL
            AGENT->>NOTIFY: Send PR notification
        else Severity MEDIUM or Manual mode
            DECIDE->>NOTIFY: Send alert + recommendation
        end
        
        NOTIFY->>UI: Push alert to dashboard
    end
```

### 7.3 RAG Query Pipeline

```mermaid
sequenceDiagram
    participant USER as Developer
    participant CHAT as Chat API
    participant EMBED as Embedder
    participant DENSE as Dense Retriever
    participant SPARSE as BM25 Retriever
    participant RERANK as Re-ranker
    participant LLM as LLM (GPT-4)

    USER->>CHAT: "Why is my K8s pod crashing?"
    CHAT->>EMBED: Embed query
    EMBED-->>CHAT: Query vector

    par Parallel Retrieval
        CHAT->>DENSE: Vector search (top 20)
        CHAT->>SPARSE: BM25 search (top 20)
    end

    DENSE-->>CHAT: Dense results
    SPARSE-->>CHAT: Sparse results
    CHAT->>RERANK: Merge + re-rank (top 5)
    RERANK-->>CHAT: Ranked context chunks

    CHAT->>LLM: Generate answer with context
    LLM-->>CHAT: Answer + citations
    CHAT-->>USER: Contextual solution with sources
```

---

## 8. API Design

### Core Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/metrics` | Ingest metric batch |
| `GET` | `/api/v1/metrics/{service}` | Query metrics for a service |
| `GET` | `/api/v1/metrics/{service}/history` | Historical metrics with aggregation |
| `GET` | `/api/v1/predictions/{service}` | Get latest predictions for a service |
| `POST` | `/api/v1/predictions/forecast` | Request on-demand forecast |
| `GET` | `/api/v1/alerts` | List active alerts |
| `PUT` | `/api/v1/alerts/{id}/acknowledge` | Acknowledge an alert |
| `GET` | `/api/v1/alerts/{id}/explanation` | Get AI explanation for an alert |
| `GET` | `/api/v1/costs/summary` | Current cost summary |
| `GET` | `/api/v1/costs/recommendations` | Cost optimization recommendations |
| `POST` | `/api/v1/costs/recommendations/{id}/apply` | Apply a cost recommendation |
| `POST` | `/api/v1/agents/trigger` | Manually trigger agent workflow |
| `GET` | `/api/v1/agents/runs` | List agent run history |
| `GET` | `/api/v1/agents/runs/{id}` | Get agent run details |
| `POST` | `/api/v1/rag/chat` | Send message to RAG assistant |
| `GET` | `/api/v1/rag/chat/{session}/history` | Get chat history |
| `POST` | `/api/v1/rag/index` | Trigger document re-indexing |
| `WS` | `/ws/metrics` | Real-time metric stream |
| `WS` | `/ws/alerts` | Real-time alert stream |

### Example: Prediction Response

```json
{
  "service": "api-gateway",
  "timestamp": "2026-10-15T14:30:00Z",
  "predictions": [
    {
      "metric": "cpu_utilization",
      "current_value": 72.5,
      "predicted_values": [
        { "minutes_ahead": 15, "value": 81.2, "confidence": 0.89 },
        { "minutes_ahead": 30, "value": 88.7, "confidence": 0.82 },
        { "minutes_ahead": 60, "value": 94.1, "confidence": 0.71 }
      ],
      "anomaly_score": 0.87,
      "is_anomaly": true
    }
  ],
  "explanation": {
    "summary": "CPU utilization is projected to exceed 90% within 30 minutes due to a 42% traffic increase over the past 30 minutes.",
    "contributing_factors": [
      { "feature": "request_rate_5m_avg", "contribution": 0.38, "direction": "increasing" },
      { "feature": "cpu_rate_of_change", "contribution": 0.27, "direction": "increasing" },
      { "feature": "memory_utilization", "contribution": 0.18, "direction": "stable" }
    ],
    "confidence": 0.82
  },
  "recommended_action": {
    "type": "SCALE_HORIZONTAL",
    "description": "Add 2 instances to the api-gateway auto-scaling group",
    "estimated_impact": "Reduce projected CPU to ~55%",
    "severity": "HIGH"
  }
}
```

---

## 9. Database Schema

### TimescaleDB — Metrics Hypertable

```sql
-- Core metrics table (hypertable)
CREATE TABLE metrics (
    time        TIMESTAMPTZ NOT NULL,
    service     TEXT NOT NULL,
    instance_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,       -- cpu_utilization, memory_usage, etc.
    value       DOUBLE PRECISION NOT NULL,
    tags        JSONB DEFAULT '{}'
);
SELECT create_hypertable('metrics', 'time');

-- Continuous aggregates for fast dashboards
CREATE MATERIALIZED VIEW metrics_5m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('5 minutes', time) AS bucket,
    service,
    metric_name,
    avg(value) AS avg_value,
    max(value) AS max_value,
    min(value) AS min_value,
    count(*) AS sample_count
FROM metrics
GROUP BY bucket, service, metric_name;
```

### PostgreSQL — Application Tables

```sql
-- Alerts
CREATE TABLE alerts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service         TEXT NOT NULL,
    severity        TEXT NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    title           TEXT NOT NULL,
    description     TEXT,
    explanation     JSONB,              -- AI explanation payload
    prediction_id   UUID REFERENCES predictions(id),
    status          TEXT DEFAULT 'ACTIVE',
    acknowledged_by UUID REFERENCES users(id),
    acknowledged_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    resolved_at     TIMESTAMPTZ
);

-- Predictions
CREATE TABLE predictions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service         TEXT NOT NULL,
    metric_name     TEXT NOT NULL,
    current_value   DOUBLE PRECISION,
    predicted_values JSONB NOT NULL,     -- Array of {minutes_ahead, value, confidence}
    anomaly_score   DOUBLE PRECISION,
    is_anomaly      BOOLEAN DEFAULT FALSE,
    model_version   TEXT,
    explanation     JSONB,              -- SHAP/LIME output
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Agent Runs
CREATE TABLE agent_runs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    alert_id        UUID REFERENCES alerts(id),
    action_type     TEXT NOT NULL,       -- SCALE, RESIZE, RESTART, etc.
    status          TEXT DEFAULT 'PENDING',
    plan            JSONB,              -- Planned actions
    generated_code  TEXT,               -- Terraform/K8s code
    pr_url          TEXT,               -- GitHub PR URL
    verification    JSONB,              -- Post-deploy check results
    started_at      TIMESTAMPTZ DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,
    error           TEXT
);

-- Cost Recommendations
CREATE TABLE cost_recommendations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service         TEXT NOT NULL,
    resource_id     TEXT NOT NULL,
    current_config  JSONB NOT NULL,
    recommended_config JSONB NOT NULL,
    estimated_monthly_savings DECIMAL(10, 2),
    reason          TEXT,
    status          TEXT DEFAULT 'PENDING',
    applied_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- RAG Chat Sessions
CREATE TABLE chat_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE chat_messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      UUID REFERENCES chat_sessions(id),
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content         TEXT NOT NULL,
    sources         JSONB,              -- Citation sources
    confidence      DOUBLE PRECISION,
    feedback        TEXT CHECK (feedback IN ('positive', 'negative', NULL)),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Users
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT UNIQUE NOT NULL,
    name            TEXT NOT NULL,
    role            TEXT DEFAULT 'viewer',
    created_at      TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 10. Deployment Architecture (Implemented)

```mermaid
graph TB
    subgraph Docker["🐳 Docker Compose Stack"]
        subgraph Services["Application & AI Services"]
            FE["frontend\n(Next.js :3010)"]
            REV["review-site\n(CloudCart Store :3011)"]
            API["backend\n(FastAPI + LangGraph :8000)"]
            WORKER["worker\n(Redis Stream Consumer)"]
            MON["monitor\n(30s Alert & PR Loop)"]
            ML_SVC["ml-service\n(PyTorch + Prophet :8001)"]
            RAG_SVC["rag-service\n(Chroma + BM25 + TinyBERT :8003)"]
            OLLAMA["ollama\n(qwen2.5:0.5b :11434)"]
            SIM["simulator & billing"]
            AWS["aws-collector\n(boto3 CloudWatch + CE)"]
        end

        subgraph Data["Data Stores"]
            TSDB["timescaledb\n(PostgreSQL 16 :5432)"]
            REDIS["redis\n(Streams + Pub/Sub :6379)"]
        end
    end

    FE --> API
    REV --> API
    SIM --> API
    AWS --> API
    API --> REDIS
    REDIS --> WORKER
    WORKER --> TSDB
    WORKER --> REDIS
    MON --> TSDB
    MON --> ML_SVC
    MON --> API
    API --> TSDB
    API --> ML_SVC
    API --> RAG_SVC
    API --> OLLAMA
```

### Docker Compose Services Summary

| Service | Image / Base | Host Port | Purpose |
|---|---|---|---|
| `frontend` | Node 20 (`cloudpulse-ai-frontend`) | `3010` (`FRONTEND_PORT`) | Next.js 16 dashboard |
| `review-site` | `cloudpulse-backend:dev` (`review` profile) | `3011` (`REVIEW_SITE_PORT`) | Live **CloudCart Store** storefront & crash-recovery drill |
| `backend` | Python 3.11 (`cloudpulse-backend:dev`) | `8000` (`BACKEND_PORT`) | FastAPI REST API, WebSockets, LangGraph agents, GitHub PR adapter |
| `worker` | `cloudpulse-backend:dev` | — | Consumes Redis Streams into TimescaleDB & publishes WS updates |
| `monitor` | `cloudpulse-backend:dev` | — | 30s scan loop: alerts, auto-remediation, auto-PRs, verification |
| `ml-service` | Python 3.11 + PyTorch (`cloudpulse-ml:dev`) | `8001` (`ML_SERVICE_PORT`) | Prophet, LSTM, Isolation Forest, exact SHAP, and LIME |
| `rag-service` | Python 3.11 (`cloudpulse-ai-rag-service`) | Internal `8003` | Embedded ChromaDB + BM25 + MiniLM + TinyBERT reranker |
| `ollama` | `ollama/ollama:0.5.13` (`language` profile) | Internal `11434` | Local `qwen2.5:0.5b` LLM for natural-language Assistant answers |
| `aws-collector` | Python 3.11 + `boto3` | — | Real AWS CloudWatch (EC2/ECS/ALB/RDS) & Cost Explorer collector |
| `simulator` | `python:3.11-slim` | — | Synthetic metric generator (`SIMULATOR_SCENARIO`) |
| `billing` | `python:3.11-slim` | — | Seeds 30 days of illustrative hourly charges |
| `timescaledb` | `timescale/timescaledb:2.17.2-pg16` | Dev `55432` | Hypertables, rollups, alerts, agent runs, billing, chat turns |
| `redis` | `redis:7-alpine` | Dev `56379` | Ingestion stream, WebSocket Pub/Sub, 30s forecast cache |

---

## 11. Risk & Mitigation

| Risk | Impact | Probability | Mitigation |
|---|---|---|---|
| ML model produces poor predictions | Core feature unusable | Medium | Uses Prophet (10–59m warm-up) + PyTorch LSTM (60m+), plus rule-based & statistical Z-score/IQR alerts |
| LLM API rate limits / costs | Agent & RAG degraded | High | Local Ollama (`qwen2.5:0.5b`) enabled by default with deterministic plain-English template fallback |
| Real AWS integration complexity | Can't demo with real cloud | High | Self-contained simulator + live `:3011` crash storefront for demos, plus `collector/aws_collector.py` for real AWS accounts |
| Docker resource requirements | Can't run full stack locally | Medium | Optional `language` and `review` profiles; CPU-only PyTorch and lightweight 0.5B Ollama model |
| Scope creep | Missed deadlines | High | Strict phase gating — all 7 phases delivered and covered by automated unit, integration, and e2e tests |
| Data pipeline bottleneck | Slow dashboard / predictions | Low | Redis Streams decoupling, TimescaleDB continuous aggregates, Redis caching, WebSocket streaming |

---

## 12. Timeline

| Week | Phase | Key Milestone |
|---|---|---|
| 1–5 | Foundation & Monitoring | ✅ Live dashboard (`:3010`) with WebSocket streaming & TimescaleDB rollups |
| 6–10 | Predictive ML | ✅ Prophet + LSTM 15/30/60-min forecasting + Isolation Forest/Z-score/IQR anomalies |
| 11–14 | Cost Optimization | ✅ Cost analytics with 24h/7d/30d savings rules & 3× transfer spike detection |
| 15–18 | Explainable AI | ✅ Plain-English summaries + exact SHAP contributions & LIME weights |
| 19–22 | AI Agents | ✅ LangGraph K8s/Terraform patches, GitHub draft PRs, and rollout verification |
| 23–25 | RAG Assistant | ✅ Hybrid Chroma + BM25 + TinyBERT search with Ollama `qwen2.5:0.5b` & citations |
| 26 | Integration & Demo | ✅ Full loop + live `CloudCart Store` crash drill (`:3011` ↔ `:3010`) + real AWS collector |

---

> [!NOTE]
> **Demo Script (Final Presentation — Updated):**
> 1. **Traffic Spike + Terraform Auto-Fix**: Run `.venv\Scripts\python.exe -m simulator.demo --scenario traffic_spike --target terraform --recover` (or without `--recover` to approve manually).
> 2. **Live Health (`http://localhost:3010`)**: Show metrics climbing in real time, the red health banner, and the **60-Minute Forecast** predicting CPU reaching `95–100%`.
> 3. **Explainable AI (`http://localhost:3010/alerts`)**: Click **Explain Why** to show plain-English cause + **SHAP** (CPU & traffic drivers) and **LIME** weights.
> 4. **AI Agent & GitHub Draft PR (`http://localhost:3010/runs`)**: Inspect the generated Terraform `aws_autoscaling_policy` (`scaling.tf`) and the automatically created **GitHub draft PR** (when `GITHUB_AUTO_DRAFT=true` and `GITHUB_TOKEN` are set in `.env`).
> 5. **Storefront Crash Demo (`http://localhost:3011/` & `:3011/review`)**: Start the crash drill → show the real **CloudCart Store** crashing (`HTTP 503`) → approve the restart fix in **Auto-Fixes (`:3010/runs`)** → watch the storefront automatically recover to **`HTTP 200`** and `VERIFIED`.
> 6. **AI Assistant (`http://localhost:3010/assistant`)**: Ask **`What caused the spike?`** or **`Why did it crash?`** → Ollama `qwen2.5:0.5b` returns a plain-English answer grounded in live alerts, SHAP evidence, and cited runbooks (`[1]`, `[2]`).
>
> See [COMPLETE_PROJECT_GUIDE.md](docs/COMPLETE_PROJECT_GUIDE.md) for the full teammate handbook and verification commands.
