FROM ghcr.io/open-webui/open-terminal:0.19.4-openshift@sha256:0e8e68594b17022b8ad6a785ee8974496ce66bcdef83d851a656e5fc86b7f7ba

USER 0

# Keep the OpenShift image's non-root runtime while installing tools at build time.
RUN apt-get update \
  && apt-get install -y --no-install-recommends \
    curl dnsutils iputils-ping \
    nodejs npm openssh-client tar vim \
    chromium chromium-sandbox \
    fonts-noto-cjk fonts-noto-color-emoji \
  && npm install --global @openai/codex@0.177.4 @opencode/cli@2.5.1 \
  && npm cache clean --force \
  && rm -rf /var/lib/apt/lists/*

# Install Skillshare system-wide: its default ~/.local/bin would land in
# /root (or be shadowed by the workspace home mount) and need PATH setup.
# Downloaded to a file first so a failed curl cannot pass silently through a pipe.
RUN curl -fsSL https://raw.githubusercontent.com/runkids/skillshare/main/install.sh -o /tmp/skillshare-install.sh \
  && INSTALL_DIR=/usr/local/bin sh /tmp/skillshare-install.sh \
  && rm /tmp/skillshare-install.sh

USER 1001
