SHELL := /bin/bash
.DEFAULT_GOAL := help

BACKEND_DIR := backend
FRONTEND_DIR := frontend
VENV := $(BACKEND_DIR)/.venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
COMPOSE_CMD := $(shell if command -v docker >/dev/null 2>&1; then echo "docker compose"; elif command -v podman-compose >/dev/null 2>&1; then echo "podman-compose"; else echo "docker compose"; fi)
COMPOSE := $(COMPOSE_CMD) $(if $(wildcard $(BACKEND_DIR)/.env),--env-file $(BACKEND_DIR)/.env,)

.PHONY: help env install dev dev-backend dev-frontend test test-backend test-frontend \
        docker-build docker-up docker-down docker-logs docker-ps demo

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

env: ## Create backend/.env and frontend/.env from the examples if missing
	@test -f $(BACKEND_DIR)/.env || cp $(BACKEND_DIR)/.env.example $(BACKEND_DIR)/.env
	@test -f $(FRONTEND_DIR)/.env || cp $(FRONTEND_DIR)/.env.example $(FRONTEND_DIR)/.env
	@echo "Environment files are ready. Edit backend/.env to add API keys if needed."

install: env ## Install backend and frontend dependencies
	cd $(BACKEND_DIR) && python3 -m venv .venv && $(abspath $(PIP)) install -r requirements.txt
	cd $(FRONTEND_DIR) && npm ci

dev: env ## Run backend and frontend together
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend: env ## Run FastAPI on http://localhost:8000
	cd $(BACKEND_DIR) && $(abspath $(VENV))/bin/uvicorn app.main:app --reload --port 8000

dev-frontend: env ## Run Vite on http://localhost:5173
	cd $(FRONTEND_DIR) && npm run dev

test: test-backend test-frontend ## Run backend and frontend tests

test-backend: ## Run pytest
	cd $(BACKEND_DIR) && $(abspath $(PYTHON)) -m pytest

test-frontend: ## Run Vitest
	cd $(FRONTEND_DIR) && npm test

docker-build: env ## Build all container images
	$(COMPOSE) build

docker-up: env ## Build and start db, backend, and frontend
	$(COMPOSE) up --build -d
	@echo "Frontend: http://localhost:8080"
	@echo "API docs: http://localhost:8000/docs"

docker-down: ## Stop containers (the data volume is kept)
	$(COMPOSE) down

docker-logs: ## Follow container logs
	$(COMPOSE) logs -f

docker-ps: ## Show container status
	$(COMPOSE) ps

demo: ## Load the fictional demo patient into a running backend
	curl -fsS -X POST "http://localhost:8000/api/v1/demo/load?accept=true"
	@echo
	@echo "Demo loaded. Open the frontend and select the demo profile."