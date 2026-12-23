"""Durable, one-time order-preview and approval ledger.

This store records previews and human decisions only. It has no broker interface.
SQLite transactions serialize competing approvals and reject replayed decisions.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .contracts import ApprovalDecision


class PreviewLedgerError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class SqliteOrderPreviewStore:
    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS order_previews (
                preview_id TEXT PRIMARY KEY,
                preview_hash TEXT NOT NULL,
                payload TEXT NOT NULL,
                decision TEXT,
                decided_at TEXT,
                CHECK (decision IS NULL OR decision IN ('yes', 'no'))
            )"""
        )

    def save_preview(self, preview: Any) -> None:
        payload = preview.model_dump_json()
        try:
            self._db.execute(
                "INSERT INTO order_previews(preview_id, preview_hash, payload) VALUES (?, ?, ?)",
                (preview.preview_id, preview.preview_hash, payload),
            )
        except sqlite3.IntegrityError as exc:
            raise PreviewLedgerError("duplicate_preview", "preview ID already exists") from exc

    def get_preview(self, preview_id: str) -> dict[str, Any] | None:
        row = self._db.execute(
            "SELECT payload, decision, decided_at FROM order_previews WHERE preview_id = ?",
            (preview_id,),
        ).fetchone()
        if row is None:
            return None
        payload = json.loads(row[0])
        payload["decision"] = row[1]
        payload["decided_at"] = row[2]
        return payload

    def decide(
        self,
        preview_id: str,
        preview_hash: str,
        decision: ApprovalDecision,
        now: datetime,
    ) -> dict[str, str]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                "SELECT preview_hash, payload, decision FROM order_previews WHERE preview_id = ?",
                (preview_id,),
            ).fetchone()
            if row is None:
                raise PreviewLedgerError("not_found", "order preview not found")
            stored_hash, payload_text, prior = row
            if stored_hash != preview_hash:
                raise PreviewLedgerError(
                    "hash_mismatch", "approval hash does not match this preview"
                )
            payload = json.loads(payload_text)
            expires_at = datetime.fromisoformat(payload["expires_at"])
            if now >= expires_at:
                raise PreviewLedgerError("expired", "order preview expired; create a new preview")
            if prior is not None:
                raise PreviewLedgerError(
                    "already_decided", "this preview already has a final decision"
                )
            decided_at = now.isoformat()
            self._db.execute(
                "UPDATE order_previews SET decision = ?, decided_at = ? "
                "WHERE preview_id = ? AND decision IS NULL",
                (decision.value, decided_at, preview_id),
            )
            self._db.execute("COMMIT")
            return {"decision": decision.value, "decided_at": decided_at}
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    def close(self) -> None:
        self._db.close()
