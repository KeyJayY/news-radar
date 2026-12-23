FROM node:24-bookworm-slim AS ui
WORKDIR /src
COPY web/package*.json ./
RUN npm ci --no-fund --no-audit
COPY web/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api ./api
COPY --from=ui /src/dist ./web/dist
USER 65532:65532
ENV RADAR_DB=/tmp/radar/news.sqlite
EXPOSE 8080
CMD ["sh", "-c", "exec python -m uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
