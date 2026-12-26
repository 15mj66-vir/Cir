# Strategy Registry & Version Control V1

## Registry model

Each strategy has a stable strategy ID, family and display name. Its executable definition is stored as canonical JSON and SHA-256 fingerprint. Definitions are append-only: changing rules or parameters creates a new version instead of overwriting an existing one.

## Version lifecycle

- `DRAFT`: created but not approved for activation.
- `ACTIVE`: explicitly selected for paper evaluation.
- `RETIRED`: superseded or withdrawn; retired versions cannot be reactivated.

Activating a new version automatically retires the previous active version and records both lifecycle events. Version definitions and their fingerprints remain available for audit.

## Trade lineage

Paper BUY-fill strategy metadata now includes strategy ID and strategy version, family, planned risk, setup tag, and approval request ID. The lifecycle entry method carries the strategy version into the atomic accounting write. Strategy performance reports group closed FIFO segments by both strategy ID and version.

The registry and paper accounting currently share a logical strategy identity but do not yet enforce a foreign-key constraint across separate database files. The paper lifecycle currently accepts a supplied strategy ID/version without checking registry existence. Registry-backed entry validation is a remaining integration task; this version does not claim that gate is enforced.

## Validation

Tests cover immutable version creation, restart persistence, JSON validation, duplicate ID rejection, lifecycle transitions, automatic retirement of the previous active version, and audit event history.

## Safety

This is a registry and paper analytics capability only. It does not place orders, fetch market data, or activate a strategy for live execution.
