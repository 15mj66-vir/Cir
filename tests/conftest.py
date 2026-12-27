import time, pytest
@pytest.fixture(autouse=True)
def a_chart_for_every_name(request, monkeypatch):
    """The invented names of the older tests have no chart, and without one no trade is written down. Here the room says yes to them; tests/test_room.py and test_seven.py test the room itself."""
    if request.module.__name__.endswith(("test_room", "test_seven", "test_obook", "test_envir", "test_htf")): return
    import room
    monkeypatch.setattr(room.Room, "meet", lambda self, s, d=1, k=None, who="": dict(s=s, d=d, k="move", kn="", ok=True, why="test", f=5, g=1, p=.1, A=[], talk=[["a", "b"]] * 2, x={}, who=who, at=time.time()))
    monkeypatch.setattr(room.Room, "seven", lambda self, p: p)

@pytest.fixture(autouse=True)
def option_facts_for_every_name(request, monkeypatch):
    """The invented option names have no closing file; tests/test_regime.py tests the checklist itself."""
    if request.module.__name__.endswith("test_regime"): return
    import optcheck
    monkeypatch.setattr(optcheck.Check, "why", lambda self, *a, **k: (None, None))
