FROM python:3.12-slim
ENV MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 PYTHONUNBUFFERED=1 TZ=Asia/Kolkata IAT_DATA=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py *.json *.json.gz *.npz ./
COPY web ./web
CMD ["sh","-c","exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
