# Factory dashboard: Python stdlib backend (read-only API + SSE) serving the
# static frontend. No pip dependencies.
#
# Live factory state is mounted at /data (jobs/, loop/, retro/), never baked in
# and never served raw: only /api/* and the four frontend files are reachable.
#
#   docker compose up                       # real jobs,  http://localhost:8000/
#   docker compose --profile demo up demo   # fake jobs,  http://localhost:8001/
FROM python:3.13-alpine

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN adduser -D -H -u 10001 factory && mkdir /data && chown factory /data
WORKDIR /app
COPY dashboard/backend/server.py dashboard/backend/sim.py backend/
COPY dashboard/frontend/ frontend/

USER factory
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"

ENTRYPOINT ["python3", "/app/backend/server.py", "--host", "0.0.0.0", "--port", "8000", "--data", "/data"]
