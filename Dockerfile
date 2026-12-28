FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pipeline ./pipeline
COPY sql ./sql
COPY metrics ./metrics
COPY dashboard ./dashboard
COPY data ./data

RUN mkdir -p sql/schema sql/transformations sql/views metrics dashboard data/raw data/clean data/quarantine data/warehouse \
    && groupadd --system civicpulse \
    && useradd --system --gid civicpulse --create-home civicpulse \
    && chown -R civicpulse:civicpulse /app

USER civicpulse

CMD ["python", "-m", "pipeline"]
