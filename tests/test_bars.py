import pytest

from akhand_arth.bars import BarCSVError, load_bars_csv

HEADER = "time,open,high,low,close,volume\n"
ROW_1 = "2026-12-01T09:15:00+05:30,100,105,99,103,1200\n"
ROW_2 = "2026-12-01T09:16:00+05:30,103,106,102,105,1400\n"


def write_csv(tmp_path, content: str, name: str = "history.csv"):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_valid_timezone_aware_ohlcv_and_ignores_extra_columns(tmp_path):
    path = write_csv(
        tmp_path,
        "symbol," + HEADER.rstrip() + "\n"
        + "NIFTY," + ROW_1.rstrip() + "\n"
        + "NIFTY," + ROW_2.rstrip() + "\n",
    )

    bars = load_bars_csv(path)

    assert len(bars) == 2
    assert bars[0].time.utcoffset().total_seconds() == 19_800
    assert bars[1].close == 105
    assert bars[1].volume == 1400


def test_accepts_utf8_bom(tmp_path):
    path = tmp_path / "bom.csv"
    path.write_text(HEADER + ROW_1, encoding="utf-8-sig")

    assert len(load_bars_csv(path)) == 1


def test_rejects_missing_required_columns(tmp_path):
    path = write_csv(tmp_path, "time,open,high,low,close\n" + ROW_1)

    with pytest.raises(BarCSVError, match="missing required columns: volume"):
        load_bars_csv(path)


def test_rejects_duplicate_headers_after_normalization(tmp_path):
    path = write_csv(
        tmp_path,
        "time, open,high,low,close,volume,OPEN\n" + ROW_1.rstrip() + ",100\n",
    )

    with pytest.raises(BarCSVError, match="duplicate column names"):
        load_bars_csv(path)


def test_rejects_empty_csv_and_header_only_csv(tmp_path):
    empty = write_csv(tmp_path, "", name="empty.csv")
    header_only = write_csv(tmp_path, HEADER, name="header-only.csv")

    with pytest.raises(BarCSVError, match="empty or has no header"):
        load_bars_csv(empty)
    with pytest.raises(BarCSVError, match="no data rows"):
        load_bars_csv(header_only)


def test_rejects_naive_timestamp_with_source_line(tmp_path):
    path = write_csv(
        tmp_path,
        HEADER + "2026-12-01T09:15:00,100,105,99,103,1200\n",
    )

    with pytest.raises(BarCSVError, match="line 2"):
        load_bars_csv(path)


@pytest.mark.parametrize("bad_value", ["nan", "inf", "-inf"])
def test_rejects_non_finite_price_values(tmp_path, bad_value):
    path = write_csv(
        tmp_path,
        HEADER + f"2026-12-01T09:15:00+05:30,{bad_value},105,99,103,1200\n",
    )

    with pytest.raises(BarCSVError, match="line 2"):
        load_bars_csv(path)


def test_rejects_incoherent_ohlc_with_source_line(tmp_path):
    path = write_csv(
        tmp_path,
        HEADER + "2026-12-01T09:15:00+05:30,100,101,99,103,1200\n",
    )

    with pytest.raises(BarCSVError, match="line 2:.*high/low"):
        load_bars_csv(path)


def test_rejects_duplicate_or_out_of_order_timestamps(tmp_path):
    path = write_csv(tmp_path, HEADER + ROW_2 + ROW_1)

    with pytest.raises(
        BarCSVError,
        match="line 3: timestamp must be strictly later than line 2",
    ):
        load_bars_csv(path)


def test_rejects_missing_cell_and_extra_unheaded_cell(tmp_path):
    missing = write_csv(
        tmp_path,
        HEADER + "2026-12-01T09:15:00+05:30,100,105,99,103,\n",
        name="missing-cell.csv",
    )
    extra = write_csv(
        tmp_path,
        HEADER + "2026-12-01T09:15:00+05:30,100,105,99,103,1200,unexpected\n",
        name="extra-cell.csv",
    )

    with pytest.raises(BarCSVError, match="line 2"):
        load_bars_csv(missing)
    with pytest.raises(BarCSVError, match="line 2: malformed CSV row"):
        load_bars_csv(extra)
