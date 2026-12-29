FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY doc_platform ./doc_platform
RUN pip install --no-cache-dir . && useradd --uid 10001 --create-home app && mkdir -p /app/data && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "doc_platform.api:app", "--host", "0.0.0.0", "--port", "8000"]
