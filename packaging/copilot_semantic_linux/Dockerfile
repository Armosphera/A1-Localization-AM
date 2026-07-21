ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG TARGETARCH
ARG CERTIFICATION_LOCK_SHA256
ARG MODEL_LOCK_SHA256
ARG REQUIREMENTS_SHA256

LABEL org.a1-suite.ate2.certification-lock-sha256=${CERTIFICATION_LOCK_SHA256} \
      org.a1-suite.ate2.model-lock-sha256=${MODEL_LOCK_SHA256} \
      org.a1-suite.ate2.requirements-sha256=${REQUIREMENTS_SHA256} \
      org.a1-suite.ate2.production-enabled="false"

ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    OMP_NUM_THREADS=4 \
    MKL_NUM_THREADS=4 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY packaging/copilot_semantic_linux/requirements.linux-${TARGETARCH}.lock.txt /tmp/requirements.lock
RUN python3 -m pip install --disable-pip-version-check --no-cache-dir --require-hashes \
        --requirement /tmp/requirements.lock \
    && rm -f /tmp/requirements.lock

WORKDIR /opt/a1
COPY rag/__init__.py /opt/a1/rag/__init__.py
COPY rag/engine/__init__.py /opt/a1/rag/engine/__init__.py
COPY rag/engine/ate2_semantic_retrieval.py /opt/a1/rag/engine/ate2_semantic_retrieval.py
COPY rag/engine/legal_rag_engine.py /opt/a1/rag/engine/legal_rag_engine.py
COPY rag/fixtures/legal_corpus_v1 /opt/a1/rag/fixtures/legal_corpus_v1
COPY data/governance/ate2_legal_semantic_lock_v1.json /opt/a1/data/governance/ate2_legal_semantic_lock_v1.json
COPY data/governance/legal_rag_source_policy_v1.json /opt/a1/data/governance/legal_rag_source_policy_v1.json
COPY scripts/ate2_linux_runtime_probe.py /opt/a1/scripts/ate2_linux_runtime_probe.py
COPY packaging/copilot_semantic_linux/lock.json /opt/a1/linux-cert/lock.json
COPY packaging/copilot_semantic_linux/lock.sha256 /opt/a1/linux-cert/lock.sha256

RUN find /opt/a1 -type d -exec chmod 0755 {} + \
    && find /opt/a1 -type f -exec chmod 0444 {} + \
    && chmod 0555 /opt/a1/scripts/ate2_linux_runtime_probe.py

USER 10001:10001
ENTRYPOINT ["python3", "/opt/a1/scripts/ate2_linux_runtime_probe.py"]
