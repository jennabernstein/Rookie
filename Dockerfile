# Rookie v2: one container serves the API (/api/*) and the React app (everything else).

# 1. Build the frontend.
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# 2. The Python API, with the built frontend copied in.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt ./
COPY api/requirements.txt api/
RUN pip install --no-cache-dir -r api/requirements.txt
COPY engine/ engine/
COPY data/ data/
COPY api/ api/
COPY --from=web /web/dist web/dist

# Apply database migrations (a no-op once applied), then serve.
# --proxy-headers: the host's load balancer sits in front, so read the visitor's IP
# from X-Forwarded-For; otherwise every visitor shares one usage cap.
CMD python -m api.db migrate && \
    uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips="*"
