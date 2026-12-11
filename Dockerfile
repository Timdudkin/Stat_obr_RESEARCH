FROM python:3.12-slim
WORKDIR /app
ENV PYTHONPATH=/app/backend \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STOBR_DATA_DIR=/tmp/statobr-smoke \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1
COPY backend/requirements.txt /app/backend/requirements.txt
RUN python -m pip install --no-cache-dir -r /app/backend/requirements.txt && python -m pip check
COPY backend /app/backend
COPY frontend/dist /app/frontend/dist
COPY version.json cloud_smoke.py cloud_web.py cloud_entry.py /app/
RUN useradd --uid 10001 --create-home statobr
CMD ["python", "cloud_entry.py"]
