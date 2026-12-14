FROM ml_runtime
WORKDIR /workspace
COPY requirements.txt /tmp/rag-requirements.txt
RUN pip install --no-cache-dir -r /tmp/rag-requirements.txt
RUN --mount=type=bind,source=.,target=/build python /build/fetch_models.py --cache /build/model-cache
ENV HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false ANONYMIZED_TELEMETRY=false
COPY server.py rag/server.py
CMD ["uvicorn","rag.server:app","--host","0.0.0.0","--port","8003"]
