FROM python:3.12-slim

WORKDIR /app
COPY requirements-ingest.txt .
RUN pip install --no-cache-dir -r requirements-ingest.txt
COPY ingest ./ingest
COPY eval ./eval

ENV PYTHONUNBUFFERED=1
EXPOSE 3000
CMD ["python", "-m", "ingest.webapp"]
