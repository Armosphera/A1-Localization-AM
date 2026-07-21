ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG CERTIFICATION_LOCK_SHA256
ARG RUNTIME_TREE_SHA256

LABEL org.a1-suite.whatsapp.certification-lock-sha256=${CERTIFICATION_LOCK_SHA256} \
      org.a1-suite.whatsapp.runtime-tree-sha256=${RUNTIME_TREE_SHA256} \
      org.a1-suite.whatsapp.value-free="true"

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/a1/agent:/opt/a1/whatsapp

WORKDIR /opt/a1
COPY packaging/whatsapp_linux_cert/requirements.lock /opt/a1/linux-cert/requirements.lock
RUN python3 -m pip install \
        --disable-pip-version-check \
        --no-cache-dir \
        --only-binary=:all: \
        --require-hashes \
        --requirement /opt/a1/linux-cert/requirements.lock

COPY services/a1_agent/ /opt/a1/agent/
COPY services/a1_whatsapp_bridge/ /opt/a1/whatsapp/
COPY packaging/whatsapp_linux_cert/lock.json /opt/a1/linux-cert/lock.json
COPY packaging/whatsapp_linux_cert/lock.sha256 /opt/a1/linux-cert/lock.sha256

RUN chmod 0755 /opt/a1/agent/bin/a1-agent /opt/a1/whatsapp/bin/a1-whatsapp-bridge \
    && find /opt/a1/agent /opt/a1/whatsapp -type d -exec chmod 0755 {} + \
    && find /opt/a1/agent /opt/a1/whatsapp -type f ! -path '*/bin/a1-agent' ! -path '*/bin/a1-whatsapp-bridge' -exec chmod 0644 {} + \
    && chmod 0644 /opt/a1/linux-cert/lock.json /opt/a1/linux-cert/lock.sha256 /opt/a1/linux-cert/requirements.lock \
    && find /opt/a1 -type d -name __pycache__ -prune -exec rm -rf {} +

USER 10001:10001
ENTRYPOINT ["/opt/a1/whatsapp/bin/a1-whatsapp-bridge", "emit-linux-runtime-receipt", "--bridge-root", "/opt/a1/whatsapp", "--agent-root", "/opt/a1/agent", "--lock", "/opt/a1/linux-cert/lock.json", "--lock-digest", "/opt/a1/linux-cert/lock.sha256", "--requirements", "/opt/a1/linux-cert/requirements.lock"]
