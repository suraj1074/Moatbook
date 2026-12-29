.PHONY: help setup start dev build test check workspace

help:
	@echo "make setup   install dependencies and create the workspace folder"
	@echo "make start   build the UI and run the app at http://127.0.0.1:8000"
	@echo "make dev     run backend and UI with hot reload (UI at http://127.0.0.1:5173)"
	@echo "make test    run backend tests and the frontend type check"
	@echo "make check   verify AWS Bedrock access with a tiny test call"

setup:
	cd backend && uv sync
	cd frontend && npm install
	@test -f .env || cp .env.example .env
	cd backend && uv run python -m app.cli init-workspace

workspace:
	cd backend && uv run python -m app.cli init-workspace

build:
	cd frontend && npm run build

start: build
	cd backend && uv run python -m app.main

dev:
	@trap 'kill 0' INT TERM EXIT; \
	(cd backend && uv run uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

test:
	cd backend && uv run pytest -q
	cd frontend && npm run typecheck && npm test

check:
	cd backend && uv run python -m app.cli check-bedrock
