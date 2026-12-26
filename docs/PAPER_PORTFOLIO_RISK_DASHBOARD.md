# Paper portfolio risk dashboard

`build_paper_portfolio_risk_dashboard` composes a reconciled paper-account
snapshot, primary portfolio-risk report, independent Risk Guardian report,
asset/sector attribution and optional performance metrics.

## Dashboard fields

- Account equity, cash, marked market value, cash fraction and capital use.
- Realized, unrealized and total P&L.
- Gross exposure and planned open-risk fractions.
- Current drawdown, per-asset weights and sector exposure/P&L.
- Primary risk-gate and Risk Guardian allow/block states.
- Optional performance total return and maximum drawdown.
- Human-readable alerts for primary risk violations, Guardian vetoes and
  Guardian warnings.

## Fail-closed rules

A dashboard cannot be built from an unreconciled accounting journal. It does
not repair accounting drift, estimate missing prices, infer sector mappings or
recalculate risk inputs. Those must be supplied by their authoritative
upstream components. A vetoed Guardian report cannot carry adjusted
allocations. The 1.5% drawdown alert is an emergency review signal, not a
guaranteed maximum loss.

## Operating boundary

All values describe paper-accounting and caller-supplied marks. The dashboard
does not fetch market data, connect to brokers, send orders or replace the
mandatory explicit YES/NO paper-trade approval. No live execution capability
is added.
