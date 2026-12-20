FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY fastapi_cache_toolkit/ fastapi_cache_toolkit/
COPY examples/ examples/
RUN pip install --no-cache-dir ".[demo,redis]"
USER 10001
CMD ["python","-m","uvicorn","examples.app:app","--host","0.0.0.0"]
