FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "setuptools<81"
COPY . .
ENV PYTHONPATH=/app
COPY --from=adapter *.py /adapter/
CMD ["python", "/adapter/service.py"]
