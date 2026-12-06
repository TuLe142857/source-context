
ARG PY_VERSION="3.15"
FROM python:${PY_VERSION}-bookworm

# Install Node.js 22
RUN apt-get update && apt-get install -y \
    curl \
    ca-certificates \
    gnupg \
 && mkdir -p /etc/apt/keyrings \
 && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
    | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
 && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_22.x nodistro main" \
    > /etc/apt/sources.list.d/nodesource.list \
 && apt-get update \
 && apt-get install -y nodejs \
 && rm -rf /var/lib/apt/lists/*

# Install SCIP Python CLI
RUN npm install -g @sourcegraph/scip-python

# Max V8 heap (MB) for the Node-based SCIP indexer. Large projects run out of memory
# with Node's default heap. Override at build time: --build-arg NODE_HEAP_MB=12288
# or at run time: docker run -e NODE_OPTIONS=--max-old-space-size=12288 ...
ARG NODE_HEAP_MB=8192
ENV NODE_OPTIONS="--max-old-space-size=${NODE_HEAP_MB}"

RUN mkdir -p /sandbox/projects
RUN mkdir -p /sandbox/output

CMD ["/bin/bash"]