FROM ghcr.io/open-webui/open-terminal:0.19.3-openshift@sha256:e46d93748a45bd0bf066686e4637b0c5d04eca9d831f241505369f7b5cf05dc8

USER 0

# Keep the OpenShift image's non-root runtime while installing tools at build time.
RUN apt-get update \
  && apt-get install -y --no-install-recommends dnsutils iputils-ping nodejs npm vim \
  && npm install --global @openai/codex@0.177.4 @opencode/cli@2.5.1 \
  && npm cache clean --force \
  && rm -rf /var/lib/apt/lists/*

USER 1001
