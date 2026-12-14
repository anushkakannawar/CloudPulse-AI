FROM python:3.11-slim
WORKDIR /app
COPY agents/requirements.txt agents/
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/app/ app/
COPY agents/ agents/
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
