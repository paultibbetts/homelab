FROM ghcr.io/open-webui/open-terminal:0.19.1-openshift

USER 0

# Keep the OpenShift image's non-root runtime while installing tools at build time.
RUN apt-get update \
  && apt-get install -y --no-install-recommends dnsutils iputils-ping nodejs npm vim \
  && npm install --global @openai/codex@0.177.4 @opencode/cli@2.5.1 \
  && npm cache clean --force \
  && rm -rf /var/lib/apt/lists/*

USER 1001
