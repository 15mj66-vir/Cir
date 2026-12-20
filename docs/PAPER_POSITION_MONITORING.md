# Paper Position Monitoring and Protective Brackets

The paper order lifecycle exposes open_positions(), which returns all orders with positive filled-but-not-exited quantity. A cancelled partially filled order remains an open position: cancellation removes only its unfilled remainder, and stop/target monitoring remains active for the filled quantity.

A fill is rejected if its price is already beyond the protective stop or target. This avoids creating a newly filled simulated position whose configured bracket is already invalid.

## Important boundaries

- This is state inspection and deterministic simulation, not an exchange-side protective order.
- A kill-switch trip must block new proposals; it does not imply that positions are closed.
- Open positions remain open until a valid mark crosses the configured stop/target and the simulator records an assumed exit.
- If market data is absent or stale, the position must remain open/unknown; never infer a close or a safe exit.
- A mark-triggered exit price is an observed simulated mark, not a guaranteed fill.
- Position exposure and P&L require contract multiplier, currency, fees, slippage and fresh quote provenance; do not report them until those inputs are validated.
