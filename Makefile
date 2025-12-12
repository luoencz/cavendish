.DEFAULT_GOAL := help

COMPOSE ?= docker compose

.PHONY: help
help:
	@printf "%s\n" \
		"Usage:" \
		"  make backend-up        Start backend (Docker)" \
		"  make backend-down      Stop backend (Docker)" \
		"  make backend-rebuild   Rebuild and start backend (Docker)" \
		"  make backend-logs      Tail backend logs (Docker)" \
		"  make backend-sh        Shell into backend container (Docker)" \
		"  make backend-migrate   Apply DB migrations (Docker)" \
		"" \
		"Local dev (uv):" \
		"  make backend-dev       Run backend with auto-reload (local)"

.PHONY: backend-up
backend-up:
	$(COMPOSE) up -d backend

.PHONY: backend-down
backend-down:
	$(COMPOSE) down

.PHONY: backend-rebuild
backend-rebuild:
	$(COMPOSE) up -d --build backend

.PHONY: backend-logs
backend-logs:
	$(COMPOSE) logs -f backend

.PHONY: backend-sh
backend-sh:
	$(COMPOSE) exec backend sh

.PHONY: backend-migrate
backend-migrate:
	$(COMPOSE) run --rm backend uv run alembic upgrade head

.PHONY: backend-dev
backend-dev:
	cd backend && uv run uvicorn cavendish.main:app --reload


