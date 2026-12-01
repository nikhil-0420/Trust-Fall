# Multi-platform production container for Trust Fall Arena API
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    USE_MOCKS=1 \
    PORT=8000

WORKDIR /app

# Create unprivileged application user
RUN useradd -m -u 1000 appuser

# Install Python requirements
COPY requirements/base.txt requirements/arena_api.txt requirements/agents.txt requirements/
RUN pip install --no-cache-dir -r requirements/base.txt -r requirements/arena_api.txt -r requirements/agents.txt

# Copy application code and seed benchmark artifacts (for persistent volume mounts)
COPY . /app
RUN mkdir -p /app/seed_data/events /app/seed_data/reports && \
    cp /app/data/results.json /app/seed_data/results.json && \
    cp /app/data/p2_contagion_results.json /app/seed_data/p2_contagion_results.json && \
    cp -r /app/data/events/* /app/seed_data/events/ && \
    cp -r /app/data/reports/* /app/seed_data/reports/ && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "mkdir -p /app/data/events /app/data/reports && cp -f /app/seed_data/results.json /app/data/results.json && cp -f /app/seed_data/p2_contagion_results.json /app/data/p2_contagion_results.json && cp -rf /app/seed_data/events/* /app/data/events/ && cp -rf /app/seed_data/reports/* /app/data/reports/ && uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
