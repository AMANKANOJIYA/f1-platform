FROM python:3.11-slim

WORKDIR /app

# System deps for fastf1 (numpy, matplotlib transitive deps)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install --no-cache-dir -e .

COPY . .

# FastF1 cache volume is mounted at runtime via docker-compose.
# Alembic migration runs before uvicorn so the schema is always up-to-date.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8002"]
