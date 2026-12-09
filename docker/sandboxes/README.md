# Dockerfile Sandboxes
- Container Dockerfiles providing sandbox environment to run scip indexer
- Every Dockerfile must:
  - Install language scip indexer
  - Setup language environment(compiler, interpreter, build tool, ...)
  - Create default directories: 
    - /sandbox/projects/
    - /sandbox/output/

## Node heap size
`node.Dockerfile` (scip-typescript) and `python.Dockerfile` (scip-python, also a Node program)
set `NODE_OPTIONS=--max-old-space-size=${NODE_HEAP_MB}`, default `8192` MB.
- Build time: `docker build -f node.Dockerfile --build-arg NODE_HEAP_MB=12288 ...`
- Run time: `docker run -e NODE_OPTIONS=--max-old-space-size=12288 ...` (overrides the image value)
