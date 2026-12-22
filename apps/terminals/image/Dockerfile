FROM ghcr.io/open-webui/open-terminal:0.19.4-openshift@sha256:0e8e68594b17022b8ad6a785ee8974496ce66bcdef83d851a656e5fc86b7f7ba

USER 0

# Keep the OpenShift image's non-root runtime while installing tools at build time.
RUN apt-get update \
  && apt-get install -y --no-install-recommends dnsutils iputils-ping nodejs npm openssh-client vim \
  && npm install --global @openai/codex@0.177.4 @opencode/cli@2.5.1 \
  && npm cache clean --force \
  && rm -rf /var/lib/apt/lists/*

USER 1001
