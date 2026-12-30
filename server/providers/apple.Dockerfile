FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
COPY LICENSE ./
COPY endpoint/ endpoint/
RUN pip install --no-cache-dir -r endpoint/requirements.txt
ENV PYTHONPATH=/app:/app/endpoint
WORKDIR /app/endpoint
RUN apt-get update && apt-get install -y --no-install-recommends curl 7zip cpio && rm -rf /var/lib/apt/lists/* && command -v 7z
COPY --from=adapter *.py /adapter/
CMD ["python", "/adapter/service.py"]
