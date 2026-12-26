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
from fastapi.responses import FileResponse, JSONResponse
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
from .broker_reconciliation import BrokerOrderEvent, BrokerOrderRecord
from .broker_reconciliation_store import SqliteBrokerReconciliationStore
from .contracts import (
    AgentTask,
    ApprovalDecision,
    ApprovalRecord,
    Contract,
    RiskDecision,
    RiskRequest,
    RoutedTaskEnvelope,
    Side,
    TradeProposal,
    utc_now,
)
from .costs import CostSchedule
from .data_quality import check_events
from .department_api import create_department_router
from .department_auth import DepartmentAuthorizer
from .department_credentials import (
    SqliteCredentialRevocationStore,
    WorkloadCredentialManager,
)
from .department_identity import default_department_access_controller
from .department_orchestrators import DepartmentOrchestratorRegistry
from .department_readiness import (
    DepartmentReadinessEvidence,
    build_department_readiness_report,
)
from .department_registry import (
    DEFAULT_DEPARTMENT_REGISTRY,
    TASK_DISPATCH,
    TASK_READ,
    TASK_SUBMIT,
)
from .department_router import DepartmentRouter
from .department_runtime import CORE_RESEARCH_OUTPUT_SCOPE, load_department_output_runtime
from .department_specialists import research_department_runners
from .department_task_store import SqliteDepartmentTaskStore
from .department_validation import load_verified_department_results
from .department_workers import DepartmentWorkerSupervisor
from .fundamental_analysis_domain import FundamentalAnalysisRequest, assess_fundamentals
from .instruments import InstrumentMaster
from .live_readiness import LiveReadinessEvidence, evaluate_live_readiness
from .market_data import QuoteEvent
from .market_intelligence_domain import MarketIntelligenceRequest, assess_market
from .microstructure import FlowFeatures
from .options import Greeks, Leg, OptionKind, Payoff, analyse_payoff, black_scholes
from .options_backtest import OptionsBacktestConfig, run_options_backtest
from .options_toolkit import (
    BasketIn,
    ChainIn,
    SuggestIn,
    WhatIfIn,
    basket_preview,
    chain_analytics,
    suggest_strategies,
    what_if,
)
from .orchestration import AdvisoryOrchestrator, Review
from .order_preview import OrderPreviewRequest, build_order_preview
from .order_preview_store import PreviewLedgerError, SqliteOrderPreviewStore
from .paper import IST, GateError, PaperBroker, PortfolioLimits
from .paper_reconciliation import PaperReconciliationAdapter
from .quant_research_domain import QuantResearchRequest, assess_quant_research
from .research_artifact_api import create_research_artifact_router
from .research_artifacts import ResearchArtifactStore
from .research_departments import MarketIntelligenceInput
from .research_pipeline import ResearchDepartmentPipeline
from .risk import evaluate_risk
from .sqlite_task_queue import SQLiteTaskQueue
from .store import SqliteStore
from .synthetic import intraday_bars
from .technical_analysis_domain import TechnicalAnalysisRequest, assess_technical

Positive = Annotated[float, Field(gt=0)]
Finite = Annotated[float, Field(allow_inf_nan=False)]


SESSION_COOKIE = "akhand_session"
CSRF_HEADER = "X-Akhand-Dashboard"
WEB_DIR = Path(__file__).resolve().parent / "web"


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


class PreviewApprovalIn(Contract):
    preview_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: ApprovalDecision


class SyntheticBarsIn(Contract):
    days: int = Field(default=60, ge=1, le=250)
    seed: int = Field(default=1, ge=0, le=1_000_000)
    price: float = Field(default=24_000, gt=0)
    annual_vol: float = Field(default=0.14, gt=0, le=2)
    minutes: Literal[1, 3, 5, 15, 25, 75] = 5


class OptionsBacktestIn(Contract):
    config: OptionsBacktestConfig
    bars: tuple[Bar, ...] | None = Field(default=None, max_length=40_000)
    synthetic: SyntheticBarsIn | None = None

    @model_validator(mode="after")
    def one_source(self) -> OptionsBacktestIn:
        if (self.bars is None) == (self.synthetic is None):
            raise ValueError("send either bars or synthetic, not both")
        return self


