FROM python:3.13-slim

WORKDIR /app

# Install uv (fast dependency resolver) and minimal build tooling
RUN pip install --no-cache-dir uv

# Copy lockfiles first for better layer caching
COPY pyproject.toml uv.lock ./

# Create venv and install deps
RUN uv sync --frozen

# Copy application code
COPY api ./api
COPY data_parser ./data_parser
COPY scripts ./scripts
COPY README.md ./README.md

EXPOSE 8000

ENV PYTHONUNBUFFERED=1

CMD ["uv", "run", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

