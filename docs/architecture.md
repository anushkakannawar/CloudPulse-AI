# Running architecture

```mermaid
flowchart LR
    S[Telemetry simulator] --> API[FastAPI]
    B[Billing simulator] --> API
    API --> R[Redis Streams]
    R --> W[Ingestion worker]
    W --> DB[(TimescaleDB)]
    W --> WS[Redis Pub/Sub]
    WS --> API
    M[Monitor] --> DB
    M --> ML[CPU inference service]
    M --> G[LangGraph proposals]
    API --> ML
    API --> G
    G --> DB
    G --> GH[Optional GitHub draft PR]
    API --> DB
    API --> K[Chroma + BM25 + cross-encoder]
    API --> L[Optional language model]
    UI[Next.js dashboard] --> API
```

## Ingestion and forecasting

The API validates metric batches before adding them to a Redis stream. A consumer group writes the observations to a Timescale hypertable and publishes the persisted readings to WebSocket clients. The worker can reclaim unacknowledged batches. The sample key makes database writes idempotent. Time-bucket aggregates serve historical service queries. The API and monitor share the application database and run numbered migrations under a database advisory lock.

The prediction endpoint uses completed UTC minutes of CPU, memory and request rate. Its primary model is Prophet during warm-up and a trained LSTM after 60 consecutive minutes. Isolation Forest uses metric level, rolling mean and change. Statistical checks add Z-score and IQR signals. The monitor examines recently active service/instance pairs, records its last processed minute and retains the history and model version that triggered each alert. An escalation creates a high-severity alert with its own evidence. Repeated restarts use the counter increase across six consecutive completed buckets.

Forecast explanations evaluate each input-signal group against a median reference and compute its exact Shapley contribution to the 30-minute prediction. LIME approximates the forest anomaly score around the observation and reports its local fit. The assistant or operator can retrieve the stored evidence after recovery.

## Billing and remediation

The billing ingestion key is service, resource and UTC hour. Compute, storage and data transfer use separate illustrative prices. Recommendations require complete observation windows and estimate a 730-hour month. Idle compute takes precedence over right-sizing for the same instance. An hourly transfer spike compares spend with the preceding 168 hours. Review requests persist separately from the ledger.

The monitor proposes Kubernetes changes for high-severity alerts. Operators can request a Terraform proposal. The graph selects a template or records an investigation-only decision. GitHub publication uses a deterministic branch per run and a locked database row. The verifier requires a recorded deployment, fresh observations and a new model result. A verified run retains the successful evidence. The system does not execute Terraform or apply Kubernetes manifests.

## Knowledge and storage

The indexer reads UTF-8 documents under the mounted corpus, chunks them into 960-character passages at 800-character intervals, and uses a content digest to identify the index. MiniLM embeddings are stored in persistent Chroma. BM25 and dense results are fused by reciprocal rank and reranked with TinyBERT. At most three indexed passages are returned. Optional service context adds the most recent alert snapshot. Postgres stores chat turns, excerpts, retrieval scores, generator and feedback.

TimescaleDB, Redis, Chroma and optional Ollama models use named Docker volumes. The inference and retrieval models are packaged into images. GitHub and language model credentials are optional. [Compose services](../docker-compose.yml) · [API reference](api-reference.md)
