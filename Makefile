.PHONY: help build up down logs test clean migrate

# Default target
help:
	@echo "Payment Authorization Simulator - Make Commands"
	@echo ""
	@echo "Usage:"
	@echo "  make build      Build Docker containers"
	@echo "  make up         Start the application stack"
	@echo "  make down       Stop the application stack"
	@echo "  make logs       View application logs"
	@echo "  make test       Run test suite"
	@echo "  make migrate    Run database migrations"
	@echo "  make clean      Remove containers and volumes"
	@echo "  make shell      Open shell in app container"
	@echo "  make db-shell   Open PostgreSQL shell"
	@echo ""

# Build containers
build:
	docker compose build

# Start the stack
up:
	docker compose up -d
	@echo "Application starting..."
	@echo "API will be available at http://localhost:8000"
	@echo "API docs at http://localhost:8000/docs"

# Stop the stack
down:
	docker compose down

# View logs
logs:
	docker compose logs -f

# Run tests
test:
	docker compose exec app pytest -v

# Run database migrations
migrate:
	docker compose exec app alembic upgrade head

# Create a new migration
migration:
	@read -p "Migration message: " msg; \
	docker compose exec app alembic revision --autogenerate -m "$$msg"

# Clean everything
clean:
	docker compose down -v
	@echo "All containers and volumes removed"

# Open shell in app container
shell:
	docker compose exec app bash

# Open PostgreSQL shell
db-shell:
	docker compose exec db psql -U postgres -d payment_sim

# Check health
health:
	@echo "Checking application health..."
	@curl -s http://localhost:8000/health | python3 -m json.tool
	@echo ""
	@echo "Checking database health..."
	@curl -s http://localhost:8000/health/db | python3 -m json.tool
