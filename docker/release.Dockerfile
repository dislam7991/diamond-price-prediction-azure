ARG BASE_IMAGE=diamond-api:local
FROM ${BASE_IMAGE}
ARG MODEL_VERSION=unknown
# The registry version this release serves. Compare with /model-info at run time.
LABEL org.opencontainers.image.version=$MODEL_VERSION
# Copied as root, so the service user can read the model but not change it.
# The image sets no DIAMOND_MODEL_BUNDLE: the cluster's ConfigMap names the path.
COPY --chmod=0444 model.json model.joblib /models/champion/
# Compile once to reduce cold starts on AKS.
USER root
RUN python -m compileall -q -j 0 /opt/venv/lib /app/src /app/api > /dev/null
USER app
