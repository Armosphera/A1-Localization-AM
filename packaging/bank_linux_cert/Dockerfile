ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG CERTIFICATION_LOCK_SHA256
ARG CONNECTOR_TREE_SHA256

LABEL org.a1-suite.bank.certification-lock-sha256=${CERTIFICATION_LOCK_SHA256} \
      org.a1-suite.bank.connector-tree-sha256=${CONNECTOR_TREE_SHA256} \
      org.a1-suite.bank.provider-off="true"

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/a1/connector

COPY packaging/bank_linux_cert/requirements.lock /tmp/requirements.lock
RUN python -m pip install --no-cache-dir --require-hashes --requirement /tmp/requirements.lock \
    && rm -f /tmp/requirements.lock

WORKDIR /opt/a1/connector
COPY connectors/a1_bank_readonly/ /opt/a1/connector/
COPY packaging/bank_linux_cert/lock.json /opt/a1/linux-cert/lock.json
COPY packaging/bank_linux_cert/lock.sha256 /opt/a1/linux-cert/lock.sha256

RUN find /opt/a1/connector /opt/a1/linux-cert -type d -exec chmod 0755 {} + \
    && find /opt/a1/connector /opt/a1/linux-cert -type f -exec chmod 0644 {} +

USER 10001:10001
ENTRYPOINT ["python", "-m", "a1_bank_readonly.linux_certification", "--emit-runtime-receipt", "--connector-root", "/opt/a1/connector", "--lock", "/opt/a1/linux-cert/lock.json", "--lock-digest", "/opt/a1/linux-cert/lock.sha256"]
