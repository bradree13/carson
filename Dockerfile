# Stage 1: Build React PWA
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python FastAPI + SQLite runtime
FROM python:3.12-slim
WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock README.md ./
COPY backend/ ./backend/
RUN uv sync --frozen --no-dev

COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

ENV CARSON_DB_PATH=/data/carson.db
ENV CARSON_HOST=0.0.0.0
ENV CARSON_PORT=8080

VOLUME ["/data"]
EXPOSE 8080

CMD ["uv", "run", "uvicorn", "carson.main:app", "--host", "0.0.0.0", "--port", "8080"]
