FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
RUN pip install --no-cache-dir fastapi==0.121.3 uvicorn==0.38.0 "psycopg[binary]==3.2.12" argon2-cffi==25.1.0
RUN pip install --no-cache-dir httpx==0.28.1
COPY *.py ./
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8443", "--ssl-keyfile", "/run/secrets/tls_key", "--ssl-certfile", "/run/secrets/tls_cert", "--no-proxy-headers", "--no-access-log", "--limit-concurrency", "32"]
