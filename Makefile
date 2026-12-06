VENV_PYTHON_WIN := $(CURDIR)/.venv/Scripts/python.exe
VENV_PYTHON_NIX := $(CURDIR)/.venv/bin/python
PYTHON ?= $(if $(wildcard $(VENV_PYTHON_WIN)),$(VENV_PYTHON_WIN),$(if $(wildcard $(VENV_PYTHON_NIX)),$(VENV_PYTHON_NIX),python))

.PHONY: up down restart build logs logs-backend logs-frontend seed clean test tsc graphify

up:
	docker compose up -d

build:
	docker compose up --build -d

down:
	docker compose down

restart:
	docker compose down && docker compose up -d

logs:
	docker compose logs -f

logs-backend:
	docker compose logs -f backend

logs-frontend:
	docker compose logs -f frontend

seed:
	docker compose exec backend python seed.py

clean:
	docker compose down -v

test:
	cd backend && "$(PYTHON)" test_audit_remediation.py && "$(PYTHON)" test_menu_rag.py

tsc:
	cd frontend && npx tsc --noEmit

graphify:
	"$(PYTHON)" -m graphify update .
