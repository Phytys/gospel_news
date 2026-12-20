FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
WORKDIR /app

COPY apps/api/requirements.runtime.lock ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check --require-hashes \
    --only-binary=:all: -r requirements.runtime.lock && python -m pip check

COPY apps/api/app ./app
COPY apps/api/config ./config
COPY apps/worker/main.py ./worker_main.py
RUN chmod -R a+rX /app
USER 10002:10002
CMD ["python", "/app/worker_main.py"]
