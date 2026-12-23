# Paper-trading server and dashboard. Live order routing does not exist in this image.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AKHAND_DATA_DIR=/data
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY deploy ./deploy
RUN pip install --no-cache-dir ".[api,marketdata]"
EXPOSE 8000
CMD ["sh", "/app/deploy/start.sh"]
