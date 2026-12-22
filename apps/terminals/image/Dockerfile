FROM ghcr.io/open-webui/open-terminal:0.19.1-openshift@sha256:0ec344b449d4489aea82adc12d0aa1e9bc0485777153387c1fbcfe15bda701ce

USER 0

# Keep the OpenShift image's non-root runtime while installing tools at build time.
# The build has no controlling terminal, so apt must not use a tty-based debconf frontend.
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
  && apt-get install -y --no-install-recommends dnsutils iputils-ping nodejs npm openssh-client vim \
  && npm install --global @openai/codex@0.177.4 @opencode/cli@2.5.1 \
  && npm cache clean --force \
  && rm -rf /var/lib/apt/lists/*

USER 1001
