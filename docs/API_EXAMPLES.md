# API Examples

The Docker demo exposes FastAPI at `http://localhost:8000`. These endpoints are deterministic and do not require an
API key.

## Health and readiness

```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

## Source evidence

```bash
curl http://localhost:8000/v1/investigations/investigation:pp-g-001/evidence/behavior
curl http://localhost:8000/v1/investigations/investigation:pp-g-001/evidence/feedback
curl http://localhost:8000/v1/investigations/investigation:pp-g-001/evidence/change
```

## Data-backed opportunity signals

```bash
curl http://localhost:8000/v1/opportunities/investigation:pp-o-001/signals
```

The response contains both the 40-item bulk-export candidate and the 500-item duplicated dark-mode candidate. Submit
that response with an `opportunity_discovery` task to `POST /v1/opportunities/score`; the reusable
`scripts/demo_smoke.py` shows the complete request.

## Data-backed release-risk signals

```bash
curl http://localhost:8000/v1/releases/investigation:pp-l-003/signals
```

Submit the signal with a `pre_release_risk_review` task to `POST /v1/releases/assess`. The result is blocked because
the five-fold synthetic payment-error increase remains unresolved, even though staged rollout and rollback controls
exist.

Interactive request schemas and response contracts are available at `/docs` and `/openapi.json`.
