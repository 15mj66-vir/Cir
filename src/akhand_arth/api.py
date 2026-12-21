"""HTTP API so the Floot app can use this engine. Paper only: there is no broker route.

Run: AKHAND_API_TOKEN=<32+ random characters> AKHAND_DATA_DIR=./data \
     uvicorn --factory akhand_arth.api:from_env
The token belongs on the Floot server, never in browser code.
"""

from __future__ import annotations

import hmac
import json
import os
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field, model_validator

from .agent_registry import (
    build_initial_registry,
    department_runtime_route,
    load_catalogue,
)
from .agents import initial_cohort
from .audit import AuditLog
from .bars import Bar
from .contracts import (
    AgentTask,
    ApprovalDecision,
    ApprovalRecord,
    Contract,
    RiskDecision,
    RiskRequest,
    Side,
    TradeProposal,
    utc_now,
)
from .costs import CostSchedule
from .data_quality import check_events
from .department_api import create_department_router
from .department_auth import DepartmentAuthorizer
from .department_workers import DepartmentWorkerSupervisor
from .instruments import InstrumentMaster
from .market_data import QuoteEvent
from .microstructure import FlowFeatures
from .options import Greeks, Leg, OptionKind, Payoff, analyse_payoff, black_scholes
from .orchestration import AdvisoryOrchestrator, Review
from .paper import GateError, PaperBroker, PortfolioLimits
from .research_artifact_api import create_research_artifact_router
from .research_artifacts import ResearchArtifactStore
from .research_departments import MarketIntelligenceInput
from .research_pipeline import ResearchDepartmentPipeline
from .risk import evaluate_risk
from .sqlite_task_queue import SQLiteTaskQueue
from .store import SqliteStore
from .super_brain import DEPARTMENTS, HubRequest, HubResult, run_hub

Positive = Annotated[float, Field(gt=0)]
Finite = Annotated[float, Field(allow_inf_nan=False)]


class GreeksIn(Contract):
    kind: OptionKind
    spot: Positive
    strike: Positive
    years: Positive
    rate: float
    vol: Positive


class PayoffIn(Contract):
    legs: list[Leg] = Field(min_length=1, max_length=8)
    costs: float = Field(default=0, ge=0)


class ProposalIn(Contract):
    """The server works out size and loss; the caller cannot choose them."""

    proposal_id: str = Field(min_length=1, max_length=100)
    instrument: str = Field(min_length=1, max_length=100)
    side: Side
    entry_price: Positive
    stop_price: Positive
    lot_size: Positive
    strategy: str = Field(min_length=1, max_length=100)
    strategy_version: str = Field(min_length=1, max_length=50)


class ProposalOut(Contract):
    proposal: TradeProposal
    proposal_hash: str
    units: float
    max_planned_loss: float


class DecisionIn(Contract):
    proposal_hash: str
    decision: ApprovalDecision


class QuoteIn(Contract):
    quote: QuoteEvent


class CloseIn(Contract):
    reason: Literal["manual"] = "manual"


class KillIn(Contract):
    reason: str = Field(min_length=1, max_length=200)


class ResearchRunIn(Contract):
    """Validated, evidence-backed input for the deterministic research pipeline."""

    task_id: str = Field(min_length=1, max_length=128)
    correlation_id: str = Field(min_length=1, max_length=128)
    market_input: MarketIntelligenceInput
    source_refs: list[str] = Field(min_length=1, max_length=100)
    risk_request: RiskRequest | None = None
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def validate_expiry_timezone(self):
        if self.expires_at is not None and (
            self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None
        ):
            raise ValueError("expires_at must include a timezone offset")
        return self


class ResearchProcessIn(Contract):
    max_tasks_per_department: int = Field(default=1, ge=1, le=5)


