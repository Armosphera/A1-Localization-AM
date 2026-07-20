# Optional A1 transcript guard. The model artifact is mounted separately and
# is never baked into the image.
FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de
WORKDIR /app
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --requirement /tmp/requirements.txt
COPY guard.py server.py __init__.py VERSION /app/
RUN chmod 0444 /app/guard.py /app/server.py /app/__init__.py /app/VERSION
ENV A1_STT_GUARD_BIND=0.0.0.0 \
    A1_STT_GUARD_PORT=8093 \
    A1_STT_GUARD_PRELOAD=1
EXPOSE 8093
USER nobody
CMD ["python", "/app/server.py"]
