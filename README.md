# Source Context

# Requirements
- build tool: uv, npm
- python: 3.13
- node: 24
- docker

# Quick Start

```shell
# Clone repo
git clone https://github.com/TuLe142857/source-context.git
cd source-context

# Copy the env template and fill in the variables
cp .env.example .env.dev

alias dc="docker compose \
-f docker-compose.yml -f docker-compose.dev.yml \
--env-file .env.dev"

dc up -d --build
```

Using a local Ollama server (define the alias below instead, then run `dc up -d --build`):
```shell
# Without NVIDIA GPU
alias dc="docker compose \
-f docker-compose.yml -f docker-compose.dev.yml \
-f docker-compose.ollama.yml \
--env-file .env.dev"

# With NVIDIA GPU
# Requires the NVIDIA driver and nvidia-container-toolkit installed on the host machine
alias dc="docker compose \
-f docker-compose.yml -f docker-compose.dev.yml \
-f docker-compose.ollama.yml -f docker-compose.ollama.gpu.yml \
--env-file .env.dev"
```

- Backend API: http://localhost:8000
- Frontend: http://localhost:5173

# Setup, build, run
- For development (localhost): [DEVELOPMENT.md](./DEVELOPMENT.md)  
- For production: [DEPLOYMENT.md](./DEPLOYMENT.md)
