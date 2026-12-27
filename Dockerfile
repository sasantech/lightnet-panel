FROM python:3.12-slim AS base
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001 /data
COPY fetch_assets.py .
RUN python fetch_assets.py
ENV PYTHONDONTWRITEBYTECODE=1
FROM base AS browser
RUN apt-get update && apt-get install -y chromium fonts-dejavu && pip install playwright
FROM base AS panel
COPY *.py .
COPY templates templates
COPY static static
USER 10001
CMD ["gunicorn","--bind=0.0.0.0:8000","--timeout=120","app:app"]
FROM panel AS personal
COPY benchmark/service/lightnet-link /app/lightnet-link
COPY benchmark/service/control.py benchmark/service/backpack_exec.py benchmark/service/native.py benchmark/service/*.service /app/benchmark/service/
USER root
RUN mkdir /ipc && chown 10001 /ipc
USER 10001
FROM panel AS default
