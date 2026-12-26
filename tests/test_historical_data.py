from datetime import timedelta
from pathlib import Path

import pytest

from akhand_arth.historical_data import HistoricalDataProvenance, load_historical_csv


def provenance(*, entitled=True, expected_interval=None):
    return HistoricalDataProvenance(
        source_name="fixture",
        source_kind="licensed_vendor",
        entitled=entitled,
        timezone_name="Asia/Kolkata",
        instrument_id="NIFTY-TEST",
        interval=timedelta(minutes=1),
        expected_interval=expected_interval,
    )


def write_csv(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "history.csv"
    path.write_text(body, encoding="utf-8")
    return path


def test_valid_history_is_signal_eligible_and_has_hash(tmp_path):
    path = write_csv(
        tmp_path,
        "time,open,high,low,close,volume\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n",
    )
    result = load_historical_csv(
        path, provenance=provenance(entitled=True, expected_interval=timedelta(minutes=1))
    )
    assert len(result.bars) == 2
    assert result.report.eligible_for_research
    assert result.report.eligible_for_signal
    assert len(result.report.sha256) == 64


def test_unentitled_history_is_research_only(tmp_path):
    path = write_csv(
        tmp_path,
        "time,open,high,low,close,volume\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n",
    )
    result = load_historical_csv(path, provenance=provenance(entitled=False))
    assert result.report.eligible_for_research
    assert not result.report.eligible_for_signal
    assert "source entitlement is not verified" in result.report.warnings


def test_duplicate_timestamps_block_signal_eligibility(tmp_path):
    path = write_csv(
        tmp_path,
        "time,open,high,low,close,volume\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:15:00+05:30,101,103,100,102,12\n",
    )
    result = load_historical_csv(path, provenance=provenance())
    assert result.report.duplicate_timestamps
    assert not result.report.eligible_for_research
    assert not result.report.eligible_for_signal


def test_out_of_order_rows_are_reported(tmp_path):
    path = write_csv(
        tmp_path,
        "time,open,high,low,close,volume\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n",
    )
    result = load_historical_csv(path, provenance=provenance())
    assert result.report.out_of_order_timestamps
    assert not result.report.eligible_for_research
    assert not result.report.eligible_for_signal


def test_missing_interval_is_reported_without_filling_data(tmp_path):
    path = write_csv(
        tmp_path,
        "time,open,high,low,close,volume\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:17:00+05:30,101,103,100,102,12\n",
    )
    result = load_historical_csv(
        path, provenance=provenance(expected_interval=timedelta(minutes=1))
    )
    assert len(result.bars) == 2
    assert result.report.missing_intervals
    assert not result.report.eligible_for_signal


@pytest.mark.parametrize(
    "row",
    [
        "2026-12-01T09:15:00,100,102,99,101,10",
        "2026-12-01T09:15:00+05:30,nan,102,99,101,10",
        "2026-12-01T09:15:00+05:30,100,99,98,101,10",
        "2026-12-01T09:15:00+05:30,100,102,99,101,-1",
    ],
)
def test_invalid_bar_rows_are_reported_and_block_research(tmp_path, row):
    path = write_csv(tmp_path, "time,open,high,low,close,volume\n" + row + "\n")
    result = load_historical_csv(path, provenance=provenance())
    assert result.report.invalid_rows
    assert not result.report.eligible_for_research
    assert not result.report.eligible_for_signal


def test_missing_columns_fail_closed(tmp_path):
    path = write_csv(tmp_path, "time,open,close\n2026-12-01T09:15:00+05:30,100,101\n")
    result = load_historical_csv(path, provenance=provenance())
    assert result.report.invalid_rows
    assert not result.report.eligible_for_research


def test_max_rows_limit_is_enforced(tmp_path):
    path = write_csv(
        tmp_path,
        "time,open,high,low,close,volume\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\n"
        "2026-12-01T09:16:00+05:30,101,103,100,102,12\n",
    )
    result = load_historical_csv(path, provenance=provenance(), max_rows=1)
    assert result.report.invalid_rows
    assert "row limit exceeded" in result.report.invalid_rows[-1][1]
    assert not result.report.eligible_for_research


def test_provenance_rejects_invalid_source_and_intervals():
    with pytest.raises(ValueError, match="source_name and instrument_id"):
        HistoricalDataProvenance(
            source_name="",
            source_kind="licensed_vendor",
            entitled=True,
            timezone_name="Asia/Kolkata",
            instrument_id="NIFTY",
            interval=timedelta(minutes=1),
        )
    with pytest.raises(ValueError, match="unsupported historical source_kind"):
        HistoricalDataProvenance(
            source_name="vendor",
            source_kind="unknown",
            entitled=True,
            timezone_name="Asia/Kolkata",
            instrument_id="NIFTY",
            interval=timedelta(minutes=1),
        )
    with pytest.raises(ValueError, match="interval must be positive"):
        HistoricalDataProvenance(
            source_name="vendor",
            source_kind="licensed_vendor",
            entitled=True,
            timezone_name="Asia/Kolkata",
            instrument_id="NIFTY",
            interval=timedelta(0),
        )
    with pytest.raises(ValueError, match="expected_interval must be positive"):
        HistoricalDataProvenance(
            source_name="vendor",
            source_kind="licensed_vendor",
            entitled=True,
            timezone_name="Asia/Kolkata",
            instrument_id="NIFTY",
            interval=timedelta(minutes=1),
            expected_interval=timedelta(0),
        )


def test_loader_rejects_invalid_limits_and_non_utf8_file(tmp_path):
    path = write_csv(tmp_path, "time,open,high,low,close,volume\\n")
    with pytest.raises(ValueError, match="max_rows must be positive"):
        load_historical_csv(path, provenance=provenance(), max_rows=0)
    path.write_bytes(b"\\xff")
    result = load_historical_csv(path, provenance=provenance())
    assert not result.report.eligible_for_research
    assert result.report.invalid_rows[0][1] == "file is not valid UTF-8"


def test_user_file_source_is_warned_and_empty_csv_is_rejected(tmp_path):
    user_file = HistoricalDataProvenance(
        source_name="uploaded",
        source_kind="user_file",
        entitled=True,
        timezone_name="Asia/Kolkata",
        instrument_id="NIFTY-TEST",
        interval=timedelta(minutes=1),
    )
    path = write_csv(
        tmp_path,
        "time,open,high,low,close,volume\\n"
        "2026-12-01T09:15:00+05:30,100,102,99,101,10\\n",
    )
    result = load_historical_csv(path, provenance=user_file)
    assert any("user-supplied file" in warning for warning in result.report.warnings)
    empty = write_csv(tmp_path, "time,open,high,low,close,volume\\n")
    empty_result = load_historical_csv(empty, provenance=provenance())
    assert not empty_result.report.eligible_for_research
    assert "CSV contains no data rows" in empty_result.report.invalid_rows[0][1]
