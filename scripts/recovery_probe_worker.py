from __future__ import annotations

import argparse
import json
import os

from langgraph.types import Command

from app.config import Settings
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.workflow import PostgresWorkflowWriter
from app.opportunity.scoring import build_opportunity_assessment
from app.opportunity.signals import OpportunitySignalBuilder
from app.opportunity.workflow import build_opportunity_workflow
from app.repositories.investigation import InvestigationRepository

FORCED_EXIT_CODE = 86
INVESTIGATION_ID = "investigation:pp-o-001"
APPROVAL_REASON = "process recovery probe approval"


def _settings() -> Settings:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required")
    return Settings(database_url=database_url)


class TerminateAfterCommitWriter:
    def __init__(self, writer: PostgresWorkflowWriter) -> None:
        self._writer = writer

    def record_decision(self, **kwargs):
        self._writer.record_decision(**kwargs)
        os._exit(FORCED_EXIT_CODE)


def _workflow(settings: Settings, checkpointer, *, terminate_after_commit: bool = False):
    writer = PostgresWorkflowWriter(settings)
    return build_opportunity_workflow(
        repository=InvestigationRepository(settings),
        signal_builder=OpportunitySignalBuilder(settings),
        workflow_writer=(
            TerminateAfterCommitWriter(writer) if terminate_after_commit else writer
        ),
        checkpointer=checkpointer,
    )


def pause_then_terminate(settings: Settings, thread_id: str) -> None:
    config = {"configurable": {"thread_id": thread_id}}
    with postgres_checkpointer(settings) as saver:
        result = _workflow(settings, saver).invoke(
            {"investigation_id": INVESTIGATION_ID},
            config=config,
        )
        if result["__interrupt__"][0].value["type"] != "approval_required":
            raise RuntimeError("Workflow did not pause for approval")
    os._exit(FORCED_EXIT_CODE)


def resume_after_restart(settings: Settings, thread_id: str) -> None:
    config = {"configurable": {"thread_id": thread_id}}
    with postgres_checkpointer(settings) as saver:
        result = _workflow(settings, saver).invoke(
            Command(resume={"approved": True, "reason": APPROVAL_REASON}),
            config=config,
        )
    print(json.dumps(result["action_write"], sort_keys=True))


def resume_then_terminate_after_write(settings: Settings, thread_id: str) -> None:
    config = {"configurable": {"thread_id": thread_id}}
    with postgres_checkpointer(settings) as saver:
        _workflow(settings, saver, terminate_after_commit=True).invoke(
            Command(resume={"approved": True, "reason": APPROVAL_REASON}),
            config=config,
        )
    raise RuntimeError("Expected worker termination after committed write")


def commit_then_lose_response(settings: Settings, thread_id: str) -> None:
    repository = InvestigationRepository(settings)
    task = repository.get(INVESTIGATION_ID)
    candidates = OpportunitySignalBuilder(settings).build(INVESTIGATION_ID)
    assessment = build_opportunity_assessment(task, candidates)
    PostgresWorkflowWriter(settings).record_decision(
        thread_id=thread_id,
        task=task,
        report=assessment,
        approved=True,
        reason=APPROVAL_REASON,
    )
    os._exit(FORCED_EXIT_CODE)


def replay_after_response_loss(settings: Settings, thread_id: str) -> None:
    repository = InvestigationRepository(settings)
    task = repository.get(INVESTIGATION_ID)
    candidates = OpportunitySignalBuilder(settings).build(INVESTIGATION_ID)
    assessment = build_opportunity_assessment(task, candidates)
    result = PostgresWorkflowWriter(settings).record_decision(
        thread_id=thread_id,
        task=task,
        report=assessment,
        approved=True,
        reason=APPROVAL_REASON,
    )
    print(json.dumps(result, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description="ProductPulse recovery test worker")
    parser.add_argument(
        "mode",
        choices={
            "pause-then-terminate",
            "resume-after-restart",
            "resume-then-terminate-after-write",
            "commit-then-lose-response",
            "replay-after-response-loss",
        },
    )
    parser.add_argument("--thread-id", required=True)
    args = parser.parse_args()
    settings = _settings()
    if args.mode == "pause-then-terminate":
        pause_then_terminate(settings, args.thread_id)
    elif args.mode == "resume-after-restart":
        resume_after_restart(settings, args.thread_id)
    elif args.mode == "resume-then-terminate-after-write":
        resume_then_terminate_after_write(settings, args.thread_id)
    elif args.mode == "commit-then-lose-response":
        commit_then_lose_response(settings, args.thread_id)
    else:
        replay_after_response_loss(settings, args.thread_id)


if __name__ == "__main__":
    main()
