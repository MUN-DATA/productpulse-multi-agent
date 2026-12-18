.PHONY: demo demo-smoke test lint verify logs down reset

demo:
	docker compose up --build -d

demo-smoke:
	python scripts/demo_smoke.py

test:
	.venv/bin/python -m pytest -q

lint:
	.venv/bin/ruff check . --extend-exclude v2_expanded_prepare.py,v2_fit.py,v2_fit_audit.py
	.venv/bin/ruff check --ignore E501 experiments/evidence_relation_classifier/v2_expanded_prepare.py experiments/evidence_relation_classifier/v2_fit.py experiments/evidence_relation_classifier/v2_fit_audit.py

verify: lint test

logs:
	docker compose logs -f api

down:
	docker compose down

reset:
	docker compose down --volumes --remove-orphans
	docker compose up --build -d
