FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY fonts/ fonts/
COPY awards.py groups.py signals_v2.py bot.py telegram_api.py cards.py stats.py offline.html ./
RUN mkdir -p /data && chown 10001:10001 /data
ENV YAP_DB=/data/groups.sqlite3
USER 10001:10001
CMD ["python","bot.py"]
