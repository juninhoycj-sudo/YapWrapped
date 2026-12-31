FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY yapwrapped/ yapwrapped/
COPY bot.py ./
RUN mkdir -p /data && chown 10001:10001 /data
ENV YAP_DB=/data/groups.sqlite3
# The mounted volume replaces the build-time /data directory at startup.
CMD ["python","-I","yapwrapped/container_start.py"]
