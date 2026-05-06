include .env
export

.PHONY: help up down down-clean logs ps psql redis-cli restart bootstrap reset stats-logs test frontend frontend-install frontend-build frontend-logs

help:
	@echo "Available targets:"
	@echo "  make up              - start all services in detached mode"
	@echo "  make down            - stop services (volumes preserved)"
	@echo "  make down-clean      - stop services and remove volumes (DESTRUCTIVE)"
	@echo "  make logs            - tail logs from all services"
	@echo "  make ps              - show service status"
	@echo "  make psql            - open psql shell"
	@echo "  make redis-cli       - open redis-cli shell"
	@echo "  make restart         - restart all services"
	@echo "  make bootstrap       - run data ingestion bootstrap (one-time setup)"
	@echo "  make reset           - reset environment (down with volumes + up + bootstrap)"
	@echo "  make stats-logs      - tail stats service logs"
	@echo "  make test SERVICE=stats - run tests for a service"
	@echo "  make frontend        - start frontend development server"
	@echo "  make frontend-install - install frontend dependencies"
	@echo "  make frontend-build   - build frontend for production"
	@echo "  make frontend-logs    - tail frontend service logs"

up:
	docker compose up -d

down:
	docker compose down

down-clean:
	docker compose down --volumes --remove-orphans

logs:
	docker compose logs -f

ps:
	docker compose ps

psql:
	docker compose exec postgres psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)

redis-cli:
	docker compose exec redis redis-cli

restart:
	docker compose restart

bootstrap:
	docker compose run --rm pipelines python -m jobs.ingestion.bootstrap_kaggle

reset:
	docker compose down -v && docker compose up -d && sleep 5 && $(MAKE) bootstrap

stats-logs:
	docker compose logs -f stats

test:
	docker compose up -d postgres redis
	docker compose run --rm \
		-e POSTGRES_HOST=postgres \
		-e POSTGRES_USER=$(POSTGRES_USER) \
		-e POSTGRES_PASSWORD=$(POSTGRES_PASSWORD) \
		-e POSTGRES_DB=$(POSTGRES_DB) \
		-e REDIS_URL=redis://redis:6379/0 \
		$(SERVICE) pytest tests/ -v

frontend:
	cd frontend && npm run dev

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

frontend-logs:
	docker compose logs -f frontend