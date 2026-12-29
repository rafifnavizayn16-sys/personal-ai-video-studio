FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /var/data/uploads /var/data/outputs
ENV DATA_DIR=/var/data
EXPOSE 3000
CMD ["sh", "-c", "exec gunicorn --workers 1 --threads 4 --timeout 1200 --access-logfile - --error-logfile - --bind 0.0.0.0:${PORT:-3000} app:app"]