class AgentReviewIn(Contract):
    task_id: str = Field(min_length=1, max_length=128)
    objective: str = Field(min_length=1, max_length=1000)
    instrument: str = Field(min_length=1, max_length=64)
    source_ref: str = Field(min_length=1, max_length=512)
    source_refs: list[str] = Field(min_length=1, max_length=100)
    bars: list[Bar] = Field(default_factory=list, max_length=500)
    flow: FlowFeatures | None = None
    risk_request: RiskRequest
    data_problems: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_evidence(self):
        if self.source_ref not in self.source_refs:
            raise ValueError("primary source_ref must be declared in source_refs")
        if any(
            later.time <= earlier.time
            for earlier, later in zip(self.bars, self.bars[1:], strict=False)
        ):
            raise ValueError("bars must be strictly increasing in time")
        return self


class ReconcileIn(Contract):
    """A caller-supplied position snapshot; this endpoint does not contact a broker."""

    external_units: dict[str, Finite] = Field(max_length=500)

    @model_validator(mode="after")
    def validate_instruments(self):
        if any(not name.strip() or len(name) > 100 for name in self.external_units):
            raise ValueError("instrument names must contain 1..100 non-whitespace characters")
        return self


class Settings(Contract):
    capital: Positive
    costs: CostSchedule
    limits: PortfolioLimits
    owner: str = Field(min_length=1)
    allow_provenance: frozenset[str] = frozenset({"exchange", "vendor"})
    quote_max_age_seconds: float = Field(default=5, gt=0, le=60)
    proposal_minutes: int = Field(default=5, ge=1, le=15)


