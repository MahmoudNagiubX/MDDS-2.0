# Public demo image: React client, Flask API and the three tabular models.
FROM node:24-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
ENV VITE_PUBLIC_DEMO=true
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TRUST_PROXY=true SESSION_COOKIE_SECURE=true
WORKDIR /srv/mdds
COPY requirements-app-inference.txt requirements-demo.txt ./
RUN pip install --no-cache-dir -r requirements-demo.txt
COPY app/ app/
COPY configs/ configs/
COPY run.py ./
COPY scripts/fetch_demo_models.py scripts/
RUN python scripts/fetch_demo_models.py
COPY --from=frontend /src/app/ui/react_dist app/ui/react_dist
RUN useradd --create-home mdds && mkdir -p instance && chown -R mdds instance
USER mdds
EXPOSE 10000
# One worker keeps the sign-in limiter and the model cache in a single process.
CMD ["sh", "-c", "exec gunicorn run:app --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 4 --timeout 60"]
