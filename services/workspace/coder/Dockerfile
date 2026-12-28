FROM ghcr.io/coder/coder@sha256:16a783a01a206a836e1fce306786b49f54c75b772aeb0fe98cc95853d033fdb5 AS server
FROM node@sha256:33e98153370617144233984251c9a2cb01784ecedc8dad02f5f79c68ad6c247c
COPY --from=server /opt/coder /usr/local/bin/coder
RUN apt-get update && apt-get install -y --no-install-recommends git openssh-client curl ca-certificates systemd-standalone-tmpfiles && rm -r /var/lib/apt/lists/* \
    && npm install -g --no-fund --no-audit @openai/codex@0.180.0 opencode-ai@1.19.6 \
    && install -d -o node -g node /workspace /workspace/personal /home/node/.agents
USER node
WORKDIR /workspace
ENTRYPOINT ["coder","agent"]
