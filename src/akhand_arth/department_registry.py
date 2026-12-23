"""Fail-closed catalogue and capability permissions for the 20 departments."""

from __future__ import annotations

from dataclasses import dataclass

TASK_SUBMIT = "task.submit"
TASK_READ = "task.read"
TASK_DISPATCH = "task.dispatch"
FINDING_WRITE = "finding.write"

_FORBIDDEN_CAPABILITIES = frozenset(
    {
        "broker.order.place",
        "broker.order.modify",
        "broker.order.cancel",
        "broker.live.execute",
        "trade.approve",
        "risk.override",
        "kill_switch.disable",
    }
)


@dataclass(frozen=True, slots=True)
class DepartmentSpec:
    department_id: str
    name: str
    owner: str
    input_scopes: tuple[str, ...]
    output_scopes: tuple[str, ...]
    dependencies: tuple[str, ...]
    permissions: frozenset[str]
    enabled: bool = False

    def __post_init__(self) -> None:
        if not self.department_id.strip() or not self.owner.strip():
            raise ValueError("department ID and owner are required")
        forbidden = self.permissions & _FORBIDDEN_CAPABILITIES
        if forbidden:
            raise ValueError(f"forbidden department capabilities: {sorted(forbidden)}")


_BASE_TASK_PERMISSIONS = frozenset({TASK_SUBMIT, TASK_READ, TASK_DISPATCH, FINDING_WRITE})


def _spec(
    department_id: str,
    name: str,
    owner: str,
    inputs: tuple[str, ...],
    outputs: tuple[str, ...],
    dependencies: tuple[str, ...] = (),
) -> DepartmentSpec:
    return DepartmentSpec(
        department_id=department_id,
        name=name,
        owner=owner,
        input_scopes=inputs,
        output_scopes=outputs,
        dependencies=dependencies,
        permissions=_BASE_TASK_PERMISSIONS,
        enabled=True,
    )


_DEFAULT_SPECS = (
    _spec(
        "core-research",
        "Central Super Brain",
        "owner.central-super-brain",
        ("task.envelope", "department.finding", "system.health"),
        ("task.route", "cross-review.advisory"),
        ("audit-self-correction", "security-governance"),
    ),
    _spec(
        "market-intelligence",
        "Market Intelligence",
        "owner.market-intelligence",
        ("market.event", "market.breadth", "instrument.universe"),
        ("market.regime", "market.context"),
        ("data-engineering",),
    ),
    _spec(
        "technical-analysis",
        "Technical Analysis",
        "owner.technical-analysis",
        ("market.bar", "instrument.metadata"),
        ("technical.feature", "technical.setup"),
        ("data-engineering",),
    ),
    _spec(
        "fundamental-analysis",
        "Fundamental Analysis",
        "owner.fundamental-analysis",
        ("issuer.financials", "issuer.filing", "corporate-action"),
        ("fundamental.feature",),
        ("data-engineering",),
    ),
    _spec(
        "quantitative-research",
        "Quantitative Research",
        "owner.quantitative-research",
        ("research.feature-series", "benchmark.dataset"),
        ("quant.model-output", "quant.validation"),
        ("data-engineering",),
    ),
    _spec(
        "options-intelligence",
        "Options Intelligence",
        "owner.options-intelligence",
        ("options.chain", "market.rate", "market.volatility"),
        ("options.greeks", "options.payoff"),
        ("data-engineering",),
    ),
    _spec(
        "futures-commodities",
        "Futures & Commodities",
        "owner.futures-commodities",
        ("futures.quote", "futures.contract", "instrument.metadata"),
        ("futures.feature",),
        ("data-engineering",),
    ),
    _spec(
        "order-flow-microstructure",
        "Order Flow & Microstructure",
        "owner.order-flow",
        ("market.trade", "market.quote", "market.depth"),
        ("microstructure.feature",),
        ("data-engineering",),
    ),
    _spec(
        "strategy-generation",
        "Strategy Generation",
        "owner.strategy-generation",
        ("strategy.taxonomy", "research.feature", "strategy.constraint"),
        ("strategy.candidate",),
        ("quantitative-research", "probability-intelligence"),
    ),
    _spec(
        "backtesting-simulation",
        "Backtesting & Simulation",
        "owner.backtesting",
        ("historical.market-event", "strategy.version", "cost.schedule"),
        ("backtest.report", "walk-forward.report"),
        ("data-engineering", "strategy-generation"),
    ),
    _spec(
        "risk-management",
        "Risk Management",
        "owner.risk-management",
        ("strategy.candidate", "portfolio.state", "market.quality"),
        ("risk.decision",),
        ("data-engineering",),
    ),
    _spec(
        "capital-allocation",
        "Capital Allocation",
        "owner.capital-allocation",
        ("risk.decision", "portfolio.exposure", "capital.limit"),
        ("allocation.proposal",),
        ("risk-management",),
    ),
    _spec(
        "execution-intelligence",
        "Execution Intelligence",
        "owner.execution",
        ("paper.approved-proposal", "market.quote", "execution.constraint"),
        ("paper.order-event", "paper.fill-event"),
        ("risk-management", "security-governance"),
    ),
    _spec(
        "ai-ml-deep-learning",
        "AI/ML & Deep Learning",
        "owner.ai-ml",
        ("labelled.dataset", "feature.snapshot", "model.evaluation"),
        ("model.prediction", "model.drift-report"),
        ("data-engineering",),
    ),
    _spec(
        "probability-intelligence",
        "Probability Intelligence",
        "owner.probability",
        ("validated.distribution", "backtest.result", "market.regime"),
        ("probability.report", "uncertainty.report"),
        ("quantitative-research",),
    ),
    _spec(
        "market-cycle-intelligence",
        "Market Cycle Intelligence",
        "owner.market-cycle",
        ("historical.market-event", "market.timeframe-feature"),
        ("cycle.hypothesis",),
        ("data-engineering",),
    ),
    _spec(
        "news-event-intelligence",
        "News & Event Intelligence",
        "owner.news-event",
        ("licensed.news", "issuer.filing", "event.calendar"),
        ("event.classification",),
        ("data-engineering",),
    ),
    _spec(
        "data-engineering",
        "Data Engineering",
        "owner.data-engineering",
        ("vendor.event", "broker.event", "instrument.master", "entitlement"),
        ("canonical.market-event", "data.quality-report"),
    ),
    _spec(
        "audit-self-correction",
        "Audit & Self-Correction",
        "owner.audit",
        ("system.action", "system.failure", "evaluation.result"),
        ("audit.event", "quality.report"),
        ("security-governance",),
    ),
    _spec(
        "security-governance",
        "Security & Governance",
        "owner.security",
        ("identity.claim", "permission.request", "system.policy", "kill.state"),
        ("access.decision", "governance.audit"),
    ),
)


