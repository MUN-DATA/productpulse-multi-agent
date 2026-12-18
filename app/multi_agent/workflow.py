from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Protocol

from pydantic import BaseModel

from app.config import Settings
from app.db import workflow_write_connection
from app.models.investigation import InvestigationTask, RequestedAction
from app.multi_agent.review import FollowUpRequest


class WorkflowWriter(Protocol):
    def record_follow_up(
        self,
        task: InvestigationTask,
        request: FollowUpRequest,
        *,
        thread_id: str,
        attempt: int,
    ) -> Dict[str, Any]: ...

    def complete_follow_up(self, *, gap_id: str, follow_up_id: str) -> None: ...

    def record_decision(
        self,
        *,
        thread_id: str,
        task: InvestigationTask,
        report: BaseModel,
        approved: bool,
        reason: str,
    ) -> Dict[str, Any]: ...


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class PostgresWorkflowWriter:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def record_follow_up(
        self,
        task: InvestigationTask,
        request: FollowUpRequest,
        *,
        thread_id: str,
        attempt: int,
    ) -> Dict[str, Any]:
        if attempt != 1:
            raise ValueError("MVP permits exactly one targeted follow-up attempt")
        gap_id = f"gap:{_digest(f'{task.investigation_id}:{thread_id}:{attempt}')[:24]}"
        follow_up_id = f"followup:{_digest(f'{gap_id}:{request.source_type.value}')[:24]}"
        with workflow_write_connection(self._settings) as connection:
            existing = connection.execute(
                """
                SELECT g.description, g.required_source_type, g.required_fields,
                       g.blocks_requested_action, f.request_summary,
                       f.request_parameters
                FROM runtime.information_gaps AS g
                JOIN runtime.follow_up_requests AS f ON f.gap_id = g.gap_id
                WHERE g.gap_id = %s AND f.follow_up_id = %s
                """,
                (gap_id, follow_up_id),
            ).fetchone()
            if existing is not None:
                expected = (
                    request.summary,
                    request.source_type.value,
                    request.required_fields,
                    request.blocks_requested_action,
                    request.summary,
                    {"required_fields": request.required_fields},
                )
                actual = (
                    existing["description"],
                    existing["required_source_type"],
                    existing["required_fields"],
                    existing["blocks_requested_action"],
                    existing["request_summary"],
                    existing["request_parameters"],
                )
                if actual != expected:
                    raise ValueError("Conflicting replay for the single follow-up attempt")
                return {
                    "gap_id": gap_id,
                    "follow_up_id": follow_up_id,
                    "attempt": attempt,
                }
            connection.execute(
                """
                INSERT INTO runtime.information_gaps (
                    gap_id, investigation_id, description, required_source_type,
                    required_fields, blocks_requested_action, status
                ) VALUES (%s, %s, %s, %s, %s, %s, 'open')
                ON CONFLICT (gap_id) DO NOTHING
                """,
                (
                    gap_id,
                    task.investigation_id,
                    request.summary,
                    request.source_type.value,
                    request.required_fields,
                    request.blocks_requested_action,
                ),
            )
            connection.execute(
                """
                INSERT INTO runtime.follow_up_requests (
                    follow_up_id, investigation_id, gap_id, source_type,
                    request_summary, request_parameters, status
                ) VALUES (%s, %s, %s, %s, %s, %s, 'pending')
                ON CONFLICT (follow_up_id) DO NOTHING
                """,
                (
                    follow_up_id,
                    task.investigation_id,
                    gap_id,
                    request.source_type.value,
                    request.summary,
                    json.dumps({"required_fields": request.required_fields}),
                ),
            )
        return {"gap_id": gap_id, "follow_up_id": follow_up_id, "attempt": attempt}

    def complete_follow_up(self, *, gap_id: str, follow_up_id: str) -> None:
        with workflow_write_connection(self._settings) as connection:
            updated = connection.execute(
                """
                UPDATE runtime.follow_up_requests
                SET status = 'completed', completed_at = now()
                WHERE follow_up_id = %s AND gap_id = %s AND status = 'pending'
                """,
                (follow_up_id, gap_id),
            ).rowcount
            connection.execute(
                """
                UPDATE runtime.information_gaps
                SET status = 'resolved', resolved_at = now()
                WHERE gap_id = %s AND status = 'open'
                """,
                (gap_id,),
            )
            if updated not in {0, 1}:
                raise RuntimeError("Unexpected follow-up update count")

    def record_decision(
        self,
        *,
        thread_id: str,
        task: InvestigationTask,
        report: BaseModel,
        approved: bool,
        reason: str,
    ) -> Dict[str, Any]:
        if task.requested_action == RequestedAction.diagnose_only:
            raise ValueError("diagnose_only cannot create an approval decision")
        payload = report.model_dump(mode="json")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        preview_hash = _digest(canonical)
        decision_id = f"approval:{_digest(thread_id)[:24]}"
        artifact_types = {
            RequestedAction.draft_issue: "mock_issue",
            RequestedAction.draft_experiment: "mock_experiment",
            RequestedAction.draft_opportunity: "mock_opportunity",
            RequestedAction.draft_release_checklist: "mock_release_checklist",
        }
        artifact_type = artifact_types[task.requested_action]
        artifact_id = None
        with workflow_write_connection(self._settings) as connection:
            # Serialize decisions for one workflow thread before checking whether a
            # decision already exists. Without this lock, two concurrent requests
            # can both observe an empty row and race on the unique constraint. The
            # lock is transaction-scoped and does not block decisions for other
            # threads.
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (thread_id,),
            )
            existing = connection.execute(
                """
                SELECT approved, reason, preview_hash, artifact_id
                FROM runtime.approval_decisions
                WHERE thread_id = %s
                """,
                (thread_id,),
            ).fetchone()
            if existing is not None:
                expected = (approved, reason, preview_hash)
                actual = (existing["approved"], existing["reason"], existing["preview_hash"])
                if actual != expected:
                    raise ValueError("Conflicting replay for an existing approval decision")
                return {
                    "decision_id": decision_id,
                    "artifact_id": existing["artifact_id"],
                    "created": False,
                }

            if approved:
                idempotency_key = _digest(
                    f"{task.investigation_id}:{task.requested_action.value}:{preview_hash}"
                )
                artifact_id = f"artifact:{idempotency_key[:24]}"
                connection.execute(
                    """
                    INSERT INTO runtime.mock_artifacts (
                        artifact_id, idempotency_key, investigation_id,
                        artifact_type, payload
                    ) VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (idempotency_key) DO NOTHING
                    """,
                    (
                        artifact_id,
                        idempotency_key,
                        task.investigation_id,
                        artifact_type,
                        json.dumps(payload),
                    ),
                )
            connection.execute(
                """
                INSERT INTO runtime.approval_decisions (
                    decision_id, thread_id, investigation_id, requested_action,
                    approved, reason, preview_hash, artifact_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    decision_id,
                    thread_id,
                    task.investigation_id,
                    task.requested_action.value,
                    approved,
                    reason,
                    preview_hash,
                    artifact_id,
                ),
            )
        return {"decision_id": decision_id, "artifact_id": artifact_id, "created": True}
