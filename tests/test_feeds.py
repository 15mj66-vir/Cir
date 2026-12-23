from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth import synthetic
from akhand_arth.data_quality import QualityReport
from akhand_arth.feeds import FeedRouter, RecordedFeed, save_events
from akhand_arth.instruments import InstrumentMaster, InstrumentSpec
from akhand_arth.market_data import Venue
from akhand_arth.paper import GateError, PaperBroker

END, START = synthetic.START, synthetic.START - timedelta(hours=1)
SIM = frozenset({Venue.SIMULATED})
ALLOW = {"allow_provenance": frozenset({"synthetic"})}
TODAY = date(2026, 1, 5)


def recorded(tmp_path, name="a", shift=0.0):
    books, _ = synthetic.order_flow(10)
    moved = [
        b.model_copy(
            update={
                side: [x.model_copy(update={"price": x.price + shift}) for x in getattr(b, side)]
                for side in ("bids", "asks")
            }
        )
        for b in books
    ]
    save_events(tmp_path / name, moved)
    return RecordedFeed(tmp_path / name, moved[0].metadata.source_id, SIM)


class Broken:
    source_id, venues = "broken", SIM

    def events(self, instrument_id, since):
        raise ConnectionError("down")


def test_recording_round_trip_and_clean_snapshot(tmp_path):
    feed = recorded(tmp_path)
    assert list(feed.events("TEST", START)) == synthetic.order_flow(10)[0]
    events, quality = FeedRouter({Venue.SIMULATED: feed}, **ALLOW).snapshot(
        Venue.SIMULATED, "TEST", START, END
    )
    assert len(events) == 10 and quality.eligible


def test_synthetic_data_is_refused_by_default(tmp_path):
    router = FeedRouter({Venue.SIMULATED: recorded(tmp_path)})
    assert not router.snapshot(Venue.SIMULATED, "TEST", START, END)[1].eligible


def test_missing_broken_and_unknown_fail_closed(tmp_path):
    router = FeedRouter({Venue.SIMULATED: Broken()}, **ALLOW)
    assert "feed failed" in router.snapshot(Venue.SIMULATED, "TEST", START, END)[1].reasons[0]
    assert "no feed" in router.snapshot(Venue.MCX, "GOLD", START, END)[1].reasons[0]
    good = FeedRouter({Venue.SIMULATED: recorded(tmp_path)}, **ALLOW)
    assert good.snapshot(Venue.SIMULATED, "OTHER", START, END)[1].reasons == ["no market data"]
    with pytest.raises(ValueError, match="does not cover"):
        FeedRouter({Venue.NSE: Broken()})


@pytest.mark.parametrize("shift,ok", [(0.01, True), (1.0, False)])
def test_sources_must_agree(tmp_path, shift, ok):
    main, other = recorded(tmp_path, "a"), recorded(tmp_path, "b", shift)
    router = FeedRouter({Venue.SIMULATED: main}, {Venue.SIMULATED: other}, **ALLOW)
    assert router.snapshot(Venue.SIMULATED, "TEST", START, END)[1].eligible is ok
    failing = FeedRouter({Venue.SIMULATED: main}, {Venue.SIMULATED: Broken()}, **ALLOW)
    assert not failing.snapshot(Venue.SIMULATED, "TEST", START, END)[1].eligible


@pytest.fixture
def master(tmp_path):
    path = tmp_path / "m.csv"
    path.write_text(
        "instrument_id,venue,segment,lot_size,tick_size,expiry\n"
        "X,NSE,future,50,0.05,2026-01-27\nOLD,NSE,future,50,0.05,2026-01-01\n"
        "GOLDM,MCX,future,10,1,2026-02-05\nNIFTY,NSE,index,65,0.05,\n"
    )
    return InstrumentMaster.from_csv(path, "test", TODAY)


@pytest.mark.parametrize(
    "name,lot,price,reason",
    [
        ("X", 50, 100.05, None),
        ("GOLDM", 10, 75000, None),
        ("X", 25, 100, "lot size"),
        ("X", 50, 100.03, "tick"),
        ("OLD", 50, 100, "expired"),
        ("NIFTY", 65, 100, "index"),
        ("NOPE", 1, 100, "unknown"),
    ],
)
def test_instrument_checks(master, name, lot, price, reason):
    found = master.problems(name, lot, [price], TODAY)
    assert found == [] if reason is None else reason in found[0]


def test_old_master_is_refused(master):
    assert "not from today" in master.problems("X", 50, [100], TODAY + timedelta(days=1))[0]


def test_expiry_rule():
    for segment, expiry in (("future", None), ("equity", "2026-01-01")):
        with pytest.raises(ValidationError):
            InstrumentSpec(
                instrument_id="A",
                venue="NSE",
                segment=segment,
                lot_size=1,
                tick_size="0.05",
                expiry=expiry,
            )


def test_paper_broker_uses_the_master(master, costs, clock, broker, make):
    strict = PaperBroker(2_000_000, costs, broker.limits, clock=clock, instruments=master)
    with pytest.raises(GateError, match="lot size must be 50"):
        strict.submit(*make(lot_size=25), QualityReport())
    assert strict.submit(*make(), QualityReport())


def test_trading_day_rolls_at_indian_midnight(broker, clock):
    broker.realised_today = -100.0
    clock.now = datetime(2026, 1, 5, 18, 29, tzinfo=UTC)  # 23:59 IST
    broker._roll_day()
    assert broker.realised_today == -100
    clock.now += timedelta(minutes=2)
    broker._roll_day()
    assert broker.realised_today == 0


class MislabelledFeed:
    source_id, venues = "sim-book", SIM

    def __init__(self, event):
        self.event = event

    def events(self, instrument_id, since):
        yield self.event


def test_router_rejects_wrong_instrument_and_source_identity(tmp_path):
    event = recorded(tmp_path).events("TEST", START).__next__()
    wrong_instrument = event.model_copy(
        update={"metadata": event.metadata.model_copy(update={"instrument_id": "OTHER"})}
    )
    wrong_source = event.model_copy(
        update={"metadata": event.metadata.model_copy(update={"source_id": "unregistered-source"})}
    )
    for bad_event, reason in (
        (wrong_instrument, "event instrument does not match"),
        (wrong_source, "event source does not match"),
    ):
        router = FeedRouter({Venue.SIMULATED: MislabelledFeed(bad_event)}, **ALLOW)
        _, quality = router.snapshot(Venue.SIMULATED, "TEST", START, END)
        assert not quality.eligible
        assert any(reason in item for item in quality.reasons)


def test_router_checks_cross_feed_identity_too(tmp_path):
    primary = recorded(tmp_path, "primary")
    wrong = recorded(tmp_path, "cross")
    event = next(wrong.events("TEST", START))
    bad = event.model_copy(
        update={"metadata": event.metadata.model_copy(update={"instrument_id": "OTHER"})}
    )
    cross = MislabelledFeed(bad)
    router = FeedRouter({Venue.SIMULATED: primary}, {Venue.SIMULATED: cross}, **ALLOW)
    _, quality = router.snapshot(Venue.SIMULATED, "TEST", START, END)
    assert not quality.eligible
    assert "cross-check feed: event instrument does not match the request" in quality.reasons
