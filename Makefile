include .env
export

.PHONY: help up down down-clean logs ps psql redis-cli restart bootstrap reset stats-logs test frontend frontend-install frontend-build frontend-logs pipelines-logs pipelines-trigger alembic-revision alembic-upgrade alembic-downgrade positions-trigger-race positions-trigger-season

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
	@echo "  make pipelines-logs  - tail pipelines service logs"
	@echo "  make pipelines-trigger JOB=weekly_kaggle_refresh - trigger a job"
	@echo "  make pipelines-trigger JOB=post_race_fastf1_ingestion RACE=2024_22"
	@echo "  make pipelines-trigger JOB=backfill_fastf1_historical SEASON=2018"
	@echo "  make alembic-revision MSG='describe change' - create new migration"
	@echo "  make alembic-upgrade  - apply pending migrations"
	@echo "  make alembic-downgrade - roll back one migration"
	@echo "  make positions-trigger-race RACE=2024_22 - ingest positions for one race"
	@echo "  make positions-trigger-season SEASON=2024 - ingest positions for full season"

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

pipelines-logs:
	docker compose logs -f pipelines

# Trigger a single race ingestion (narrow trigger)
pipelines-trigger-race:
	@if [ -z "$(RACE)" ]; then echo "Usage: make pipelines-trigger-race RACE=2024_22"; exit 1; fi
	curl -s -X POST http://localhost:8002/jobs/post_race_fastf1_ingestion/trigger \
		-H 'Content-Type: application/json' \
		-d '{"params":{"race_id":"$(RACE)"}}' | python3 -m json.tool

# Trigger a season backfill
pipelines-trigger-season:
	@if [ -z "$(SEASON)" ]; then echo "Usage: make pipelines-trigger-season SEASON=2018"; exit 1; fi
	curl -s -X POST http://localhost:8002/jobs/backfill_fastf1_historical/trigger \
		-H 'Content-Type: application/json' \
		-d '{"params":{"season":$(SEASON)}}' | python3 -m json.tool

# Trigger a job with no params (Kaggle refresh)
pipelines-trigger-job:
	@if [ -z "$(JOB)" ]; then echo "Usage: make pipelines-trigger-job JOB=weekly_kaggle_refresh"; exit 1; fi
	curl -s -X POST http://localhost:8002/jobs/$(JOB)/trigger \
		-H 'Content-Type: application/json' \
		-d '{"params":{}}' | python3 -m json.tool

positions-trigger-race:
	@if [ -z "$(RACE)" ]; then echo "Usage: make positions-trigger-race RACE=2024_22"; exit 1; fi
	curl -s -X POST http://localhost:8002/jobs/fastf1_positions_ingest/trigger \
		-H 'Content-Type: application/json' \
		-d '{"params":{"race_id":"$(RACE)"}}' | python3 -m json.tool

positions-trigger-season:
	@if [ -z "$(SEASON)" ]; then echo "Usage: make positions-trigger-season SEASON=2024"; exit 1; fi
	curl -s -X POST http://localhost:8002/jobs/fastf1_positions_ingest/trigger \
		-H 'Content-Type: application/json' \
		-d '{"params":{"season":$(SEASON)}}' | python3 -m json.tool

alembic-revision:
	cd services/pipelines && alembic revision -m "$(MSG)"

alembic-upgrade:
	cd services/pipelines && \
		POSTGRES_DSN=postgresql://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@localhost:5432/$(POSTGRES_DB) \
		alembic upgrade head

alembic-downgrade:
	cd services/pipelines && \
		POSTGRES_DSN=postgresql://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@localhost:5432/$(POSTGRES_DB) \
		alembic downgrade -1

frontend:
	cd frontend && npm run dev

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

frontend-logs:
	docker compose logs -f frontend