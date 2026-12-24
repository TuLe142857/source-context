.DEFAULT_GOAL := help

IMAGE_PREFIX ?= ghcr.io/tule142857/source-context/sandbox

.PHONY: build-sandbox
build-sandbox: build-sandbox-python build-sandbox-node

.PHONY: build-sandbox-python
build-sandbox-python:
	docker build -f python.Dockerfile -t $(IMAGE_PREFIX)/python310:latest  --build-arg PY_VERSION=3.10 .
	docker build -f python.Dockerfile -t $(IMAGE_PREFIX)/python311:latest  --build-arg PY_VERSION=3.11 .
	docker build -f python.Dockerfile -t $(IMAGE_PREFIX)/python312:latest  --build-arg PY_VERSION=3.12 .
	docker build -f python.Dockerfile -t $(IMAGE_PREFIX)/python313:latest  --build-arg PY_VERSION=3.13 .
	docker build -f python.Dockerfile -t $(IMAGE_PREFIX)/python314:latest  --build-arg PY_VERSION=3.14 .


.PHONY: build-sandbox-node
build-sandbox-node:
	docker build -f node.Dockerfile -t $(IMAGE_PREFIX)/node22:latest --build-arg NODE_VERSION=22 .
	docker build -f node.Dockerfile -t $(IMAGE_PREFIX)/node24:latest --build-arg NODE_VERSION=24 .

.PHONY: help
help:
	@echo "Usage: make <target> [IMAGE_PREFIX=$(IMAGE_PREFIX)]"
	@echo ""
	@echo "Targets:"
	@echo "  build-sandbox          Build all Python and Node.js sandbox images"
	@echo "  build-sandbox-python   Build Python 3.10-3.14 sandbox images"
	@echo "  build-sandbox-node     Build Node.js 22 and 24 sandbox images"
	@echo "  help                   Show this help message"