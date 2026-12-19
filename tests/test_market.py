from datetime import timedelta

import pytest
from pydantic import ValidationError

from akhand_arth import synthetic
from akhand_arth.bars import Bar, load_bars_csv
from akhand_arth.contracts import Side
from akhand_arth.data_quality import check_events
from akhand_arth.market_data import DepthLevel
from akhand_arth.microstructure import average_spread_bps, compute_features

END = synthetic.START


def change_meta(event, **changes):
    return event.model_copy(update={"metadata": event.metadata.model_copy(update=changes)})


OK = frozenset({"synthetic"})
AGE = timedelta(seconds=5)


def books():
    return synthetic.order_flow(10)[0]


def test_clean_data_passes_only_when_synthetic_is_allowed():
    assert check_events(books(), END, AGE, OK).eligible
    assert "origin not allowed" in check_events(books(), END, AGE).reasons[0]


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"sequence_id": 8}, "duplicate"),
        ({"sequence_id": 50}, "gap"),
        ({"entitled": False}, "entitlement"),
        ({"event_time": END + timedelta(minutes=1)}, "future"),
        ({"bids": ()}, "one-sided"),
        ({"bids": (DepthLevel(price=200, quantity=1),)}, "crossed"),
    ],
)
def test_each_fault_blocks(change, reason):
    b = books()
    b[-1] = (
        b[-1].model_copy(update=change)
        if change.keys() & {"bids", "asks"}
        else change_meta(b[-1], **change)
    )
    assert any(reason in r for r in check_events(b, END, AGE, OK).reasons)


def test_stale_and_empty_block():
    assert check_events(books(), END + timedelta(minutes=1), AGE, OK).reasons == ["stale data"]
    assert not check_events([], END, AGE).eligible


def test_one_fresh_stream_does_not_hide_a_stale_one():
    b, t = synthetic.order_flow(10)
    later = [change_meta(x, event_time=END + timedelta(minutes=1)) for x in t]
    assert "stale data" in check_events([*b, *later], END + timedelta(minutes=1), AGE, OK).reasons


def test_features_by_hand():
    b = books()[:2]
    b[0] = b[0].model_copy(
        update={
            "bids": (DepthLevel(price=99, quantity=10),),
            "asks": (DepthLevel(price=101, quantity=10),),
        }
    )
    b[1] = b[1].model_copy(
        update={
            "bids": (DepthLevel(price=99, quantity=30),),
            "asks": (DepthLevel(price=101, quantity=10),),
        }
    )
    f = compute_features(b, [])
    assert f.microprice == pytest.approx(100.5)
    assert f.depth_imbalance == pytest.approx(0.5)
    assert f.order_flow_imbalance == pytest.approx(1.0)
    assert f.spread_bps == pytest.approx(200) == average_spread_bps(b)


def test_quote_rule_uses_only_past_books_and_absorption():
    b, t = synthetic.order_flow(20)
    flat = [x.model_copy(update={"bids": b[0].bids, "asks": b[0].asks}) for x in b]
    sells = [
        x.model_copy(update={"aggressor_side": "unknown", "price": b[0].bids[0].price}) for x in t
    ]
    f = compute_features(flat, sells)
    assert f.delta_ratio == -1 and f.absorption is Side.BUY
    early = [change_meta(x, event_time=END - timedelta(days=1)) for x in sells]
    assert compute_features(flat, early).unclassified_ratio == 1


def test_csv_and_bar_validation(tmp_path):
    path = tmp_path / "b.csv"
    row = "2026-01-0{}T10:00:00+05:30,10,12,9,11,5\n"
    path.write_text("time,open,high,low,close,volume\n" + row.format(1) + row.format(2))
    assert len(load_bars_csv(path)) == 2
    path.write_text("time,open,high,low,close,volume\n" + row.format(2) + row.format(1))
    with pytest.raises(ValueError):
        load_bars_csv(path)
    with pytest.raises(ValidationError):
        Bar(time=END, open=10, high=9, low=8, close=9, volume=1)
