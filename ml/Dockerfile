FROM python:3.11-slim AS dependencies
ENV PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg
WORKDIR /workspace
COPY ml/requirements-inference.txt ml/
RUN pip install --no-cache-dir torch==2.4.0 --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r ml/requirements-inference.txt

FROM dependencies AS trained
COPY simulator/generator.py simulator/
COPY ml/features/ ml/features/
COPY ml/models/ ml/models/
COPY ml/training/ ml/training/
RUN python -m ml.training.train --output /models

FROM trained
RUN pip install --no-cache-dir lime==0.2.0.1
ENV MODEL_DIR=/models
COPY ml/inference/ ml/inference/
CMD ["uvicorn", "ml.inference.engine:app", "--host", "0.0.0.0", "--port", "8001"]
