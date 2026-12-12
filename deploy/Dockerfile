FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LF_SYNC_DB=/data/sync.sqlite3

# An optional build-time CA bundle supports networks using a private certificate authority.
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    python -m pip install --cert /etc/ssl/certs/ca-certificates.crt --no-cache-dir --disable-pip-version-check \
        fastapi==0.141.1 pydantic==2.13.4 uvicorn==0.52.1 \
    && install -d -m 0700 -o 10001 -g 10001 /data

WORKDIR /app
COPY --chmod=0444 sync_server.py ./
USER 10001:10001
EXPOSE 8200
HEALTHCHECK --interval=20s --timeout=5s --start-period=5s \
    CMD ["python", "-c", "import http.client,json; c=http.client.HTTPConnection('127.0.0.1',8200,timeout=3); c.request('GET','/sync/health'); r=c.getresponse(); raise SystemExit(0 if r.status==200 and json.load(r).get('ok') is True else 1)"]
CMD ["uvicorn", "sync_server:app", "--host", "0.0.0.0", "--port", "8200", "--workers", "1", "--no-access-log"]
