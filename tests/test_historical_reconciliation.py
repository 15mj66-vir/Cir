from datetime import timedelta
from pathlib import Path

from akhand_arth.historical_data import HistoricalDataProvenance, load_historical_csv
from akhand_arth.historical_reconciliation import reconcile_historical_sources


def dataset(
    tmp_path: Path,
    name: str,
    rows: str,
    *,
    instrument_id: str = "NIFTY-TEST",
    interval: timedelta = timedelta(minutes=1),
    entitled: bool = True,
):
    path = tmp_path / f"{name}.csv"
    path.write_text("time,open,high,low,close,volume\n" + rows, encoding="utf-8")
    provenance = HistoricalDataProvenance(
        source_name=name,
        source_kind="licensed_vendor",
        entitled=entitled,
        timezone_name="Asia/Kolkata",
        instrument_id=instrument_id,
        interval=interval,
        expected_interval=timedelta(minutes=1),
    )
    return load_historical_csv(path, provenance=provenance)


def rows(second_close="102", second_volume="12"):
    return (
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        f"2026-12-01T09:16:00+05:30,101,103,100,{second_close},{second_volume}\n"
    )


def test_matching_independent_sources_are_eligible(tmp_path):
    primary = dataset(tmp_path, "vendor-A", rows())
    secondary = dataset(tmp_path, "vendor-B", rows())
    report = reconcile_historical_sources(primary, secondary)
    assert report.eligible_for_signal
    assert report.matched_bars == 2
    assert not report.discrepancies


def test_price_disagreement_blocks_signal_eligibility(tmp_path):
    primary = dataset(tmp_path, "vendor-A", rows())
    secondary = dataset(tmp_path, "vendor-B", rows(second_close="103"))
    report = reconcile_historical_sources(primary, secondary)
    assert not report.eligible_for_signal
    assert any(item.field == "close" for item in report.discrepancies)


def test_missing_timestamp_blocks_signal_eligibility(tmp_path):
    primary = dataset(tmp_path, "vendor-A", rows())
    secondary = dataset(
        tmp_path, "vendor-B",
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n",
    )
    report = reconcile_historical_sources(primary, secondary)
    assert not report.eligible_for_signal
    assert report.primary_only_timestamps


def test_unentitled_source_blocks_signal_eligibility(tmp_path):
    primary = dataset(tmp_path, "vendor-A", rows())
    secondary = dataset(tmp_path, "vendor-B", rows(), entitled=False)
    report = reconcile_historical_sources(primary, secondary)
    assert not report.eligible_for_signal
    assert "one or both datasets are not signal-eligible" in report.reasons


def test_different_instruments_and_intervals_are_rejected(tmp_path):
    primary = dataset(tmp_path, "vendor-A", rows())
    secondary = dataset(
        tmp_path, "vendor-B", rows(),
        instrument_id="BANKNIFTY-TEST",
        interval=timedelta(minutes=5),
    )
    report = reconcile_historical_sources(primary, secondary)
    assert not report.eligible_for_signal
    assert "instrument identifiers do not match" in report.reasons
    assert "bar intervals do not match" in report.reasons


def test_negative_tolerance_is_rejected(tmp_path):
    primary = dataset(tmp_path, "vendor-A", rows())
    secondary = dataset(tmp_path, "vendor-B", rows())
    try:
        reconcile_historical_sources(primary, secondary, price_tolerance_bps=-1)
    except ValueError as exc:
        assert "tolerances cannot be negative" in str(exc)
    else:
        raise AssertionError("negative tolerance should be rejected")


def test_different_declared_timezones_block_reconciliation(tmp_path):
    primary = dataset(tmp_path, "vendor-A", rows())
    secondary_path = tmp_path / "vendor-B.csv"
    secondary_path.write_text(
        "time,open,high,low,close,volume\\n" + rows(), encoding="utf-8"
    )
    secondary_provenance = HistoricalDataProvenance(
        source_name="vendor-B", source_kind="licensed_vendor", entitled=True,
        timezone_name="UTC", instrument_id="NIFTY-TEST",
        interval=timedelta(minutes=1), expected_interval=timedelta(minutes=1),
    )
    secondary = load_historical_csv(secondary_path, provenance=secondary_provenance)
    report = reconcile_historical_sources(primary, secondary)
    assert not report.eligible_for_signal
    assert "declared source timezones do not match" in report.reasons