class DepartmentRegistry:
    """Immutable-by-convention registry; only explicitly enabled IDs may execute."""

    def __init__(
        self,
        specs: tuple[DepartmentSpec, ...] = _DEFAULT_SPECS,
        *,
        enabled_departments: frozenset[str] | None = None,
    ) -> None:
        by_id = {spec.department_id: spec for spec in specs}
        if len(by_id) != len(specs):
            raise ValueError("department IDs must be unique")
        if len(by_id) != 20:
            raise ValueError("the department catalogue must contain exactly 20 departments")
        for spec in specs:
            unknown_dependencies = set(spec.dependencies) - by_id.keys()
            if unknown_dependencies:
                raise ValueError(
                    f"department {spec.department_id} has unknown dependencies: "
                    f"{sorted(unknown_dependencies)}"
                )
            if spec.department_id in spec.dependencies:
                raise ValueError(f"department {spec.department_id} cannot depend on itself")

        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(department_id: str) -> None:
            if department_id in visiting:
                raise ValueError("department dependency graph contains a cycle")
            if department_id in visited:
                return
            visiting.add(department_id)
            for dependency in by_id[department_id].dependencies:
                visit(dependency)
            visiting.remove(department_id)
            visited.add(department_id)

        for department_id in by_id:
            visit(department_id)
        enabled = (
            enabled_departments
            if enabled_departments is not None
            else frozenset(spec.department_id for spec in specs if spec.enabled)
        )
        unknown = enabled - by_id.keys()
        if unknown:
            raise ValueError(f"cannot enable unknown departments: {sorted(unknown)}")
        self._specs = by_id
        self._enabled = frozenset(enabled)

    @property
    def departments(self) -> tuple[DepartmentSpec, ...]:
        return tuple(self._specs.values())

    @property
    def enabled_ids(self) -> frozenset[str]:
        return self._enabled

    def get(self, department_id: str) -> DepartmentSpec | None:
        return self._specs.get(department_id)

    def require_enabled(self, department_id: str) -> DepartmentSpec:
        """Return an enabled department without implying an operational service."""
        spec = self.get(department_id)
        if spec is None:
            raise ValueError(f"department is not registered: {department_id}")
        if department_id not in self._enabled:
            raise ValueError(f"department is disabled: {department_id}")
        return spec

    def require_access(self, department_id: str, permission: str) -> DepartmentSpec:
        spec = self.get(department_id)
        if spec is None:
            raise ValueError(f"department is not registered: {department_id}")
        if department_id not in self._enabled:
            raise ValueError(f"department is disabled: {department_id}")
        if permission not in spec.permissions:
            raise ValueError(f"department {department_id} lacks permission: {permission}")
        return spec


DEFAULT_DEPARTMENT_REGISTRY = DepartmentRegistry()
