# 1. Build the screens
FROM node:22-slim AS screens
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2. The app: one container for the API, the screens and the background worker
FROM python:3.13-slim
WORKDIR /clem/backend
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# To add Amazon Chronos (about 1 GB more): docker compose build --build-arg WITH_CHRONOS=1
ARG WITH_CHRONOS=0
COPY backend/requirements-chronos.txt ./
RUN if [ "$WITH_CHRONOS" = "1" ]; then \
      pip install --no-cache-dir -r requirements-chronos.txt --extra-index-url https://download.pytorch.org/whl/cpu; \
    fi

COPY backend/ ./
COPY --from=screens /build/dist /clem/frontend/dist
RUN useradd --create-home clem
USER clem
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# One worker only: CLEM makes one change at a time, and that rule lives inside the process.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
