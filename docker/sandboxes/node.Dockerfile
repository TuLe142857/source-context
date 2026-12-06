ARG NODE_VERSION="24"
FROM node:${NODE_VERSION}-bookworm

# https://github.com/sourcegraph/scip-typescript
RUN npm install -g @sourcegraph/scip-typescript

# Max V8 heap (MB) for the Node-based SCIP indexer. Large projects run out of memory
# with Node's default heap. Override at build time: --build-arg NODE_HEAP_MB=12288
# or at run time: docker run -e NODE_OPTIONS=--max-old-space-size=12288 ...
ARG NODE_HEAP_MB=8192
ENV NODE_OPTIONS="--max-old-space-size=${NODE_HEAP_MB}"

RUN mkdir -p /sandbox/projects
RUN mkdir -p /sandbox/output

CMD ["/bin/bash"]