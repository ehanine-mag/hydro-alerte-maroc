FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
COPY requirements-nowcast.txt .
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements-nowcast.txt
COPY nowcasting ./nowcasting
COPY nowcast_api.py .
EXPOSE 8000
CMD ["uvicorn", "nowcast_api:app", "--host", "0.0.0.0", "--port", "8000"]
