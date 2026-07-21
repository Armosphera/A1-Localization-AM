ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG CERTIFICATION_LOCK_SHA256
ARG SERVICE_TREE_SHA256
ARG SELECTION_SHA256
ARG REQUIREMENTS_SHA256

LABEL org.a1-suite.voice-receptionist.certification-lock-sha256=${CERTIFICATION_LOCK_SHA256} \
      org.a1-suite.voice-receptionist.requirements-sha256=${REQUIREMENTS_SHA256} \
      org.a1-suite.voice-receptionist.selection-sha256=${SELECTION_SHA256} \
      org.a1-suite.voice-receptionist.service-tree-sha256=${SERVICE_TREE_SHA256} \
      org.a1-suite.voice-receptionist.value-free="true"

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY packaging/voice_receptionist_linux/requirements.lock /tmp/a1-voice-requirements.lock
RUN python3 -m pip install --disable-pip-version-check --no-cache-dir --require-hashes \
        --requirement /tmp/a1-voice-requirements.lock \
    && rm -f /tmp/a1-voice-requirements.lock

WORKDIR /opt/a1/voice-receptionist
COPY services/a1_voice_receptionist/ /opt/a1/voice-receptionist/
COPY packaging/voice_receptionist_linux/lock.json /opt/a1/linux-cert/lock.json
COPY packaging/voice_receptionist_linux/lock.sha256 /opt/a1/linux-cert/lock.sha256
COPY packaging/voice_receptionist_linux/selection.json /opt/a1/selection/selection.json
COPY packaging/voice_receptionist_linux/selection.sha256 /opt/a1/selection/selection.sha256

RUN test -x /usr/local/bin/python3 \
    && if [ ! -e /usr/bin/python3 ]; then ln -s /usr/local/bin/python3 /usr/bin/python3; fi \
    && chmod 0755 /opt/a1/voice-receptionist/bin/a1-voice-receptionist \
    && find /opt/a1/voice-receptionist -type d -exec chmod 0755 {} + \
    && find /opt/a1/voice-receptionist -type f ! -path '/opt/a1/voice-receptionist/bin/a1-voice-receptionist' \
        -exec chmod 0644 {} + \
    && chmod 0644 /opt/a1/linux-cert/lock.json /opt/a1/linux-cert/lock.sha256 \
        /opt/a1/selection/selection.json /opt/a1/selection/selection.sha256

USER 10001:10001
ENTRYPOINT ["/opt/a1/voice-receptionist/bin/a1-voice-receptionist", "--emit-linux-runtime-receipt", "--service-root", "/opt/a1/voice-receptionist", "--lock", "/opt/a1/linux-cert/lock.json", "--lock-digest", "/opt/a1/linux-cert/lock.sha256", "--selection", "/opt/a1/selection/selection.json", "--selection-digest", "/opt/a1/selection/selection.sha256"]
