ARG BASE_IMAGE=python:3.12.11-slim-bookworm@sha256:519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7
FROM ${BASE_IMAGE}

ARG UNIXODBC_VERSION=2.3.11-2+deb12u1
ARG TDSODBC_VERSION=1.3.17+ds-2
ARG CERTIFICATION_LOCK_SHA256
ARG CONNECTOR_TREE_SHA256

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        "tdsodbc=${TDSODBC_VERSION}" \
        "unixodbc=${UNIXODBC_VERSION}" \
    && rm -rf /var/lib/apt/lists/*

COPY packaging/armsoft_linux_cert/requirements.lock /opt/a1/linux-cert/requirements.lock

RUN python -m pip install --no-cache-dir --require-hashes \
        -r /opt/a1/linux-cert/requirements.lock \
    && groupadd --gid 10001 a1cert \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /tmp --shell /usr/sbin/nologin a1cert

WORKDIR /opt/a1
COPY --chown=10001:10001 connectors/a1_armsoft_mirror /opt/a1/connector
COPY --chown=10001:10001 packaging/armsoft_linux_cert/lock.json /opt/a1/linux-cert/lock.json
COPY --chown=10001:10001 packaging/armsoft_linux_cert/lock.sha256 /opt/a1/linux-cert/lock.sha256

ENV HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/opt/a1/connector \
    PYTHONUNBUFFERED=1

LABEL org.a1-suite.armsoft.certification-lock-sha256="${CERTIFICATION_LOCK_SHA256}" \
      org.a1-suite.armsoft.connector-tree-sha256="${CONNECTOR_TREE_SHA256}" \
      org.a1-suite.armsoft.value-free="true"

USER 10001:10001
ENTRYPOINT ["python", "-m", "a1_armsoft_mirror.linux_certification", "--emit-runtime-receipt"]
