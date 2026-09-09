"""Phase 6 demand-opportunity discovery contracts and deterministic ranking."""
from app.opportunity.scoring import build_opportunity_assessment, rank_opportunities
from app.opportunity.signals import OpportunitySignalBuilder
from app.opportunity.workflow import build_opportunity_workflow

__all__ = [
    "OpportunitySignalBuilder",
    "build_opportunity_assessment",
    "build_opportunity_workflow",
    "rank_opportunities",
]
