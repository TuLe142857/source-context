help:
	@echo "Usage: make TARGET"
	@echo ""
	@echo "TARGET:"
	@echo "  build-sandbox          Build all sandboxes"
	@echo "  build-sandbox-python   Build python sandboxes"
	@echo "  build-sandbox-node     Build node sanboxes"
	@echo "  help                   Show this message"


build-sandbox: build-sandbox-python build-sandbox-node

build-sandbox-python:
	docker build -f python.Dockerfile -t sandbox/python310:latest  --build-arg PY_VERSION=3.10 .
	docker build -f python.Dockerfile -t sandbox/python311:latest  --build-arg PY_VERSION=3.11 .
	docker build -f python.Dockerfile -t sandbox/python312:latest  --build-arg PY_VERSION=3.12 .
	docker build -f python.Dockerfile -t sandbox/python313:latest  --build-arg PY_VERSION=3.13 .
	docker build -f python.Dockerfile -t sandbox/python314:latest  --build-arg PY_VERSION=3.14 .
# 	docker build -f python.Dockerfile -t sandbox/python315:latest  --build-arg PY_VERSION=3.15 .


build-sandbox-node:
	docker build -f node.Dockerfile -t sandbox/node22:latest --build-arg NODE_VERSION=22 .
	docker build -f node.Dockerfile -t sandbox/node24:latest --build-arg NODE_VERSION=24 .

