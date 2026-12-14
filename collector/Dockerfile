FROM python:3.11-slim

WORKDIR /app
COPY collector/requirements.txt collector/
RUN pip install --no-cache-dir -r collector/requirements.txt

COPY collector/ collector/

CMD ["python", "-m", "collector.aws_collector"]

