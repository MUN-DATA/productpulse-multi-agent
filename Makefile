.PHONY: demo demo-smoke test lint verify logs down reset

demo:
	docker compose up --build -d

demo-smoke:
	python scripts/demo_smoke.py

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check .

verify: lint test

logs:
	docker compose logs -f api

down:
	docker compose down

reset:
	docker compose down --volumes --remove-orphans
	docker compose up --build -d
