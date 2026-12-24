.DEFAULT_GOAL := help

# Variables
ENV_FILE_DEV ?= .env.dev
ENV_FILE_PROD ?= .env.prod
OPENAPI_URL ?= http://localhost:8000/openapi.json
OPENAPI_OUT ?= frontend/openapi.json

COMPOSE_DEV = docker compose -f docker-compose.yml -f docker-compose.dev.yml --env-file $(ENV_FILE_DEV)
COMPOSE_PROD = docker compose -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.observability.yml --env-file $(ENV_FILE_PROD)

# ==============================================================================
# DEVELOPMENT COMMANDS
# ==============================================================================
.PHONY: dev-build
dev-build:
	$(COMPOSE_DEV) up -d --build

.PHONY: dev-up
dev-up:
	$(COMPOSE_DEV) up -d

.PHONY: dev-down
dev-down:
	$(COMPOSE_DEV) down

# ==============================================================================
# PRODUCTION COMMANDS
# ==============================================================================
.PHONY: prod-pull
prod-pull:
	$(COMPOSE_PROD) pull
	docker pull ghcr.io/tule142857/source-context/sandbox/python310:latest
#	docker pull ghcr.io/tule142857/source-context/sandbox/python311:latest
#	docker pull ghcr.io/tule142857/source-context/sandbox/python312:latest
#	docker pull ghcr.io/tule142857/source-context/sandbox/python313:latest
#	docker pull ghcr.io/tule142857/source-context/sandbox/python314:latest
#	docker pull ghcr.io/tule142857/source-context/sandbox/node22:latest
	docker pull ghcr.io/tule142857/source-context/sandbox/node24:latest

.PHONY: prod-up
prod-up:
	$(COMPOSE_PROD) up -d

.PHONY: prod-down
prod-down:
	$(COMPOSE_PROD) down

# ==============================================================================
# UTILITY COMMANDS
# ==============================================================================
.PHONY: openapi
openapi:
	@rm -f "$(OPENAPI_OUT).download" "$(OPENAPI_OUT).tmp"
	@curl -fsS "$(OPENAPI_URL)" -o "$(OPENAPI_OUT).download" || \
		{ echo "Failed to fetch $(OPENAPI_URL). Is the backend running? (make dev-up)" >&2; exit 1; }
	@python3 -m json.tool --indent 2 --no-ensure-ascii "$(OPENAPI_OUT).download" "$(OPENAPI_OUT).tmp"
	@mv "$(OPENAPI_OUT).tmp" "$(OPENAPI_OUT)"
	@rm -f "$(OPENAPI_OUT).download"
	@echo "Wrote $(OPENAPI_OUT) from $(OPENAPI_URL)"

# ==============================================================================
# DOCKER SANDBOX BUILD COMMANDS
# ==============================================================================
.PHONY: build-sandbox
build-sandbox:
	$(MAKE) -C docker/sandboxes build-sandbox

.PHONY: help
help:
	@echo "=========================================================================="
	@echo "                   Source Context - Makefile Commands                     "
	@echo "=========================================================================="
	@echo "Development (ENV_FILE_DEV=$(ENV_FILE_DEV)):"
	@echo "  make dev-build       Build images and start the development stack"
	@echo "  make dev-up          Start the development stack in the background"
	@echo "  make dev-down        Stop and remove development containers"
	@echo ""
	@echo "Production (ENV_FILE_PROD=$(ENV_FILE_PROD)):"
	@echo "  make prod-pull       Pull the latest images for the production stack"
	@echo "  make prod-up         Start the production stack (with observability)"
	@echo "  make prod-down       Stop and remove production containers"
	@echo ""
	@echo "Utilities:"
	@echo "  make openapi         Fetch OpenAPI schema from $(OPENAPI_URL) to $(OPENAPI_OUT)"
	@echo "  make build-sandbox   Build all SCIP indexer sandbox images locally"
	@echo "  make help            Show this help message"
	@echo "=========================================================================="