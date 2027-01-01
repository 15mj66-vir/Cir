"""HTTP API so the Floot app can use this engine. Paper only: there is no broker route.

Run: AKHAND_API_TOKEN=<32+ random characters> \
     AKHAND_GUARDIAN_KEYS_JSON='{"risk-guardian-primary":"<64+ hex chars>"}' \
     AKHAND_DATA_DIR=./data uvicorn --factory akhand_arth.api:from_env
The API token and Guardian HMAC keys belong in server-side secret storage.
Never put them in browser code or committed files.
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
from pydantic import Field

from .audit import AuditLog
from .contracts import (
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
from .guardian_nonce_ledger import GuardianNonceLedger
from .guardian_verifier import GuardianVerdictVerifier
from .instruments import InstrumentMaster
from .market_data import QuoteEvent
from .model_gateway import ModelGateway
from .options import Greeks, Leg, OptionKind, Payoff, analyse_payoff, black_scholes
from .paper import GateError, PaperBroker, PortfolioLimits
from .risk import evaluate_risk
from .store import SqliteStore

Positive = Annotated[float, Field(gt=0)]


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
    guardian_verdict: dict[str, Any] | None = None


class QuoteIn(Contract):
    quote: QuoteEvent


class CloseIn(Contract):
    reason: Literal["manual"] = "manual"


class KillIn(Contract):
    reason: str = Field(min_length=1, max_length=200)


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
    guardian_keys: dict[str, bytes] | None = None,
    allow_unguarded_for_tests: bool = False,
    model_gateway: ModelGateway | None = None,
) -> FastAPI:
    if not guardian_keys and not allow_unguarded_for_tests:
        raise ValueError(
            "Risk Guardian keys are required; unguarded mode is restricted to explicit tests"
        )
    if len(token) < 32:
        raise ValueError("the API token must have at least 32 characters")
    folder = Path(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    store = SqliteStore(folder / "paper.db")
    guardian_verifier = (
        GuardianVerdictVerifier(guardian_keys, clock=clock) if guardian_keys else None
    )
    guardian_ledger = (
        GuardianNonceLedger(connection=store.connection) if guardian_verifier else None
    )
    broker = PaperBroker(
        settings.capital,
        settings.costs,
        settings.limits,
        AuditLog(folder / "audit.jsonl"),
        clock,
        store=store,
        instruments=instruments,
        guardian_verifier=guardian_verifier,
        guardian_nonce_ledger=guardian_ledger,
    )
    lock = Lock()  # FastAPI runs these handlers in threads; the broker is single-threaded
    proposals: dict[str, TradeProposal] = {}
    quotes: dict[str, QuoteEvent] = {}
    age = timedelta(seconds=settings.quote_max_age_seconds)
    gateway = model_gateway or ModelGateway()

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

    @app.exception_handler(GateError)
    def denied(_: Request, exc: GateError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, 409)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": "paper"}

    @app.get("/v1/models/providers", dependencies=secure)
    def model_providers() -> dict[str, Any]:
        """Expose configured provider/model IDs only; never return credentials."""
        return {"mode": "advisory_only", "providers": gateway.available_providers()}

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
            if body.decision is ApprovalDecision.NO:
                del proposals[proposal_id]
                broker.audit.record("rejected", proposal_id, settings.owner)
                return {"state": "rejected"}
            approval = ApprovalRecord(
                proposal_id=proposal_id,
                proposal_hash=body.proposal_hash,
                decision=body.decision,
                approver=settings.owner,
                approved_at=clock(),
            )
            order = broker.submit(
                proposal, approval, quality(proposal.instrument),
                guardian_verdict=body.guardian_verdict,
            )
            del proposals[proposal_id]  # consume only after the guarded order is accepted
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
    raw_keys = os.environ.get("AKHAND_GUARDIAN_KEYS_JSON")
    if not raw_keys:
        raise ValueError(
            "AKHAND_GUARDIAN_KEYS_JSON is required; configure Guardian HMAC keys server-side"
        )
    try:
        encoded_keys = json.loads(raw_keys)
        if not isinstance(encoded_keys, dict) or not encoded_keys:
            raise ValueError("Guardian key map must be a non-empty JSON object")
        guardian_keys = {
            guardian_id: bytes.fromhex(secret_hex)
            for guardian_id, secret_hex in encoded_keys.items()
        }
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise ValueError(
            "AKHAND_GUARDIAN_KEYS_JSON must map Guardian IDs to hex-encoded keys"
        ) from exc
    return create_app(
        settings, os.environ["AKHAND_API_TOKEN"], folder, guardian_keys=guardian_keys
    )