def create_app(
    settings: Settings,
    token: str,
    data_dir: str | Path,
    instruments: InstrumentMaster | None = None,
    clock: Callable[[], datetime] = utc_now,
    department_authorizer: DepartmentAuthorizer | None = None,
    department_queue: SQLiteTaskQueue | None = None,
    research_queue: SQLiteTaskQueue | None = None,
    research_supervisor: DepartmentWorkerSupervisor | None = None,
    research_artifact_store: ResearchArtifactStore | None = None,
) -> FastAPI:
    if len(token) < 32:
        raise ValueError("the API token must have at least 32 characters")
    folder = Path(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    research_artifacts = research_artifact_store or ResearchArtifactStore(
        folder / "research_artifacts.sqlite"
    )
    agent_orchestrator = AdvisoryOrchestrator(initial_cohort(), timeout=5.0)
    active_agent_registry = build_initial_registry()
    role_catalogue = load_catalogue(
        Path(__file__).resolve().parents[2] / "config" / "agent_registry.json"
    )
    research_pipeline = ResearchDepartmentPipeline(
        research_queue or SQLiteTaskQueue(folder / "research_tasks.sqlite", clock=clock),
        research_artifacts,
        clock=clock,
    )
    if (
        research_supervisor is not None
        and set(research_supervisor.snapshot()) != set(research_pipeline.handlers())
    ):
        raise ValueError("research_supervisor departments must match registered research handlers")
    broker = PaperBroker(
        settings.capital,
        settings.costs,
        settings.limits,
        AuditLog(folder / "audit.jsonl"),
        clock,
        store=SqliteStore(folder / "paper.db"),
        instruments=instruments,
    )
    lock = Lock()  # FastAPI runs these handlers in threads; the broker is single-threaded
    proposals: dict[str, TradeProposal] = {}
    quotes: dict[str, QuoteEvent] = {}
    age = timedelta(seconds=settings.quote_max_age_seconds)

    def authorised(
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
    ) -> None:
        if sent is None or not hmac.compare_digest(sent.credentials.encode(), token.encode()):
            raise HTTPException(401, "missing or wrong token")

    def quality(instrument: str) -> Any:
        quote = quotes.get(instrument)
        return check_events([quote] if quote else [], clock(), age, settings.allow_provenance)

    app = FastAPI(title="Akhand Arth engine", docs_url=None, redoc_url=None, openapi_url=None)
    secure = [Depends(authorised)]
    if department_authorizer is not None:
        app.include_router(
            create_department_router(
                department_queue
                or SQLiteTaskQueue(folder / "department_tasks.sqlite", clock=clock),
                department_authorizer,
            )
        )
        app.include_router(
            create_research_artifact_router(research_artifacts, department_authorizer)
        )
    elif department_queue is not None:
        raise ValueError("department_queue requires department_authorizer")

    @app.exception_handler(GateError)
    def denied(_: Request, exc: GateError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, 409)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": "paper"}

    @app.post("/v1/risk", dependencies=secure)
    def risk(body: RiskRequest) -> RiskDecision:
        return evaluate_risk(body)

    @app.post("/v1/options/greeks", dependencies=secure)
    def greeks(body: GreeksIn) -> Greeks:
        return black_scholes(**body.model_dump())

    @app.post("/v1/options/payoff", dependencies=secure)
    def payoff(body: PayoffIn) -> Payoff:
        try:
            return analyse_payoff(body.legs, body.costs)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    hub_audit, hub_lock = AuditLog(folder / "hub_audit.jsonl"), Lock()

    @app.get("/v1/hub/departments", dependencies=secure)
    def hub_departments() -> dict[str, Any]:
        return {
            "departments": [{"department_id": i, "name": n} for i, n in DEPARTMENTS],
            "paper_only": True,
        }

    @app.post("/v1/hub/run", dependencies=secure)
    def hub_run(body: HubRequest) -> HubResult:
        # The server's capital, costs and kill switch win over whatever the caller sent.
        safe = body.model_copy(
            update={
                "capital": settings.capital, "costs": settings.costs,
                "kill_switch": body.kill_switch or broker.killed,
            }
        )
        with hub_lock:
            return run_hub(safe, now=clock(), audit=hub_audit)

    @app.get("/v1/agents/registry", dependencies=secure)
    def agent_registry_summary() -> dict[str, Any]:
        roles = role_catalogue.list_all()
        departments: dict[str, int] = {}
        for role in roles:
            departments[role.department] = departments.get(role.department, 0) + 1
        return {
            "logical_roles": len(roles),
            "departments": departments,
            "catalogue_enabled_roles": len(role_catalogue.list_enabled()),
            "working_specialists": [
                {
                    "agent_id": agent.agent_id,
                    "role": agent.role,
                    "specialty": agent.specialty,
                }
                for agent in active_agent_registry.list_enabled()
            ],
            "execution_permissions": {
                "broker_order": False,
                "live_execution": False,
                "risk_override": False,
            },
            "paper_only": True,
        }

    @app.get("/v1/agents/registry/{department_id}", dependencies=secure)
    def agent_department_registry(department_id: str) -> dict[str, Any]:
        roles = [
            item
            for item in role_catalogue.list_all()
            if item.department == department_id
        ]
        if not roles:
            raise HTTPException(404, "department not found")
        definitions = {
            item["id"]: item
            for item in json.loads(
                (Path(__file__).resolve().parents[2] / "config" / "agent_registry.json")
                .read_text(encoding="utf-8")
            )
        }
        return {
            "department_id": department_id,
            "role_count": len(roles),
            "roles": [
                {
                    "agent_id": role.agent_id,
                    "name": role.role,
                    "specialty": role.specialty,
                    "enabled": role.enabled,
                    "status": definitions[role.agent_id]["status"],
                    "activation": definitions[role.agent_id]["activation"],
                    "requires_evidence": definitions[role.agent_id]["requires_evidence"],
                    "requires_independent_review": definitions[role.agent_id][
                        "requires_independent_review"
                    ],
                    "permissions": definitions[role.agent_id]["permissions"],
                }
                for role in roles
            ],
            "paper_only": True,
        }

    @app.get(
        "/v1/agents/registry/{department_id}/routing/{cohort_limit}",
        dependencies=secure,
    )
    def agent_department_routing(
        department_id: str, cohort_limit: int
    ) -> dict[str, Any]:
        if not 1 <= cohort_limit <= 5:
            raise HTTPException(422, "cohort_limit must be between 1 and 5")
        cohort = role_catalogue.cohort(department_id, cohort_limit)
        if not cohort:
            raise HTTPException(404, "department not found")
        route = department_runtime_route(department_id)
        return {
            **route,
            "catalogue_role_count": len(
                [role for role in role_catalogue.list_all()
                 if role.department == department_id]
            ),
            "cohort_limit": cohort_limit,
            "candidate_roles": [
                {
                    "agent_id": role.agent_id,
                    "name": role.role,
                    "enabled": role.enabled,
                }
                for role in cohort
            ],
            "activation_performed": False,
            "human_approval_required_for_trading": True,
        }

    @app.post("/v1/agents/review", dependencies=secure)
    def review_agents(body: AgentReviewIn) -> dict[str, Any]:
        task = AgentTask(
            task_id=body.task_id,
            objective=body.objective,
            instrument=body.instrument,
            context={
                "bars": [bar.model_dump(mode="json") for bar in body.bars],
                "flow": body.flow.model_dump(mode="json") if body.flow else None,
                "risk_request": body.risk_request.model_dump(mode="json"),
                "data_problems": body.data_problems,
                "source_ref": body.source_ref,
                "source_refs": body.source_refs,
            },
        )
        review: Review = agent_orchestrator.review(task, quorum=2)
        return {
            "review": review.model_dump(mode="json"),
            "paper_only": True,
            "execution_authorized": False,
            "human_approval_required": True,
        }

    @app.post("/v1/research/runs", status_code=202, dependencies=secure)
    def enqueue_research(body: ResearchRunIn) -> dict[str, Any]:
        try:
            created = research_pipeline.enqueue_market_task(
                task_id=body.task_id,
                correlation_id=body.correlation_id,
                market_input=body.market_input.model_dump(mode="json"),
                source_refs=body.source_refs,
                risk_request=(
                    body.risk_request.model_dump(mode="json")
                    if body.risk_request is not None
                    else None
                ),
                expires_at=body.expires_at,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {
            "accepted": True,
            "created": created,
            "task_id": body.task_id,
            "correlation_id": body.correlation_id,
            "paper_only": True,
            "execution_authorized": False,
        }

    @app.post("/v1/research/worker/cycle", dependencies=secure)
    def process_research(body: ResearchProcessIn) -> dict[str, Any]:
        results = research_pipeline.dispatcher().run_cycle(
            max_tasks_per_department=body.max_tasks_per_department
        )
        return {
            "departments": {
                department: [
                    {
                        "task_id": item.task_id,
                        "state": item.state,
                        "attempt": item.attempt,
                        "output": item.output,
                        "error_type": item.error_type,
                    }
                    for item in items
                ]
                for department, items in results.items()
            },
            "paper_only": True,
            "execution_authorized": False,
        }

    @app.get("/v1/research/workers/dead-letters", dependencies=secure)
    def research_worker_dead_letters(
        department_id: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        """Read terminal failed tasks; redrive is intentionally a separate approval."""
        if limit < 1 or limit > 1000:
            raise HTTPException(422, "limit must be between 1 and 1000")
        try:
            records = research_pipeline.dead_letters(
                department_id=department_id,
                limit=limit,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {
            "dead_letters": [
                {
                    "task_id": item.task_id,
                    "status": item.status,
                    "attempts": item.attempts,
                    "created_at": item.created_at,
                    "expires_at": item.expires_at,
                }
                for item in records
            ],
            "count": len(records),
            "limit": limit,
            "raw_errors_exposed": False,
            "payloads_exposed": False,
            "paper_only": True,
            "execution_authorized": False,
        }

    @app.get("/v1/research/workers/audit", dependencies=secure)
    def research_worker_audit(
        task_id: str | None = None,
        department_id: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        """Expose bounded lifecycle metadata without task payloads or lease secrets."""
        if limit < 1 or limit > 1000:
            raise HTTPException(422, "limit must be between 1 and 1000")
        events = research_pipeline.audit_events(
            task_id=task_id,
            department_id=department_id,
            limit=limit,
        )
        return {
            "events": events,
            "count": len(events),
            "limit": limit,
            "payloads_exposed": False,
            "lease_tokens_exposed": False,
            "paper_only": True,
            "execution_authorized": False,
        }

    @app.get("/v1/research/workers/health", dependencies=secure)
    def research_worker_health() -> dict[str, Any]:
        """Report configured synchronous handlers and persisted queue counts."""
        handlers = research_pipeline.handlers()
        task_counts = research_pipeline.worker_health_snapshot()
        departments = []
        supervisor_states = research_supervisor.snapshot() if research_supervisor else {}
        for department_id in handlers:
            counts = task_counts[department_id]
            supervisor_state = supervisor_states.get(department_id)
            departments.append(
                {
                    "department_id": department_id,
                    "handler_registered": True,
                    "process_supervisor_configured": research_supervisor is not None,
                    "runtime_state": (
                        supervisor_state["state"]
                        if supervisor_state is not None
                        else "registered_not_running"
                    ),
                    "supervisor_processed": (
                        supervisor_state["processed"]
                        if supervisor_state is not None
                        else 0
                    ),
                    "supervisor_error_type": (
                        supervisor_state["error_type"]
                        if supervisor_state is not None
                        else None
                    ),
                    "task_counts": counts,
                }
            )
        return {
            "departments": departments,
            "configured_handler_count": len(handlers),
            "catalogue_only_departments_are_excluded": True,
            "payloads_exposed": False,
            "paper_only": True,
            "execution_authorized": False,
        }

    @app.get("/v1/research/runs/{correlation_id}", dependencies=secure)
    def read_research(correlation_id: str) -> dict[str, Any]:
        artifacts = research_artifacts.list_correlation(correlation_id)
        departments = [item.department_id for item in artifacts]
        return {
            "correlation_id": correlation_id,
            "artifacts": [item.model_dump(mode="json") for item in artifacts],
            "complete": len(departments) == 3
            and set(departments)
            == {"market-intelligence", "quant-research", "risk-guardian"},
            "paper_only": True,
            "execution_authorized": False,
        }

    @app.post("/v1/paper/quotes", dependencies=secure)
    def quote(body: QuoteIn) -> dict[str, bool]:
        q = body.quote
        with lock:
            last = quotes.get(q.metadata.instrument_id)
            if last and q.metadata.event_time <= last.metadata.event_time:
                raise HTTPException(409, "quote is not newer than the last one")
            report = check_events([q], clock(), age, settings.allow_provenance)
            if not report.eligible:
                raise HTTPException(409, "; ".join(report.reasons))
            if q.bid_price >= q.ask_price or min(q.bid_quantity, q.ask_quantity) <= 0:
                raise HTTPException(409, "quote is locked or empty")
            quotes[q.metadata.instrument_id] = q
            size = min(q.bid_quantity, q.ask_quantity)
            broker.on_quote(q.metadata.instrument_id, q.bid_price, q.ask_price, size)
        return {"accepted": True}

    @app.post("/v1/paper/proposals", dependencies=secure)
    def propose(body: ProposalIn) -> ProposalOut:
        cost = settings.costs
        decision = evaluate_risk(
            RiskRequest(
                capital=settings.capital,
                entry_price=body.entry_price,
                stop_price=body.stop_price,
                side=body.side,
                quantity_multiplier=body.lot_size,
                estimated_round_trip_cost=cost.fixed_round_trip,
                estimated_cost_per_unit=cost.planned_per_unit(body.entry_price, body.stop_price),
            )
        )
        if not decision.allowed:
            raise GateError("; ".join(decision.reasons))
        proposal = TradeProposal(
            **body.model_dump(),
            lots=decision.quantity,
            estimated_loss=decision.estimated_loss,
            expires_at=clock() + timedelta(minutes=settings.proposal_minutes),
        )
        with lock:
            for key in [k for k, p in proposals.items() if p.expires_at <= clock()]:
                del proposals[key]
            if body.proposal_id in proposals or body.proposal_id in broker.orders:
                raise GateError("proposal id was already used")
            proposals[body.proposal_id] = proposal
        return ProposalOut(
            proposal=proposal,
            proposal_hash=proposal.digest,
            units=decision.units,
            max_planned_loss=decision.max_planned_loss,
        )

    @app.post("/v1/paper/proposals/{proposal_id}/decision", dependencies=secure)
    def decide(proposal_id: str, body: DecisionIn) -> dict[str, Any]:
        with lock:
            proposal = proposals.get(proposal_id)
            if proposal is None:
                raise HTTPException(404, "proposal not found or expired")
            if not hmac.compare_digest(body.proposal_hash.encode(), proposal.digest.encode()):
                raise GateError("approval is for a different proposal")
            if clock() >= proposal.expires_at:
                del proposals[proposal_id]
                raise HTTPException(404, "proposal expired")
            if body.decision is ApprovalDecision.NO:
                del proposals[proposal_id]
                broker.audit.record("rejected", proposal_id, settings.owner)
                return {"state": "rejected"}

            # Do not consume the proposal until the current quote and every broker
            # gate pass. A temporary data-quality failure must allow a safe retry.
            report = quality(proposal.instrument)
            if not report.eligible:
                raise GateError("; ".join(report.reasons))
            approval = ApprovalRecord(
                proposal_id=proposal_id,
                proposal_hash=body.proposal_hash,
                decision=body.decision,
                approver=settings.owner,
                approved_at=clock(),
            )
            order = broker.submit(proposal, approval, report)
            del proposals[proposal_id]
            return {"state": order.state, "units": order.units}

    @app.post("/v1/paper/positions/{proposal_id}/close", dependencies=secure)
    def close(proposal_id: str, body: CloseIn) -> dict[str, float]:
        with lock:
            position = broker.positions.get(proposal_id)
            if position is None:
                raise HTTPException(404, "no open position")
            name = position.proposal.instrument
            report = quality(name)
            if not report.eligible:
                raise HTTPException(409, "; ".join(report.reasons))
            long = position.proposal.side is Side.BUY
            price = quotes[name].bid_price if long else quotes[name].ask_price
            return {"net_pnl": broker.close(proposal_id, price, settings.owner)}

    @app.post("/v1/paper/kill", dependencies=secure)
    def kill(body: KillIn) -> dict[str, Any]:
        with lock:
            return {"killed": True, "cancelled": broker.kill(settings.owner, body.reason)}

    @app.post("/v1/paper/resume", dependencies=secure)
    def resume() -> dict[str, bool]:
        with lock:
            broker.resume(settings.owner)
        return {"killed": False}

    @app.post("/v1/paper/reconcile", dependencies=secure)
    def reconcile(body: ReconcileIn) -> dict[str, Any]:
        """Compare a caller-supplied snapshot; mismatch fails closed via the kill switch."""
        with lock:
            mismatches = broker.reconcile(body.external_units)
            return {
                "matched": not mismatches,
                "mismatches": mismatches,
                "killed": broker.killed,
                "paper_only": True,
                "snapshot_source": "caller_supplied",
                "broker_connection_verified": False,
            }

    @app.get("/v1/paper/state", dependencies=secure)
    def state() -> dict[str, Any]:
        with lock:
            return {
                "mode": "paper",
                "killed": broker.killed,
                "capital": settings.capital,
                "realised_today": broker.realised_today,
                "audit_intact": broker.audit.verify(),
                "orders": [
                    {
                        "id": o.key,
                        "instrument": o.proposal.instrument,
                        "state": o.state,
                        "units": o.units,
                        "filled": o.filled,
                    }
                    for o in broker.orders.values()
                ],
                "positions": [
                    {
                        "id": k,
                        "instrument": p.proposal.instrument,
                        "side": p.proposal.side,
                        "units": p.units,
                        "average": p.average,
                        "stop": p.stop,
                    }
                    for k, p in broker.positions.items()
                ],
            }

    return app


def from_env() -> FastAPI:
    """Settings come from AKHAND_DATA_DIR/settings.json; the token only from the environment."""
    folder = Path(os.environ["AKHAND_DATA_DIR"])
    settings = Settings.model_validate_json((folder / "settings.json").read_text("utf-8"))
    return create_app(settings, os.environ["AKHAND_API_TOKEN"], folder)
