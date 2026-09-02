from __future__ import annotations

from typing import List, Protocol

from app.models.evidence import EvidenceEnvelope, EvidenceKind, SourceType
from app.multi_agent.contracts import (
    BranchStatus,
    SpecialistContext,
    SpecialistFinding,
    SpecialistResult,
)


class InvestigationTool(Protocol):
    def investigate(self, investigation_id: str) -> List[EvidenceEnvelope]: ...


class EvidencePreservingAnalysis:
    """Offline Phase 3 analysis double; it never invents claims beyond tool evidence."""

    def analyze(self, evidence: List[EvidenceEnvelope]) -> SpecialistFinding:
        facts = [
            item.summary
            for item in evidence
            if item.evidence_kind != EvidenceKind.counter_evidence
        ]
        counter_signals = [
            item.summary for item in evidence if item.evidence_kind == EvidenceKind.counter_evidence
        ]
        limitations = sorted({value for item in evidence for value in item.limitations})
        return SpecialistFinding(
            facts=facts,
            counter_signals=counter_signals,
            limitations=limitations,
            evidence_ids=[item.evidence_id for item in evidence],
        )


class SpecialistAgent:
    def __init__(
        self,
        *,
        agent_name: str,
        source_type: SourceType,
        tool: InvestigationTool,
        analysis: EvidencePreservingAnalysis | None = None,
    ) -> None:
        self.agent_name = agent_name
        self.source_type = source_type
        self._tool = tool
        self._analysis = analysis or EvidencePreservingAnalysis()

    def run(self, context: SpecialistContext) -> SpecialistResult:
        try:
            evidence = self._tool.investigate(context.investigation_id)
            self._validate_evidence(evidence, context.data_snapshot_version)
            finding = self._analysis.analyze(evidence)
            return SpecialistResult(
                agent_name=self.agent_name,
                source_type=self.source_type,
                status=BranchStatus.completed,
                context_fields=sorted(context.context_fields),
                evidence=evidence,
                finding=finding,
            )
        except Exception as error:  # branch isolation is intentional at this boundary
            return SpecialistResult(
                agent_name=self.agent_name,
                source_type=self.source_type,
                status=BranchStatus.failed,
                context_fields=sorted(context.context_fields),
                error_type=type(error).__name__,
                error_message=str(error)[:500],
            )

    def _validate_evidence(
        self,
        evidence: List[EvidenceEnvelope],
        snapshot_version: str,
    ) -> None:
        for item in evidence:
            if item.source_type != self.source_type:
                raise ValueError(f"{self.agent_name} received evidence from another source")
            if item.provenance.get("data_snapshot_version") != snapshot_version:
                raise ValueError(f"Snapshot mismatch for evidence {item.evidence_id}")


def make_behavior_agent(tool: InvestigationTool) -> SpecialistAgent:
    return SpecialistAgent(
        agent_name="behavior_analyst",
        source_type=SourceType.behavior,
        tool=tool,
    )


def make_feedback_agent(tool: InvestigationTool) -> SpecialistAgent:
    return SpecialistAgent(
        agent_name="feedback_analyst",
        source_type=SourceType.feedback,
        tool=tool,
    )


def make_change_agent(tool: InvestigationTool) -> SpecialistAgent:
    return SpecialistAgent(
        agent_name="change_analyst",
        source_type=SourceType.change,
        tool=tool,
    )