class QuoteIn(Contract):
    quote: QuoteEvent


class CloseIn(Contract):
    reason: Literal["manual"] = "manual"


class KillIn(Contract):
    reason: str = Field(min_length=1, max_length=200)


class SessionIn(Contract):
    token: str = Field(min_length=1, max_length=512)


_DASHBOARD_ASSETS = frozenset({"app.js", "app.css"})
_DASHBOARD_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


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


class DepartmentDispatchIn(Contract):
    lease_seconds: int = Field(default=30, ge=1, le=300)
    max_attempts: int = Field(default=3, ge=1, le=5)


class Settings(Contract):
    capital: Positive
    costs: CostSchedule
    limits: PortfolioLimits
    owner: str = Field(min_length=1)
    allow_provenance: frozenset[str] = frozenset({"exchange", "vendor"})
    quote_max_age_seconds: float = Field(default=5, gt=0, le=60)
    proposal_minutes: int = Field(default=5, ge=1, le=15)
    # Practice mode accepts hand-entered "synthetic" prices without a data licence,
    # so the full paper workflow can be rehearsed before a live feed is connected.
    practice_mode: bool = False

    @model_validator(mode="after")
    def practice_mode_needs_synthetic(self):
        if self.practice_mode and "synthetic" not in self.allow_provenance:
            raise ValueError("practice_mode requires 'synthetic' in allow_provenance")
        return self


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
    department_output_adapter: Any | None = None,
    department_output_credential: str | None = None,
    department_workload_credentials: WorkloadCredentialManager | None = None,
) -> FastAPI:
    if len(token) < 32:
        raise ValueError("the API token must have at least 32 characters")
    folder = Path(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    research_artifacts = ResearchArtifactStore(folder / "research_artifacts.sqlite")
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
    if research_supervisor is not None and set(research_supervisor.snapshot()) != set(
        research_pipeline.handlers()
    ):
        raise ValueError("research_supervisor departments must match registered research handlers")
    task_store = SqliteDepartmentTaskStore(folder / "department_tasks.db")
    department_access = default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY)
    department_implementations = DepartmentOrchestratorRegistry(
        {
            "core-research": AdvisoryOrchestrator(initial_cohort()),
            **{
                department_id: AdvisoryOrchestrator({department_id: runner})
                for department_id, runner in research_department_runners().items()
            },
        },
        departments=DEFAULT_DEPARTMENT_REGISTRY,
    )
    department_router = DepartmentRouter(
        department_implementations,
        clock=clock,
        registry=DEFAULT_DEPARTMENT_REGISTRY,
        output_adapter=department_output_adapter,
        output_credential=department_output_credential,
        output_scopes=(
            {"core-research": CORE_RESEARCH_OUTPUT_SCOPE}
            if department_output_adapter is not None
            else None
        ),
    )
    reconciliation_store = SqliteBrokerReconciliationStore(folder / "broker_reconciliation.db")
    paper_reconciliation_adapter = PaperReconciliationAdapter(reconciliation_store, clock)
    broker = PaperBroker(
        settings.capital,
        settings.costs,
        settings.limits,
        AuditLog(folder / "audit.jsonl"),
        clock,
        store=SqliteStore(folder / "paper.db"),
        instruments=instruments,
        reconciliation_adapter=paper_reconciliation_adapter,
    )
    lock = Lock()  # FastAPI runs these handlers in threads; the broker is single-threaded
    proposals: dict[str, TradeProposal] = {}
    preview_ledger = SqliteOrderPreviewStore(folder / "order_previews.db")
    quotes: dict[str, QuoteEvent] = {}
    age = timedelta(seconds=settings.quote_max_age_seconds)

    # The dashboard never keeps the API token: it trades it once for an HttpOnly
    # session cookie derived from the token, so page scripts cannot read either.
    session_value = hmac.new(token.encode(), b"akhand-dashboard-session-v1", "sha256").hexdigest()

    def authorised(
        request: Request,
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
    ) -> None:
        if sent is not None:
            if not hmac.compare_digest(sent.credentials.encode(), token.encode()):
                raise HTTPException(401, "missing or wrong token")
            return
        cookie = request.cookies.get(SESSION_COOKIE)
        if cookie is None or not hmac.compare_digest(cookie.encode(), session_value.encode()):
            raise HTTPException(401, "missing or wrong token")
        # Cookie sessions must prove the request came from the dashboard's own script
        # (a cross-site form cannot set custom headers), which blocks CSRF.
        if request.method not in {"GET", "HEAD"} and request.headers.get(CSRF_HEADER) != "1":
            raise HTTPException(403, "dashboard request header missing")

    def quality(instrument: str) -> Any:
        quote = quotes.get(instrument)
        return check_events(
            [quote] if quote else [],
            clock(),
            age,
            settings.allow_provenance,
            practice_mode=settings.practice_mode,
        )

    app = FastAPI(title="Akhand Arth engine", docs_url=None, redoc_url=None, openapi_url=None)
    secure = [Depends(authorised)]

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", headers=_DASHBOARD_HEADERS)

    @app.get("/app/{name}", include_in_schema=False)
    def dashboard_asset(name: str) -> FileResponse:
        if name not in _DASHBOARD_ASSETS:
            raise HTTPException(404, "not found")
        return FileResponse(WEB_DIR / name, headers=_DASHBOARD_HEADERS)

    @app.post("/v1/session")
    def open_session(body: SessionIn, request: Request) -> JSONResponse:
        if not hmac.compare_digest(body.token.encode(), token.encode()):
            raise HTTPException(401, "missing or wrong token")
        response = JSONResponse({"session": "open", "mode": "paper"})
        response.set_cookie(
            SESSION_COOKIE,
            session_value,
            httponly=True,
            secure=request.url.scheme == "https",
            samesite="strict",
            max_age=12 * 3600,
            path="/",
        )
        return response

    @app.post("/v1/session/close")
    def close_session() -> JSONResponse:
        response = JSONResponse({"session": "closed"})
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    @app.get("/v1/session", dependencies=secure)
    def session_status() -> dict[str, Any]:
        return {"session": "open", "owner": settings.owner, "mode": "paper"}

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

    @app.get("/v1/departments/implementations", dependencies=secure)
    def department_implementations_status() -> dict[str, Any]:
        """Expose concrete registrations without implying readiness or deployment."""
        for spec in DEFAULT_DEPARTMENT_REGISTRY.departments:
            try:
                department_access.authorize("department-auditor", spec.department_id, TASK_READ)
            except PermissionError as exc:
                raise HTTPException(403, str(exc)) from exc
        snapshot = department_implementations.snapshot()
        registered = sum(1 for item in snapshot.values() if item["orchestrator_registered"])
        return {
            "catalogue_count": len(snapshot),
            "orchestrator_registered_count": registered,
            "pending_implementation_count": len(snapshot) - registered,
            "operational_readiness_asserted": False,
            "departments": snapshot,
        }

    @app.get("/v1/departments/readiness", dependencies=secure)
    def department_readiness() -> Any:
        # This is a conservative snapshot: worker liveness comes from the
        # shared SQLite heartbeat ledger; provider data scopes remain unverified.
        for spec in DEFAULT_DEPARTMENT_REGISTRY.departments:
            try:
                department_access.authorize("department-auditor", spec.department_id, TASK_READ)
            except PermissionError as exc:
                raise HTTPException(403, str(exc)) from exc

        verified_tests = load_verified_department_results(
            os.environ.get("AKHAND_DEPARTMENT_VALIDATION_EVIDENCE_PATH"),
            key_id=os.environ.get("AKHAND_DEPARTMENT_VALIDATION_KEY_ID"),
            public_key_hex=os.environ.get("AKHAND_DEPARTMENT_VALIDATION_PUBLIC_KEY_HEX"),
            expected_revision=os.environ.get("AKHAND_IMPLEMENTATION_REVISION"),
            now=clock(),
            allowed_departments={
                spec.department_id for spec in DEFAULT_DEPARTMENT_REGISTRY.departments
            },
        )
        evidence: dict[str, DepartmentReadinessEvidence] = {}
        for department_id in department_router.registered_department_ids:
            heartbeat = next(
                (
                    item
                    for item in task_store.get_worker_heartbeats()
                    if department_id in item["department_ids"]
                ),
                None,
            )
            runtime_health = "unknown"
            heartbeat_at = None
            if heartbeat is not None:
                runtime_health = {
                    "running": "healthy",
                    "stopped": "unavailable",
                    "degraded": "degraded",
                }[heartbeat["status"]]
                heartbeat_at = datetime.fromisoformat(heartbeat["last_heartbeat_at"])
            evidence[department_id] = DepartmentReadinessEvidence(
                implementation_state="implemented",
                orchestrator_registered=True,
                # A department passes this gate only with a valid signed artifact
                # bound to the exact deployed source revision.
                tests_passed=department_id in verified_tests,
                runtime_health=runtime_health,
                last_heartbeat_at=heartbeat_at,
            )
        return build_department_readiness_report(
            DEFAULT_DEPARTMENT_REGISTRY,
            evidence,
            now=clock(),
        )

    @app.post("/v1/departments/tasks", dependencies=secure)
    def enqueue_department_task(body: RoutedTaskEnvelope) -> dict[str, Any]:
        if body.expires_at <= clock():
            raise HTTPException(422, "department task is already expired")
        if DEFAULT_DEPARTMENT_REGISTRY.get(body.department_id) is None:
            raise HTTPException(422, "department is not registered")
        try:
            department_access.authorize("department-api", body.department_id, TASK_SUBMIT)
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc
        try:
            created = task_store.enqueue(body)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        saved = task_store.get(body.task_id)
        return {
            "accepted": True,
            "duplicate": not created,
            "task_id": body.task_id,
            "correlation_id": body.correlation_id,
            "status": saved["status"] if saved else "unknown",
        }

    @app.get("/v1/departments/tasks/{task_id}", dependencies=secure)
    def department_task_status(task_id: str) -> dict[str, Any]:
        result = task_store.get(task_id)
        if result is None:
            raise HTTPException(404, "department task not found")
        try:
            department_access.authorize("department-api", result["department_id"], TASK_READ)
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc
        return result

    @app.post("/v1/departments/dispatch-next")
    def dispatch_department_task(
        body: DepartmentDispatchIn,
        sent: Annotated[
            HTTPAuthorizationCredentials | None,
            Depends(HTTPBearer(auto_error=False)),
        ],
    ) -> dict[str, Any]:
        # Dispatch has its own cryptographic workload credential. The general
        # application bearer token is deliberately not accepted on this route.
        if department_workload_credentials is None:
            broker.audit.record(
                "workload_auth_denied",
                "department-dispatch",
                actor="system",
                reason="credentials_not_configured",
            )
            raise HTTPException(503, "department worker credentials are not configured")
        if sent is None:
            broker.audit.record(
                "workload_auth_denied",
                "department-dispatch",
                actor="system",
                reason="credential_missing",
            )
            raise HTTPException(401, "missing department worker credential")
        try:
            identity = department_workload_credentials.authenticate(sent.credentials)
        except PermissionError as exc:
            # Never write the supplied bearer token or key material to the audit log.
            broker.audit.record(
                "workload_auth_denied",
                "department-dispatch",
                actor="system",
                reason="credential_invalid_or_revoked",
            )
            raise HTTPException(401, "invalid department worker credential") from exc
        if identity.principal_id != "department-worker":
            broker.audit.record(
                "workload_auth_denied",
                "department-dispatch",
                actor=identity.principal_id,
                credential_id=identity.credential_id,
                reason="wrong_principal",
            )
            raise HTTPException(403, "credential is not assigned to department-worker")
        broker.audit.record(
            "workload_auth_success",
            "department-dispatch",
            actor=identity.principal_id,
            credential_id=identity.credential_id,
            key_id=identity.key_id,
        )
        try:
            worker = department_access.authorize(
                identity.principal_id, "core-research", TASK_DISPATCH
            )
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc
        result = department_router.dispatch_next(
            task_store,
            lease_seconds=body.lease_seconds,
            max_attempts=body.max_attempts,
            allowed_department_ids=worker.department_ids,
        )
        if result is None:
            return {"state": "idle"}
        return {"state": "completed", "dispatch": result}

    @app.post("/v1/market-intelligence/assess", dependencies=secure)
    def market_intelligence_assess(body: MarketIntelligenceRequest) -> Any:
        """Return a deterministic, research-only market assessment."""
        try:
            return assess_market(body, now=clock()).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/v1/technical-analysis/assess", dependencies=secure)
    def technical_analysis_assess(body: TechnicalAnalysisRequest) -> Any:
        """Return deterministic completed-bar technical features, not trade advice."""
        try:
            return assess_technical(body, now=clock()).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/v1/fundamental-analysis/assess", dependencies=secure)
    def fundamental_analysis_assess(body: FundamentalAnalysisRequest) -> Any:
        """Return statement-derived fundamental metrics; no fair value or trade action."""
        return assess_fundamentals(body).model_dump(mode="json")

    @app.post("/v1/quantitative-research/assess", dependencies=secure)
    def quantitative_research_assess(body: QuantResearchRequest) -> Any:
        """Return price-series statistics, not a strategy or trade recommendation."""
        return assess_quant_research(body).model_dump(mode="json")

    @app.post("/v1/risk", dependencies=secure)
    def risk(body: RiskRequest) -> RiskDecision:
        return evaluate_risk(body)

    @app.post("/v1/options/greeks", dependencies=secure)
    def greeks(body: GreeksIn) -> Greeks:
        return black_scholes(**body.model_dump())

    @app.post("/v1/backtest/options", dependencies=secure)
    def options_backtest(body: OptionsBacktestIn) -> dict[str, Any]:
        """Research only: results never create proposals or orders."""
        if body.synthetic is not None:
            source = "SYNTHETIC bars (seeded random walk)"
            bars = intraday_bars(**body.synthetic.model_dump())
        else:
            source = "bars supplied by the caller"
            bars = list(body.bars or ())
        try:
            result = run_options_backtest(body.config, bars)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return result.model_dump(mode="json") | {"bar_source": source, "paper_only": True}

    @app.post("/v1/options/suggest", dependencies=secure)
    def options_suggest(body: SuggestIn) -> dict[str, Any]:
        ideas = suggest_strategies(body)
        return {"ideas": [i.model_dump(mode="json") for i in ideas], "basis": "model prices"}

    @app.post("/v1/options/what-if", dependencies=secure)
    def options_what_if(body: WhatIfIn) -> dict[str, Any]:
        return what_if(body)

    @app.post("/v1/options/chain", dependencies=secure)
    def options_chain(body: ChainIn) -> dict[str, Any]:
        return chain_analytics(body)

    @app.post("/v1/options/basket", dependencies=secure)
    def options_basket(body: BasketIn) -> dict[str, Any]:
        try:
            return basket_preview(body)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/v1/options/payoff", dependencies=secure)
    def payoff(body: PayoffIn) -> Payoff:
        try:
            return analyse_payoff(body.legs, body.costs)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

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
        roles = [item for item in role_catalogue.list_all() if item.department == department_id]
        if not roles:
            raise HTTPException(404, "department not found")
        definitions = {
            item["id"]: item
            for item in json.loads(
                (Path(__file__).resolve().parents[2] / "config" / "agent_registry.json").read_text(
                    encoding="utf-8"
                )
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
    def agent_department_routing(department_id: str, cohort_limit: int) -> dict[str, Any]:
        if not 1 <= cohort_limit <= 5:
            raise HTTPException(422, "cohort_limit must be between 1 and 5")
        cohort = role_catalogue.cohort(department_id, cohort_limit)
        if not cohort:
            raise HTTPException(404, "department not found")
        route = department_runtime_route(department_id)
        return {
            **route,
            "catalogue_role_count": len(
                [role for role in role_catalogue.list_all() if role.department == department_id]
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
                        supervisor_state["processed"] if supervisor_state is not None else 0
                    ),
                    "supervisor_error_type": (
                        supervisor_state["error_type"] if supervisor_state is not None else None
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
            "complete": departments == ["market-intelligence", "quant-research", "risk-guardian"],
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
            report = check_events(
                [q],
                clock(),
                age,
                settings.allow_provenance,
                practice_mode=settings.practice_mode,
            )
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

    @app.post("/v1/order-preview", dependencies=secure)
    def order_preview(body: OrderPreviewRequest) -> Any:
        """Build a short-lived, risk-bounded preview; never submits an order."""
        report = quality(body.instrument)
        if not report.eligible:
            raise HTTPException(409, "; ".join(report.reasons))
        if instruments is not None:
            problems = instruments.problems(
                body.instrument,
                body.lot_size,
                [body.entry_price, body.stop_price],
                clock().astimezone(IST).date(),
            )
            if problems:
                raise HTTPException(409, "; ".join(problems))
        risk_request = RiskRequest(
            capital=settings.capital,
            entry_price=body.entry_price,
            stop_price=body.stop_price,
            side=body.side,
            quantity_multiplier=body.lot_size,
            estimated_round_trip_cost=settings.costs.fixed_round_trip,
            estimated_cost_per_unit=settings.costs.planned_per_unit(
                body.entry_price, body.stop_price
            ),
        )
        preview, decision = build_order_preview(
            body,
            risk_request,
            cost_schedule_source=settings.costs.source,
            cost_schedule_as_of=settings.costs.as_of.isoformat(),
            data_quality_verified=report.eligible,
            now=clock(),
        )
        if preview is None:
            raise HTTPException(
                409,
                {"reason": "order preview denied", "risk_reasons": decision.reasons},
            )
        try:
            preview_ledger.save_preview(preview)
        except PreviewLedgerError as exc:
            raise HTTPException(409, str(exc)) from exc
        broker.audit.record(
            "order_preview_created",
            body.preview_id,
            settings.owner,
            preview_hash=preview.preview_hash,
            instrument=body.instrument,
            mode="preview_only",
            executable=False,
        )
        return preview.model_dump(mode="json")

    @app.post("/v1/order-preview/{preview_id}/approval", dependencies=secure)
    def approve_order_preview(preview_id: str, body: PreviewApprovalIn) -> dict[str, Any]:
        """Atomically persist one YES/NO decision against one exact preview hash."""
        with lock:
            saved = preview_ledger.get_preview(preview_id)
            if saved is None:
                raise HTTPException(404, "order preview not found")
            if saved["execution_mode"] != "preview_only" or saved["executable"]:
                raise HTTPException(409, "preview is not eligible for approval binding")
            try:
                outcome = preview_ledger.decide(
                    preview_id, body.preview_hash, body.decision, clock()
                )
            except PreviewLedgerError as exc:
                broker.audit.record(
                    "order_preview_approval_denied",
                    preview_id,
                    settings.owner,
                    reason=exc.code,
                )
                status = {
                    "not_found": 404,
                    "hash_mismatch": 409,
                    "expired": 409,
                    "already_decided": 409,
                }.get(exc.code, 409)
                raise HTTPException(status, str(exc)) from exc
            broker.audit.record(
                "order_preview_approval_bound",
                preview_id,
                settings.owner,
                preview_hash=body.preview_hash,
                decision=outcome["decision"],
                decided_at=outcome["decided_at"],
                execution_performed=False,
            )
            return {
                "preview_id": preview_id,
                "preview_hash": body.preview_hash,
                "decision": outcome["decision"],
                "decided_at": outcome["decided_at"],
                "approval_bound": True,
                "execution_performed": False,
                "execution_mode": "preview_only",
            }

    @app.post("/v1/reconciliation/orders", dependencies=secure)
    def register_reconciliation_order(body: BrokerOrderRecord) -> dict[str, Any]:
        """Register an expected order for later broker-observation reconciliation only."""
        try:
            reconciliation_store.register(body)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        broker.audit.record(
            "reconciliation_order_registered",
            body.client_order_id,
            settings.owner,
            requested_units=body.requested_units,
            broker_order_id=body.broker_order_id,
        )
        return {"registered": True, "client_order_id": body.client_order_id}

    @app.post("/v1/reconciliation/orders/{client_order_id}/events", dependencies=secure)
    def ingest_reconciliation_event(client_order_id: str, body: BrokerOrderEvent) -> dict[str, Any]:
        """Ingest a broker observation; this endpoint never sends broker commands."""
        try:
            result = reconciliation_store.apply(client_order_id, body)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        broker.audit.record(
            "reconciliation_event_processed",
            client_order_id,
            settings.owner,
            event_id=body.event_id,
            accepted=result.accepted,
            duplicate=result.duplicate,
            requires_kill_switch=result.requires_kill_switch,
            reason=result.reason,
            status=result.record.status.value,
            cumulative_filled_units=result.record.cumulative_filled_units,
        )
        return result.model_dump(mode="json")

    @app.get("/v1/reconciliation/orders/{client_order_id}", dependencies=secure)
    def get_reconciliation_order(client_order_id: str) -> dict[str, Any]:
        record = reconciliation_store.get(client_order_id)
        if record is None:
            raise HTTPException(404, "reconciliation order not found")
        return record.model_dump(mode="json")

    @app.post("/v1/live/readiness", dependencies=secure)
    def live_readiness(body: LiveReadinessEvidence) -> Any:
        """Evaluate release evidence only; this route cannot activate live trading."""
        report = evaluate_live_readiness(body)
        broker.audit.record(
            "live_readiness_evaluated",
            body.broker_name,
            settings.owner,
            ready=report.ready,
            missing_gates=report.missing_gates,
            live_order_submission_available=False,
        )
        return report.model_dump(mode="json")

    @app.get("/v1/paper/state", dependencies=secure)
    def state() -> dict[str, Any]:
        with lock:
            return {
                "mode": "paper",
                "practice_mode": settings.practice_mode,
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
    output_vars = (
        "AKHAND_DEPARTMENT_CREDENTIAL_KEY_ID",
        "AKHAND_DEPARTMENT_CREDENTIAL_KEY_HEX",
        "AKHAND_DEPARTMENT_WORKLOAD_CREDENTIAL",
    )
    if any(os.environ.get(name, "").strip() for name in output_vars):
        # Partially configured department output security still fails closed.
        output_adapter, output_credential = load_department_output_runtime(folder)
    else:
        # Not configured: the department output adapter stays off; core-research
        # results are then kept in-process only. Paper trading is unaffected.
        output_adapter, output_credential = None, None
    worker_key_id = os.environ.get("AKHAND_DEPARTMENT_WORKER_KEY_ID", "").strip()
    worker_key_hex = os.environ.get("AKHAND_DEPARTMENT_WORKER_KEY_HEX", "").strip()
    if not worker_key_id or not worker_key_hex:
        worker_credentials = None
    else:
        try:
            worker_key = bytes.fromhex(worker_key_hex)
        except ValueError as exc:
            raise RuntimeError("department worker key must be hexadecimal") from exc
        if len(worker_key) < 32:
            raise RuntimeError("department worker key must contain at least 32 bytes")
        worker_credentials = WorkloadCredentialManager(
            {worker_key_id: worker_key},
            worker_key_id,
            revoked_ids=SqliteCredentialRevocationStore(
                folder / "department_worker_revocations.db"
            ),
        )
    return create_app(
        settings,
        os.environ["AKHAND_API_TOKEN"],
        folder,
        department_output_adapter=output_adapter,
        department_output_credential=output_credential,
        department_workload_credentials=worker_credentials,
    )
