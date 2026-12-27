"""Loopback-only synthetic investigation demo. No model client or external writes."""

import json
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.baseline.contracts import ModelCallResult, ModelUsage
from app.config import Settings
from app.models.diagnosis import ConfidenceLevel, ScopeDimension
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.phase4_graph import build_review_and_hitl_graph
from app.multi_agent.planner import ExperimentPlanner
from app.multi_agent.review import (
    EvidenceReviewer,
    HypothesisRelationship,
    MetricAlignment,
    ReviewDraft,
    ReviewHypothesis,
    ScopeAlignment,
    ValidationIntent,
)
from app.multi_agent.runtime import (
    NoAdditionalEvidenceFollowUpExecutor,
    build_default_investigation_graph,
)
from app.multi_agent.workflow import PostgresWorkflowWriter

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
decision_lock = Lock()


class DemoReviewer:
    model_name = "scripted-demo"

    def review(self, task, evidence, review_round):
        ids = {item.evidence_id for item in evidence}
        if not {"behavior:funnel:001", "change:flag:001", "behavior:counter:001"} <= ids:
            raise ValueError("Missing required demo evidence")
        scope = [
            ScopeDimension(name="platform", values=["android"]),
            ScopeDimension(name="region", values=["MY", "ID"]),
        ]
        draft = ReviewDraft(
            anomaly_summary="Android v3.8 上线后注册完成率下降，需核验手机号处理环节。",
            affected_scope=scope,
            hypotheses=[
                ReviewHypothesis(
                    hypothesis_id="H1",
                    statement="手机号格式处理变更可能影响验证码请求，仍需对照验证。",
                    confidence=ConfidenceLevel.medium,
                    supporting_evidence_ids=["behavior:funnel:001", "change:flag:001"],
                    contradicting_evidence_ids=["behavior:counter:001"],
                    information_gaps=[],
                    relationship_to_primary_anomaly=HypothesisRelationship.primary_candidate,
                    scope_alignment=ScopeAlignment.full,
                    metric_alignment=MetricAlignment.direct,
                    rank_rationale="对照受影响的注册漏斗与开关范围。",
                )
            ],
            known_facts=["当前调查范围为 Android。"],
            unknowns=["因果关系未验证。"],
            validation_intent=ValidationIntent(
                recommended_action="拟在 MY、ID 的 Android 流量中小范围对照新旧号码格式处理逻辑。",
                target_scope=scope,
                primary_metrics=["phone_submit_to_otp_request", "signup_completion"],
                guardrail_metrics=["otp_success_rate", "crash_rate"],
                risks=["回退可能影响当地号码格式。"],
                stop_conditions=["注册完成率进一步下降。"],
                rollback_conditions=["验证码成功率下降或崩溃率上升。"],
            ),
            follow_up_requests=[],
            action_ready=True,
        )
        return ModelCallResult(draft, ModelUsage())


@contextmanager
def workflow(uid):
    settings = Settings.from_env()
    settings.validate_database_target()
    with postgres_checkpointer(settings) as saver:
        graph = build_review_and_hitl_graph(
            investigation_graph=build_default_investigation_graph(settings),
            reviewer=EvidenceReviewer(DemoReviewer()),
            planner=ExperimentPlanner(),
            follow_up_executor=NoAdditionalEvidenceFollowUpExecutor(),
            workflow_writer=PostgresWorkflowWriter(settings),
            checkpointer=saver,
        )
        yield graph, {"configurable": {"thread_id": f"demo:{uid}"}}


def snapshot(graph, config):
    state = graph.get_state(config)
    if not state.values:
        raise HTTPException(404, "Unknown demo")
    data = state.values
    return dict(
        pending="approval" in state.next and bool(state.interrupts),
        evidence=data.get("evidence", []),
        sources=data.get("routed_sources", []),
        report=data.get("report"),
        decision=data.get("approval"),
        write=data.get("action_write"),
    )


@app.middleware("http")
async def local_only(request: Request, call_next):
    from fastapi.responses import Response

    if request.method == "POST" and request.headers.get("x-productpulse") != "demo":
        return Response(status_code=403)
    return await call_next(request)


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("live_demo.html"))


def events(uid):
    start = perf_counter()

    def emit(**fields):
        return (
            json.dumps(dict(uid=str(uid), ms=round((perf_counter() - start) * 1000), **fields))
            + "\n"
        )

    yield emit(node="start")
    try:
        with workflow(uid) as (graph, config):
            for _, updates in graph.stream(
                {"investigation_id": "investigation:pp-g-001"},
                config=config,
                stream_mode="updates",
                subgraphs=True,
            ):
                for node, update in updates.items():
                    if node != "__interrupt__":
                        yield emit(node=node, status=(update or {}).get("status"))
            yield emit(node="snapshot", data=snapshot(graph, config))
    except Exception:
        import logging

        logging.exception("Demo investigation failed")
        yield emit(node="error")


@app.post("/runs")
def start_run():
    return StreamingResponse(events(uuid4()), media_type="application/x-ndjson")


@app.get("/runs/{uid}")
def read_run(uid: UUID):
    with workflow(uid) as (graph, config):
        return snapshot(graph, config)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    approved: StrictBool
    reason: str = Field(min_length=1, max_length=300)


@app.post("/runs/{uid}")
def decide(uid: UUID, body: Decision):
    with decision_lock, workflow(uid) as (graph, config):
        current = snapshot(graph, config)
        if current["decision"] == body.model_dump():
            return current
        if not current["pending"]:
            raise HTTPException(409, "Decision already recorded or not pending")
        graph.invoke(Command(resume=body.model_dump()), config=config)
        return snapshot(graph, config)
