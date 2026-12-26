from datetime import datetime, timedelta
from pathlib import Path

import pytest

from akhand_arth.historical_data import HistoricalDataProvenance, load_historical_csv
from akhand_arth.historical_store import HistoricalBarStore, HistoricalStoreError


def make_result(tmp_path: Path, rows: str, *, entitled=True):
    path = tmp_path / "bars.csv"
    path.write_text(
        "time,open,high,low,close,volume\n" + rows,
        encoding="utf-8",
    )
    provenance = HistoricalDataProvenance(
        source_name="vendor-A",
        source_kind="licensed_vendor",
        entitled=entitled,
        timezone_name="Asia/Kolkata",
        instrument_id="NIFTY-TEST",
        interval=timedelta(minutes=1),
        expected_interval=timedelta(minutes=1),
    )
    return load_historical_csv(path, provenance=provenance)


def test_ingest_is_idempotent_and_persists_provenance(tmp_path):
    result = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n",
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    first = store.ingest(result)
    second = store.ingest(result)
    assert first["inserted"] == 2
    assert second["inserted"] == 0
    assert second["unchanged"] == 2
    loaded = store.load("NIFTY-TEST", timedelta(minutes=1))
    assert len(loaded) == 2
    assert all(row["batch_id"] == first["batch_id"] for row in loaded)
    assert all(row["entitled"] and row["eligible_for_signal"] for row in loaded)
    assert all(row["sha256"] == result.report.sha256 for row in loaded)
    store.close()


def test_unentitled_history_can_be_stored_for_research_but_not_signal(tmp_path):
    result = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,100,102,99,101,10\n", entitled=False
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    stored = store.ingest(result)
    assert stored["eligible_for_signal"] is False
    store.close()


def test_conflicting_reingestion_rolls_back(tmp_path):
    first = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
    )
    second = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,100,104,99,103,10\n"
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(first)
    with pytest.raises(HistoricalStoreError, match="conflicting historical bar"):
        store.ingest(second)
    bars = store.load("NIFTY-TEST", timedelta(minutes=1))
    assert len(bars) == 1
    assert bars[0]["close"] == 101
    store.close()


def test_research_ineligible_history_is_rejected(tmp_path):
    result = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,nan,102,99,101,10\n"
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    with pytest.raises(HistoricalStoreError, match="research-ineligible"):
        store.ingest(result)
    store.close()


def test_backfill_planner_groups_missing_windows_without_filling(tmp_path):
    result = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:18:00+05:30,101,103,100,102,12\n",
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(result)
    windows = store.plan_backfill(
        "NIFTY-TEST",
        timedelta(minutes=1),
        start=datetime.fromisoformat("2026-12-01T09:15:00+05:30"),
        end=__import__("datetime").datetime.fromisoformat("2026-12-01T09:18:00+05:30"),
    )
    assert windows == [
        (
            __import__("datetime").datetime.fromisoformat("2026-12-01T09:16:00+05:30"),
            __import__("datetime").datetime.fromisoformat("2026-12-01T09:17:00+05:30"),
        )
    ]
    store.close()


def test_backfill_requires_aware_dates_and_bounds(tmp_path):
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    with pytest.raises(ValueError, match="start must be timezone-aware"):
        store.plan_backfill(
            "NIFTY-TEST", timedelta(minutes=1),
            start=datetime(2026, 12, 1, 9, 15),
            end=__import__("datetime").datetime.fromisoformat("2026-12-01T09:20:00+05:30"),
        )
    store.close()


def test_load_rejects_implicit_mix_of_multiple_sources(tmp_path):
    first = make_result(
        tmp_path,
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n",
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    store.ingest(first)

    second_path = tmp_path / "bars-second.csv"
    second_path.write_text(
        "time,open,high,low,close,volume\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n",
        encoding="utf-8",
    )
    second_provenance = HistoricalDataProvenance(
        source_name="vendor-B", source_kind="licensed_vendor", entitled=True,
        timezone_name="Asia/Kolkata", instrument_id="NIFTY-TEST",
        interval=timedelta(minutes=1), expected_interval=timedelta(minutes=1),
    )
    store.ingest(load_historical_csv(second_path, provenance=second_provenance))

    with pytest.raises(HistoricalStoreError, match="multiple historical sources"):
        store.load("NIFTY-TEST", timedelta(minutes=1))
    assert store.load(
        "NIFTY-TEST", timedelta(minutes=1), source_name="vendor-A"
    )[0]["source_name"] == "vendor-A"
    store.close()


def test_batch_version_identity_includes_entitlement_and_manifest_is_listed(tmp_path):
    entitled = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,100,102,99,101,10\n", entitled=True
    )
    unentitled = make_result(
        tmp_path, "2026-12-01T09:15:00+05:30,100,102,99,101,10\n", entitled=False
    )
    store = HistoricalBarStore(tmp_path / "history.sqlite")
    first = store.ingest(entitled)
    second = store.ingest(unentitled)
    assert first["batch_id"] != second["batch_id"]
    manifests = store.list_batches(instrument_id="NIFTY-TEST")
    assert len(manifests) == 2
    assert {item["eligible_for_signal"] for item in manifests} == {True, False}
    assert {item["sha256"] for item in manifests} == {entitled.report.sha256}
    store.close()
