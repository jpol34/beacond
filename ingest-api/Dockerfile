FROM node:22-slim AS frontend-build

WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ .
RUN npm run build

FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

EXPOSE 8000

# Railway injects PORT and routes/healthchecks against its value -- a
# hardcoded port here can silently drift from whatever PORT Railway
# assigns (see docs.railway.com/deployments/healthchecks), causing
# "Application failed to respond" even though the container looks healthy
# in its own logs. ${PORT:-8000} keeps `docker compose up` (no PORT set)
# working unchanged while honoring Railway's assignment in production.
CMD ["sh", "-c", "python migrate.py && uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
