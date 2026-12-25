# The cloud's copy of Everyword. The dictionary and the words are on the disk at /data, not in here.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY dictionary/engine dictionary/engine
COPY learning learning
COPY web web
# A practice day ends at 4 in the morning in this time zone.
ENV PYTHONPATH=/app:/app/dictionary/engine PYTHONUNBUFFERED=1 XDG_DATA_HOME=/data TZ=Asia/Kolkata EVERYWORD_PORT=10000
CMD ["python", "-m", "web.cloud"]
