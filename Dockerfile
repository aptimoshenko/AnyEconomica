# syntax=docker/dockerfile:1
ARG OPENCODE_BASE_IMAGE=opencode-agent-dev:v.1.0.0
FROM ${OPENCODE_BASE_IMAGE}

# Qt 6 runtime for the minimal headless container. Kept commented until the
# image build is explicitly requested: do not mutate the running host OS.
# USER root
# RUN apt-get update \
#     && apt-get install -y --no-install-recommends \
#        libglib2.0-0 libgl1 libegl1 libfontconfig1 libfreetype6 \
#        libx11-6 libxkbcommon0 libdbus-1-3 libpython3.11 \
#     && rm -rf /var/lib/apt/lists/*
# USER node
