import os

from app.config import Settings
from app.evaluation.opportunity import (
    GoldenOpportunityRepository,
    score_opportunity_gate,
)
from app.opportunity.scoring import build_opportunity_assessment
from app.opportunity.signals import OpportunitySignalBuilder
from app.repositories.investigation import InvestigationRepository

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


def test_three_opportunity_cases_pass_isolated_deterministic_gate() -> None:
    settings = Settings(database_url=DATABASE_URL)
    truths = GoldenOpportunityRepository(settings).list_all()
    runtime_tasks = InvestigationRepository(settings)
    signals = OpportunitySignalBuilder(settings)

    results = []
    for truth in truths:
        task = runtime_tasks.get(truth.investigation_id)
        assert task.data_snapshot_version == truth.data_snapshot_version
        assessment = build_opportunity_assessment(
            task, signals.build(truth.investigation_id)
        )
        results.append(score_opportunity_gate(truth, assessment))

    assert [result.case_id for result in results] == ["PP-O-001", "PP-O-002", "PP-O-003"]
    assert all(result.passed for result in results)
