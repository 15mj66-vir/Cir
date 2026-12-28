"""Validated SQLite storage for paper-trading state.

The caller serializes access. Corrupt or incompatible state fails closed: it is
never silently treated as an empty portfolio.
"""
from __future__ import annotations

import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any


class SqliteStore:
    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK (id = 1), body TEXT)"
        )

    @property
    def connection(self) -> sqlite3.Connection:
        """The owned connection for tightly scoped same-database transactions."""
        return self._db

    @contextmanager
    def transaction(self):
        """Serialize a caller-owned write transaction across paper and safety tables."""
        if self._db.in_transaction:
            raise RuntimeError("nested store transactions are not supported")
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield self._db
            self._db.execute("COMMIT")
        except BaseException:
            # KeyboardInterrupt/SystemExit and task cancellation must not leak
            # an open write transaction or leave nonce/order state half-applied.
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    @staticmethod
    def _finite_number(value: Any, field: str, *, positive: bool = False) -> None:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"paper state is corrupt: {field} must be a finite number")
        if positive and value <= 0:
            raise ValueError(f"paper state is corrupt: {field} must be positive")

    @classmethod
    def _validate(cls, state: Any) -> dict[str, Any]:
        if not isinstance(state, dict) or set(state) != {
            "orders", "positions", "killed", "day", "realised_today"
        }:
            raise ValueError("paper state is corrupt: unsupported state schema")
        if not isinstance(state["orders"], dict) or not isinstance(state["positions"], dict):
            raise ValueError("paper state is corrupt: orders and positions must be objects")
        if type(state["killed"]) is not bool:
            raise ValueError("paper state is corrupt: killed must be boolean")
        try:
            date.fromisoformat(state["day"])
        except (TypeError, ValueError) as exc:
            raise ValueError("paper state is corrupt: invalid trading day") from exc
        cls._finite_number(state["realised_today"], "realised_today")

        for key, record in state["orders"].items():
            if (
                not isinstance(key, str)
                or not key
                or not isinstance(record, list)
                or len(record) != 5
            ):
                raise ValueError("paper state is corrupt: malformed order record")
            proposal, units, status, filled, average = record
            if not isinstance(proposal, dict):
                raise ValueError("paper state is corrupt: order proposal must be an object")
            cls._finite_number(units, f"order {key} units", positive=True)
            cls._finite_number(filled, f"order {key} filled")
            cls._finite_number(average, f"order {key} average")
            if proposal.get("proposal_id") != key:
                raise ValueError(f"paper state is corrupt: proposal/order ID mismatch for {key}")
            if filled < 0 or filled > units or average < 0 or (filled == 0) != (average == 0):
                raise ValueError(f"paper state is corrupt: invalid order quantities for {key}")
            if not isinstance(status, str) or status not in {
                "open", "partial", "filled", "cancelled"
            }:
                raise ValueError(f"paper state is corrupt: invalid order state for {key}")
            if (status == "open" and filled != 0) or (
                status == "partial" and not 0 < filled < units
            ):
                raise ValueError(f"paper state is corrupt: order state/quantity mismatch for {key}")
            if status == "filled" and filled != units:
                raise ValueError(
                    f"paper state is corrupt: filled order quantity mismatch for {key}"
                )

        for key, record in state["positions"].items():
            if not isinstance(key, str) or key not in state["orders"]:
                raise ValueError("paper state is corrupt: position has no matching order")
            if not isinstance(record, list) or len(record) != 3:
                raise ValueError(f"paper state is corrupt: malformed position {key}")
            units, average, stop = record
            cls._finite_number(units, f"position {key} units", positive=True)
            cls._finite_number(average, f"position {key} average", positive=True)
            cls._finite_number(stop, f"position {key} stop", positive=True)
            order = state["orders"][key]
            if units != order[3] or order[3] <= 0:
                raise ValueError(f"paper state is corrupt: position/order mismatch for {key}")
        return state

    def load(self) -> dict[str, Any] | None:
        integrity = self._db.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise ValueError("paper database integrity check failed; trading must remain disabled")
        row = self._db.execute("SELECT body FROM state WHERE id = 1").fetchone()
        if not row:
            return None

        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid JSON numeric constant: {value}")

        try:
            state = json.loads(row[0], parse_constant=reject_constant)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ValueError(
                "paper state is corrupt: invalid JSON; trading must remain disabled"
            ) from exc
        return self._validate(state)

    def save(self, state: dict[str, Any]) -> None:
        validated = self._validate(state)
        body = json.dumps(validated, allow_nan=False)
        self._db.execute("INSERT OR REPLACE INTO state VALUES (1, ?)", (body,))

    def save_in_transaction(self, state: dict[str, Any]) -> None:
        """Persist validated paper state without committing the caller's transaction."""
        if not self._db.in_transaction:
            raise RuntimeError("an active store transaction is required")
        validated = self._validate(state)
        body = json.dumps(validated, allow_nan=False)
        self._db.execute("INSERT OR REPLACE INTO state VALUES (1, ?)", (body,))

    def close(self) -> None:
        self._db.close()
