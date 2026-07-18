ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG CERTIFICATION_LOCK_SHA256
ARG SERVICE_TREE_SHA256

LABEL org.a1-suite.copilot.certification-lock-sha256=${CERTIFICATION_LOCK_SHA256} \
      org.a1-suite.copilot.service-tree-sha256=${SERVICE_TREE_SHA256} \
      org.a1-suite.copilot.value-free="true"

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /opt/a1/gateway
COPY services/a1_copilot_gateway/ /opt/a1/gateway/
COPY packaging/copilot_linux_cert/lock.json /opt/a1/linux-cert/lock.json
COPY packaging/copilot_linux_cert/lock.sha256 /opt/a1/linux-cert/lock.sha256

RUN test -x /usr/local/bin/python3 \
    && if [ ! -e /usr/bin/python3 ]; then ln -s /usr/local/bin/python3 /usr/bin/python3; fi \
    && chmod 0755 /opt/a1/gateway/bin/a1-copilot-gateway \
    && find /opt/a1/gateway -type d -exec chmod 0755 {} + \
    && find /opt/a1/gateway -type f ! -path '/opt/a1/gateway/bin/a1-copilot-gateway' -exec chmod 0644 {} + \
    && chmod 0644 /opt/a1/linux-cert/lock.json /opt/a1/linux-cert/lock.sha256

USER 10001:10001
ENTRYPOINT ["/opt/a1/gateway/bin/a1-copilot-gateway", "--emit-linux-runtime-receipt", "--service-root", "/opt/a1/gateway", "--lock", "/opt/a1/linux-cert/lock.json", "--lock-digest", "/opt/a1/linux-cert/lock.sha256"]
