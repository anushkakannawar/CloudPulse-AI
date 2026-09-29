<div align="center">

# ☁️ CloudPulse AI

### Autonomous Cloud Infrastructure Intelligence Platform

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-14-000000?style=for-the-badge&logo=next.js&logoColor=white)](https://nextjs.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-AI_Agents-FF6F00?style=for-the-badge)](https://langchain-ai.github.io/langgraph/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docker.com)
[![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

**CloudPulse AI is an AI-powered DevOps platform that predicts cloud failures, optimizes infrastructure costs, explains its decisions, and autonomously fixes issues — all through a closed-loop intelligent system.**

[Implementation Plan](./IMPLEMENTATION_PLAN.md) · [API Reference](#api-reference) · [Getting Started](#getting-started) · [Architecture](#architecture)

</div>

---

## 📋 Table of Contents

- [Overview](#overview)
- [The Problem](#the-problem)
- [The Solution](#the-solution)
- [Core Philosophy](#core-philosophy)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [System Components](#system-components)
  - [1. Cloud Monitoring Layer](#1-cloud-monitoring-layer)
  - [2. Predictive ML Engine](#2-predictive-ml-engine)
  - [3. Cost Optimization Engine](#3-cost-optimization-engine)
  - [4. Explainable AI Module](#4-explainable-ai-module)
  - [5. LangGraph AI Agents](#5-langgraph-ai-agents)
  - [6. Hybrid RAG Assistant](#6-hybrid-rag-assistant)
  - [7. Real-Time Dashboard](#7-real-time-dashboard)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Running the Project](#running-the-project)
- [API Reference](#api-reference)
- [Database Design](#database-design)
- [ML Models & Algorithms](#ml-models--algorithms)
- [Demo Scenarios](#demo-scenarios)
- [Development Phases](#development-phases)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

CloudPulse AI is not just another monitoring dashboard. It is a **full-stack autonomous DevOps intelligence platform** that combines Machine Learning, AI Agents, Explainable AI (XAI), and Retrieval-Augmented Generation (RAG) to create a self-managing cloud infrastructure system.

The platform continuously monitors cloud resources, predicts problems before they occur, explains its reasoning in plain language, and takes corrective action — all while keeping a human in the loop for critical decisions.

### What Makes CloudPulse AI Different?

| Traditional Monitoring | CloudPulse AI |
|---|---|
| ❌ Alerts **after** things break | ✅ Predicts issues **before** they happen |
| ❌ Shows raw metrics, you figure it out | ✅ Explains **why** something is happening |
| ❌ You manually write fixes | ✅ **Generates** Terraform/K8s fixes automatically |
| ❌ Siloed dashboards and docs | ✅ **RAG assistant** searches everything contextually |
| ❌ Reactive | ✅ **Proactive and autonomous** |

---

## The Problem

Modern cloud infrastructure teams face critical challenges:

1. **Alert Fatigue** — Engineers are bombarded with hundreds of alerts daily. Most are noise, and critical issues get buried.
2. **Reactive Firefighting** — By the time a problem is detected, users are already impacted. Downtime costs enterprises an average of **$5,600 per minute** (Gartner).
3. **Cost Waste** — Organizations waste an estimated **30-35%** of their cloud spend on idle, over-provisioned, or misconfigured resources.
4. **Knowledge Silos** — Incident resolution knowledge is scattered across documentation, Slack threads, runbooks, and individual engineers' minds.
5. **Slow Remediation** — Even after identifying a problem, writing and deploying infrastructure changes takes significant time.

---

## The Solution

CloudPulse AI addresses every one of these problems through an integrated intelligent system:

```
Cloud Infrastructure → CloudPulse AI → AI Decision → Automatic Action
```

The platform implements a **closed-loop autonomous DevOps cycle**:

```
┌──────────────────────────────────────────────────────────┐
│                                                          │
│    🔍 OBSERVE → 📊 PREDICT → 🧠 EXPLAIN →              │
│                                                          │
│    🤔 DECIDE → ⚙️ ACT → ✅ VERIFY                       │
│         │                      │                         │
│         └──────────────────────┘                         │
│              (continuous loop)                           │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

**Example in action:**

> CloudPulse detects increasing traffic → predicts an upcoming outage in 20 minutes → explains "Traffic has increased 42% over the last 30 minutes, and CPU utilization is expected to exceed 90%" → decides to scale horizontally → generates a Terraform auto-scaling configuration → creates a GitHub PR with full explanation → engineer approves → system verifies post-deployment health.

---

## Core Philosophy

CloudPulse AI is built on four principles:

### 1. 🔮 Predict, Don't React
Traditional monitoring tells you something is broken. CloudPulse tells you something **will** break — and when. Our ML models forecast resource utilization 15, 30, and 60 minutes into the future, giving teams time to act before users are impacted.

### 2. 🧠 Explain Every Decision
AI that says "scale up" without reasoning is a black box no engineer will trust. CloudPulse uses SHAP and LIME to decompose every prediction into understandable factors: *"Request rate increased 42%, CPU rate of change is accelerating, and historical patterns suggest a traffic spike based on day-of-week seasonality."*

### 3. 🤖 Automate, But Keep Humans in the Loop
CloudPulse generates infrastructure changes (Terraform, Kubernetes manifests) and opens GitHub Pull Requests — never pushing directly to production. Engineers maintain approval authority while the AI handles the heavy lifting of writing and validating configuration.

### 4. 📚 Learn from Everything
The RAG assistant doesn't just search generic documentation. It indexes your company's runbooks, past incident reports, cloud provider docs, and system logs to provide contextual, organization-specific answers.

---

## Key Features

### 📡 Real-Time Cloud Monitoring
- Collects CPU, memory, network throughput, disk I/O, request rate, error rate, and response latency
- Ingests billing data from AWS Cost Explorer / Azure Cost Management
- Aggregates logs from application and infrastructure layers
- Supports AWS and Azure (extensible to GCP)
- Real-time streaming via WebSocket for dashboard updates

### 🔬 Predictive ML Engine
- **LSTM Neural Network** for multi-step time-series forecasting (15/30/60 min horizons)
- **Facebook Prophet** as a baseline forecaster with seasonality detection
- **Isolation Forest** for unsupervised anomaly detection
- **Statistical methods** (Z-score, IQR) for real-time outlier flagging
- Automatic **model drift detection** to maintain prediction accuracy over time
- Feature engineering pipeline extracting rolling averages, rate-of-change, lag features, and periodicity signals

### 💰 Cost Optimization Engine
- Identifies **idle resources** (CPU < 5% sustained over 24h)
- Detects **over-provisioned instances** and recommends right-sizing
- Spots **unused storage volumes**, unattached elastic IPs, and idle load balancers
- Generates specific recommendations with **dollar savings estimates**:
  > *"Downsize `i3.xlarge` → `t3.medium` for service `api-gateway`. Estimated savings: $142/month based on current utilization patterns."*
- Tracks cost trends and projects future spend

### 🧠 Explainable AI (XAI)
- **SHAP (SHapley Additive exPlanations)** — global feature importance across the model
- **LIME (Local Interpretable Model-agnostic Explanations)** — per-prediction local explanations
- **Natural Language Generation** — converts technical SHAP/LIME outputs into plain English:
  > *"This alert was triggered because: (1) incoming request rate increased 42% over the past 30 minutes, (2) CPU utilization rate of change suggests exhaustion within 20 minutes, and (3) similar patterns on previous Tuesdays resulted in outages."*
- Interactive feature contribution charts in the dashboard

### 🤖 LangGraph AI Agents
- **Multi-agent architecture** using LangGraph state machines:
  - **Planner Agent** — analyzes the anomaly and decides what action to take (scale, resize, restart, alert-only)
  - **Executor Agent** — generates the actual infrastructure code using templates + LLM refinement
  - **Verifier Agent** — runs post-deployment health checks to confirm the fix worked
- **Terraform code generation** — produces valid HCL for auto-scaling groups, instance resizing, and cost optimizations
- **Kubernetes manifest generation** — creates/modifies Horizontal Pod Autoscalers, Deployments, and resource limits
- **GitHub PR automation** — creates a branch, commits the generated code, and opens a PR with:
  - The AI's explanation of the problem
  - The proposed fix
  - Expected impact
  - Rollback instructions

### 📚 Hybrid RAG Assistant
- **Contextual Q&A** about your infrastructure:
  > Developer: *"Why is my Kubernetes pod repeatedly crashing?"*
  >
  > CloudPulse searches: company docs, cloud provider docs, past incidents, logs, and runbooks → then gives a specific, cited answer.
- **Hybrid retrieval** combining:
  - **Dense retrieval** (vector similarity via sentence-transformers)
  - **Sparse retrieval** (BM25 keyword matching)
- **Cross-encoder re-ranking** for precision
- **Source citations** with every answer — the assistant tells you exactly where each piece of information came from
- **Confidence scoring** so engineers know when to trust the answer vs. investigate further
- **Feedback loop** — engineers rate answers, improving retrieval quality over time

### 🖥️ Real-Time Dashboard
- Live metric charts with WebSocket streaming (sub-second updates)
- Active alerts panel with severity indicators and AI explanations
- Cost analytics with trend charts, waste breakdown, and savings projections
- Incident history with full timeline view
- RAG chat interface integrated directly into the dashboard
- Configurable alert thresholds and auto-fix settings

---

## Architecture

### High-Level System Overview

```
AWS / Azure
          │
          ▼
┌───────────────────┐
│ Monitoring Layer  │ ← Metrics, Logs, Billing Data
│ Prometheus        │
│ Fluentd           │
│ Cost Explorer API │
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│   Message Bus     │ ← Redis Streams / Kafka
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│   CloudPulse AI   │
├───────────────────┤
│ Predictive ML     │ ← LSTM, Prophet, Isolation Forest
│ Cost Optimizer    │ ← Right-sizing, idle detection
│ Anomaly Detection │ ← Real-time statistical + ML
│ Explainable AI    │ ← SHAP, LIME, NL generation
└─────────┬─────────┘
          │
    ┌─────┴──────┐
    ▼            ▼
AI Agent    RAG Assistant
    │            │
    ▼            ▼
Terraform/  Docs + Logs +
Kubernetes  Incident History
    │
    ▼
GitHub PR
    │
    ▼
Engineer Approval
    │
    ▼
Cloud Infrastructure
```

### Data Flow

1. **Ingestion** — Cloud metrics, logs, and billing data are collected and published to a message bus (Redis Streams for development, Kafka for production)
2. **Storage** — Consumers read from the bus and store data in TimescaleDB (time-series), PostgreSQL (relational), and S3/MinIO (raw logs)
3. **Processing** — A scheduled pipeline (every 30 seconds) pulls recent metrics, runs feature engineering, and feeds them to ML models
4. **Detection** — The prediction engine outputs forecasted values and anomaly scores; anything above threshold triggers the alert pipeline
5. **Explanation** — SHAP/LIME compute feature contributions, and an LLM converts them to natural language
6. **Decision** — The decision engine evaluates severity and determines whether to auto-remediate or alert-only
7. **Action** — The LangGraph agent generates infrastructure code and opens a GitHub PR
8. **Verification** — After deployment, the verifier agent re-runs predictions to confirm the fix resolved the issue
9. **Feedback** — Results are stored for model retraining and continuous improvement

---

## System Components

### 1. Cloud Monitoring Layer

The monitoring layer is the sensory system of CloudPulse AI. It collects raw data from cloud infrastructure.

**Metrics collected:**

| Metric | Source | Frequency |
|---|---|---|
| CPU Utilization (%) | CloudWatch / Prometheus | Every 10s |
| Memory Usage (%) | CloudWatch / Prometheus | Every 10s |
| Network In/Out (bytes) | CloudWatch / Prometheus | Every 10s |
| Disk I/O (IOPS) | CloudWatch / Prometheus | Every 30s |
| Request Rate (req/s) | Application metrics | Every 5s |
| Error Rate (%) | Application logs | Every 10s |
| Response Latency (ms) | Application metrics | Every 5s |
| Active Connections | Load balancer metrics | Every 10s |
| Billing Cost ($) | Cost Explorer API | Every 1h |

**For development and demo purposes**, CloudPulse includes a **Cloud Simulator** that generates realistic metric patterns:

- **Normal operation** — Steady metrics with natural variance
- **Traffic spike** — Gradual or sudden increase in request rate and CPU
- **Resource exhaustion** — Slow memory leak or disk fill
- **Cost anomaly** — Unexpected billing increase
- **Pod crash loop** — Kubernetes pod repeatedly restarting

This means the project is **fully self-contained** — no AWS account required for development or demo.

---

### 2. Predictive ML Engine

The ML engine transforms raw metrics into actionable predictions.

#### Feature Engineering

Raw time-series metrics are transformed into rich features:

| Feature | Description |
|---|---|
| `rolling_avg_5m` | 5-minute rolling average of the metric |
| `rolling_avg_15m` | 15-minute rolling average |
| `rolling_avg_1h` | 1-hour rolling average |
| `rate_of_change` | First derivative — how fast the metric is changing |
| `acceleration` | Second derivative — is the rate of change increasing? |
| `lag_1h` | Value from 1 hour ago (captures hourly patterns) |
| `lag_24h` | Value from 24 hours ago (captures daily patterns) |
| `lag_7d` | Value from 7 days ago (captures weekly patterns) |
| `hour_of_day` | Cyclical encoding of time of day |
| `day_of_week` | Cyclical encoding of day of week |
| `is_weekend` | Binary weekend indicator |
| `z_score` | Standard deviations from recent mean |

#### Models

**LSTM (Long Short-Term Memory)** — Primary forecasting model
- Input: 60-step lookback window of engineered features
- Output: Predicted values at 15, 30, and 60 minutes ahead
- Architecture: 2-layer LSTM with 128 hidden units, dropout 0.2
- Training: Sliding window on historical data, MSE loss with Adam optimizer

**Facebook Prophet** — Baseline comparison model
- Handles seasonality (daily, weekly) automatically
- Robust to missing data and outliers
- Used as a sanity check against LSTM predictions

**Isolation Forest** — Anomaly detection
- Unsupervised model trained on normal operation patterns
- Produces anomaly scores from 0 (normal) to 1 (highly anomalous)
- Combined with statistical Z-score for multi-signal anomaly detection

#### Prediction Output Example

```json
{
  "metric": "cpu_utilization",
  "current_value": 72.5,
  "predictions": [
    { "minutes_ahead": 15, "value": 81.2, "confidence": 0.89 },
    { "minutes_ahead": 30, "value": 88.7, "confidence": 0.82 },
    { "minutes_ahead": 60, "value": 94.1, "confidence": 0.71 }
  ],
  "anomaly_score": 0.87,
  "is_anomaly": true
}
```

---

### 3. Cost Optimization Engine

The cost engine analyzes cloud spending patterns and identifies waste.

**Detection Rules:**

| Waste Type | Detection Logic | Example Recommendation |
|---|---|---|
| Idle instances | CPU < 5% for 24h continuously | Terminate or stop instance |
| Over-provisioned | Avg CPU < 20% over 7 days | Downsize from `m5.xlarge` → `t3.medium` |
| Unused storage | EBS volume with zero I/O for 30 days | Delete or snapshot + delete |
| Reserved instance mismatch | On-demand usage that could be reserved | Convert to 1-year reserved (save 40%) |
| Data transfer waste | Cross-AZ transfer for co-located services | Re-deploy to same AZ |

**Output format:**
```
┌──────────────────────────────────────────────┐
│ 💰 Cost Recommendation                       │
├──────────────────────────────────────────────┤
│ Resource: EC2 i-0abc123 (api-gateway)        │
│ Current: m5.xlarge ($0.192/hr)               │
│ Recommended: t3.medium ($0.0416/hr)          │
│ Reason: Avg CPU 12.3% over 14 days           │
│ Monthly Savings: $109.44                     │
│ Risk Level: LOW                              │
│ Status: PENDING APPROVAL                     │
└──────────────────────────────────────────────┘
```

---

### 4. Explainable AI Module

Every prediction and recommendation is accompanied by a human-readable explanation.

**How it works:**

1. **SHAP** computes the contribution of each feature to the prediction
2. **LIME** provides local explanations for individual data points
3. An **LLM** (GPT-4 or Ollama) converts the technical outputs into natural language

**Example flow:**

```
ML Prediction: CPU will reach 94% in 60 minutes
        │
        ▼
SHAP Analysis:
  request_rate_5m_avg: +0.38 (increasing traffic)
  cpu_rate_of_change:  +0.27 (accelerating CPU usage)
  memory_utilization:  +0.18 (memory pressure building)
  hour_of_day:         +0.10 (peak traffic hours)
  other features:      +0.07
        │
        ▼
Natural Language Explanation:
  "CPU utilization is projected to exceed 90% within 30 minutes.
   Primary factors:
   1. Incoming request rate has increased 42% over the past 30 minutes
   2. CPU usage is accelerating at 1.2% per minute
   3. Memory utilization is at 78%, adding to resource pressure
   4. Current time (2:30 PM) historically correlates with peak traffic"
```

---

### 5. LangGraph AI Agents

The agent system is the "brain" that translates predictions into actions.

**Agent Architecture:**

```
┌─────────────┐
│   Trigger    │ ← Anomaly detected with severity HIGH
└──────┬──────┘
       │
       ▼
┌─────────────┐
│   Planner   │ ← Analyzes anomaly type, severity, historical actions
│   Agent     │   Decides: SCALE_HORIZONTAL
└──────┬──────┘
       │
       ▼
┌─────────────┐
│  Executor   │ ← Selects template, fills parameters
│   Agent     │   Generates Terraform HCL
└──────┬──────┘
       │
       ▼
┌─────────────┐
│  PR Creator │ ← Creates branch, commits code
│             │   Opens PR with explanation + impact
└──────┬──────┘
       │
       ▼
┌─────────────┐
│  Verifier   │ ← After merge/deploy, checks metrics
│   Agent     │   Confirms fix or triggers rollback
└─────────────┘
```

**Generated PR example:**

```markdown
## 🤖 CloudPulse AI — Auto-Scaling Recommendation

### Problem Detected
CPU utilization on `api-gateway` is projected to exceed 90% within
30 minutes due to a 42% traffic increase.

### Proposed Fix
Increase auto-scaling group desired capacity from 3 → 5 instances.

### Expected Impact
- Projected CPU after scaling: ~55%
- Additional monthly cost: ~$96
- Estimated downtime prevented: 15-45 minutes

### Rollback
To rollback, revert this PR or set desired capacity back to 3.

### AI Confidence: 82%
```

---

### 6. Hybrid RAG Assistant

The RAG (Retrieval-Augmented Generation) assistant is a conversational AI that answers infrastructure questions using your organization's knowledge base.

**Knowledge Sources:**

| Source | Description | Update Frequency |
|---|---|---|
| Cloud Provider Docs | AWS/Azure official documentation | On re-index |
| Internal Runbooks | Company-specific procedures | On update |
| Past Incidents | Historical incident reports & postmortems | After each incident |
| System Logs | Recent log entries and error patterns | Continuous |
| Configuration | Current infrastructure configuration | Real-time |

**Retrieval Pipeline:**

```
User Query: "Why is my Kubernetes pod crashing?"
        │
        ▼
    ┌─────────┐
    │ Embed   │ → Convert to vector (sentence-transformers)
    └────┬────┘
         │
    ┌────┴─────────────────────┐
    │                          │
    ▼                          ▼
┌─────────┐            ┌──────────┐
│ Dense   │            │ Sparse   │
│ Search  │            │ Search   │
│ (Vector)│            │ (BM25)   │
└────┬────┘            └────┬─────┘
     │                      │
     └──────────┬───────────┘
                │
                ▼
         ┌──────────┐
         │ Re-rank  │ → Cross-encoder scoring
         └────┬─────┘
              │
              ▼
         ┌──────────┐
         │ Generate │ → LLM produces answer with citations
         └──────────┘
```

**Example interaction:**

> **Developer:** Why is my Kubernetes pod `api-server-7d4f8b` repeatedly crashing?
>
> **CloudPulse RAG:** Based on the logs and your runbooks, the pod is crash-looping due to an OOMKilled error. The container's memory limit is set to 256Mi, but recent traffic patterns show memory usage peaking at 310Mi.
>
> **Recommended fix:** Increase the memory limit to 512Mi in the deployment manifest. This matches the configuration recommended in your team's [K8s Best Practices Runbook, Section 4.2].
>
> **Sources:**
> - Pod logs from the last 2 hours (3 OOMKilled events)
> - Internal runbook: `k8s-best-practices.md`, Section 4.2
> - Similar incident: INC-2024-0847 (resolved by memory increase)
>
> **Confidence:** 91%

---

### 7. Real-Time Dashboard

The dashboard is the primary interface for engineers to interact with CloudPulse AI.

**Pages:**

| Page | Purpose |
|---|---|
| **Dashboard Home** | Overview with key metrics, active alerts, and cost summary |
| **Metrics Deep-Dive** | Drill-down into specific services with live charts |
| **Alerts** | Active and historical alerts with AI explanations |
| **Cost Analytics** | Spending trends, waste analysis, optimization recommendations |
| **Incident History** | Timeline view of past incidents and resolutions |
| **RAG Assistant** | Chat interface for infrastructure Q&A |
| **Settings** | Alert thresholds, auto-fix configuration, integrations |

**Real-time capabilities:**
- WebSocket connection for sub-second metric updates
- Live alert notifications with sound/visual indicators
- Auto-refreshing prediction charts
- Real-time cost tracking

---

## Technology Stack

| Layer | Technology | Why This Choice |
|---|---|---|
| **Frontend** | Next.js 14, TypeScript, Tailwind CSS, Recharts, shadcn/ui | Server-side rendering, great DX, modern UI components |
| **Backend API** | FastAPI (Python) | Async support, auto-generated docs, Pydantic validation |
| **Message Queue** | Redis Streams (dev) / Kafka (prod) | Redis is lightweight for dev; Kafka scales for production |
| **Time-Series DB** | TimescaleDB | PostgreSQL-compatible with hypertables for fast range queries |
| **Relational DB** | PostgreSQL | Mature, reliable, rich query capabilities |
| **Vector DB** | ChromaDB (dev) / Pinecone (prod) | ChromaDB is embedded & simple; Pinecone scales |
| **Object Storage** | MinIO (dev) / S3 (prod) | MinIO provides S3-compatible API locally |
| **ML Framework** | scikit-learn, Prophet, PyTorch | Prophet for simplicity, PyTorch for LSTM flexibility |
| **Explainable AI** | SHAP, LIME | Industry standard for model interpretability |
| **AI Agents** | LangGraph, LangChain | State machine-based agents with tool calling |
| **LLM** | OpenAI GPT-4 / Ollama (local) | GPT-4 for quality; Ollama for cost-free local dev |
| **Embeddings** | sentence-transformers (`all-MiniLM-L6-v2`) | Fast, high-quality embeddings that run locally |
| **IaC Generation** | Jinja2 templates + LLM | Templates ensure valid syntax; LLM handles edge cases |
| **Git Integration** | PyGithub | Well-maintained Python library for GitHub API |
| **Simulator** | Custom Python | Generates realistic cloud metrics without AWS costs |
| **Containerization** | Docker, Docker Compose | Consistent environments, easy orchestration |
| **CI/CD** | GitHub Actions | Integrated with our GitHub PR workflow |
| **Auth** | NextAuth.js + JWT | Flexible auth with session management |

---

## Project Structure

```
CloudPulse-AI/
├── backend/                          # FastAPI backend
│   ├── app/
│   │   ├── main.py                   # FastAPI app entry point
│   │   ├── config.py                 # Environment configuration
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   │   ├── metrics.py        # Metrics ingestion & query
│   │   │   │   ├── predictions.py    # ML prediction endpoints
│   │   │   │   ├── alerts.py         # Alert management
│   │   │   │   ├── costs.py          # Cost analysis
│   │   │   │   ├── agents.py         # Agent trigger & status
│   │   │   │   ├── rag.py            # RAG chat endpoints
│   │   │   │   └── auth.py           # Authentication
│   │   │   └── websocket.py          # WebSocket handler
│   │   ├── models/                   # Pydantic & DB models
│   │   ├── services/                 # Business logic
│   │   └── db/                       # Database connections & migrations
│   ├── requirements.txt
│   └── Dockerfile
│
├── ml/                               # Machine Learning module
│   ├── features/                     # Feature engineering
│   ├── models/                       # LSTM, Prophet, Isolation Forest
│   ├── explainability/               # SHAP, LIME, NL generator
│   ├── training/                     # Training scripts
│   ├── inference/                    # Real-time inference engine
│   └── artifacts/                    # Saved models & scalers
│
├── agents/                           # LangGraph AI Agents
│   ├── graph/                        # State machine definition
│   ├── tools/                        # Terraform, K8s, GitHub tools
│   ├── templates/                    # Jinja2 IaC templates
│   └── prompts/                      # Agent system prompts
│
├── rag/                              # RAG Assistant
│   ├── indexer/                      # Document loading & chunking
│   ├── retriever/                    # Dense, sparse, hybrid retrieval
│   ├── generator/                    # LLM answer generation
│   └── data/                         # Knowledge base documents
│
├── simulator/                        # Cloud Infrastructure Simulator
│   ├── generator.py                  # Metric data generator
│   └── scenarios/                    # Pre-built scenarios
│
├── frontend/                         # Next.js Dashboard
│   ├── src/
│   │   ├── app/                      # Pages (dashboard, metrics, etc.)
│   │   ├── components/               # UI components
│   │   ├── hooks/                    # Custom React hooks
│   │   └── lib/                      # API client & utilities
│   ├── package.json
│   └── Dockerfile
│
├── docker-compose.yml                # Full stack orchestration
├── docker-compose.dev.yml            # Development overrides
├── .github/workflows/                # CI/CD pipelines
├── docs/                             # Documentation
├── tests/                            # Unit, integration, e2e tests
├── IMPLEMENTATION_PLAN.md            # Detailed implementation plan
└── README.md                         # This file
```

---

## Getting Started

### Prerequisites

- **Python 3.11+**
- **Node.js 20+**
- **Docker & Docker Compose**
- **Git**
- (Optional) OpenAI API key for GPT-4 features
- (Optional) GitHub personal access token for PR automation

### Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/cloudpulse-ai.git
cd cloudpulse-ai

# Copy environment variables
cp .env.example .env
# Edit .env with your API keys and configuration

# Start all services with Docker Compose
docker-compose up -d

# The application will be available at:
# Dashboard:  http://localhost:3000
# API:        http://localhost:8000
# API Docs:   http://localhost:8000/docs
```

### Running the Project

```bash
# Start with simulated cloud metrics
docker-compose up -d

# Start the simulator in "traffic spike" mode
docker-compose exec simulator python generator.py --scenario traffic_spike

# View logs
docker-compose logs -f backend

# Run tests
docker-compose exec backend pytest tests/
```

### Running without Docker (Development)

```bash
# Backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev

# ML Service
cd ml
pip install -r requirements.txt
python -m inference.engine

# Simulator
cd simulator
python generator.py --scenario normal
```

---

## API Reference

### Core Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/metrics` | Ingest a batch of metrics |
| `GET` | `/api/v1/metrics/{service}` | Query latest metrics for a service |
| `GET` | `/api/v1/metrics/{service}/history` | Historical metrics with time range & aggregation |
| `GET` | `/api/v1/predictions/{service}` | Get latest ML predictions |
| `POST` | `/api/v1/predictions/forecast` | Request an on-demand forecast |
| `GET` | `/api/v1/alerts` | List active alerts (filterable by severity) |
| `PUT` | `/api/v1/alerts/{id}/acknowledge` | Acknowledge an alert |
| `GET` | `/api/v1/alerts/{id}/explanation` | Get full AI explanation |
| `GET` | `/api/v1/costs/summary` | Current cost overview |
| `GET` | `/api/v1/costs/recommendations` | Active cost optimization recommendations |
| `POST` | `/api/v1/costs/recommendations/{id}/apply` | Apply a recommendation |
| `POST` | `/api/v1/agents/trigger` | Manually trigger the agent workflow |
| `GET` | `/api/v1/agents/runs` | List agent execution history |
| `GET` | `/api/v1/agents/runs/{id}` | Get details of a specific agent run |
| `POST` | `/api/v1/rag/chat` | Send a message to the RAG assistant |
| `GET` | `/api/v1/rag/chat/{session}/history` | Retrieve chat session history |
| `POST` | `/api/v1/rag/index` | Trigger document re-indexing |
| `WS` | `/ws/metrics` | Real-time metric stream |
| `WS` | `/ws/alerts` | Real-time alert stream |

### Authentication

All endpoints (except `/api/v1/auth/*`) require a valid JWT token:
```
Authorization: Bearer <token>
```

---

## Database Design

CloudPulse uses two database systems:

### TimescaleDB — Time-Series Metrics

Metrics are stored in a hypertable for extremely fast time-range queries:

```sql
CREATE TABLE metrics (
    time        TIMESTAMPTZ NOT NULL,
    service     TEXT NOT NULL,
    instance_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    value       DOUBLE PRECISION NOT NULL,
    tags        JSONB DEFAULT '{}'
);

-- Continuous aggregates for dashboard performance
CREATE MATERIALIZED VIEW metrics_5m AS
SELECT time_bucket('5 min', time) AS bucket,
       service, metric_name,
       avg(value), max(value), min(value), count(*)
FROM metrics
GROUP BY bucket, service, metric_name;
```

### PostgreSQL — Application Data

- **alerts** — Active and historical alerts with explanations
- **predictions** — ML prediction results with confidence scores
- **agent_runs** — Agent execution history, generated code, PR URLs
- **cost_recommendations** — Cost optimization suggestions with savings estimates
- **chat_sessions** & **chat_messages** — RAG conversation history
- **users** — Authentication and authorization

---

## ML Models & Algorithms

| Model | Type | Use Case | Key Parameters |
|---|---|---|---|
| LSTM | Supervised (regression) | Time-series forecasting | 2 layers, 128 units, dropout 0.2, lookback 60 |
| Prophet | Supervised (additive) | Baseline forecasting | Daily + weekly seasonality, auto changepoints |
| Isolation Forest | Unsupervised | Anomaly detection | n_estimators=100, contamination=0.05 |
| Z-score | Statistical | Real-time outlier detection | Threshold: 3σ |
| SHAP | Explainability | Global feature importance | TreeExplainer / DeepExplainer |
| LIME | Explainability | Local instance explanation | 5000 perturbations per sample |

---

## Demo Scenarios

CloudPulse ships with pre-built demo scenarios that can be triggered via the simulator:

| Scenario | What Happens | Expected CloudPulse Response |
|---|---|---|
| **Traffic Spike** | Request rate increases 3x over 20 minutes | Predict CPU exhaustion → Scale horizontally → Create PR |
| **Memory Leak** | Memory usage increases 0.5% per minute | Detect anomaly → Alert with explanation → Recommend pod restart |
| **Cost Anomaly** | Billing jumps 40% due to new large instances | Flag unusual cost → Identify over-provisioned resources → Recommend right-sizing |
| **Pod Crash Loop** | K8s pod restarts 5 times in 10 minutes | Detect via error rate → RAG searches for similar past incidents → Provide fix |
| **Disk Exhaustion** | Disk usage grows steadily toward 95% | Predict full disk in 2 hours → Generate cleanup script → Create PR |

---

## Development Phases

The project is developed in 7 phases over **26 weeks (~6 months)**:

| Phase | Weeks | Focus | Deliverable |
|---|---|---|---|
| **Phase 1** | 1–5 | Foundation & Monitoring | Live dashboard with simulated metrics |
| **Phase 2** | 6–10 | Predictive ML | Working prediction API with anomaly detection |
| **Phase 3** | 11–14 | Cost Optimization | Cost recommendations with savings estimates |
| **Phase 4** | 15–18 | Explainable AI | Natural language explanations on dashboard |
| **Phase 5** | 19–22 | AI Agents | Automated GitHub PR from detected anomaly |
| **Phase 6** | 23–25 | RAG Assistant | Chat interface answering infra questions |
| **Phase 7** | 26 | Integration & Demo | Full autonomous loop demo |

> 📄 See [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) for the complete phased plan with Gantt chart, task breakdowns, database schema, API design, and deployment architecture.

---

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature`
3. Commit your changes: `git commit -m "Add your feature"`
4. Push to the branch: `git push origin feature/your-feature`
5. Open a Pull Request

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

---

<div align="center">

**Built with ❤️ by the CloudPulse AI Team**

*Observe → Predict → Explain → Decide → Act → Verify*

</div>
