import time, pytest
@pytest.fixture(autouse=True)
def a_chart_for_every_name(request, monkeypatch):
    """The invented names of the older tests have no chart, and without one no trade is written down. Here the room says yes to them; tests/test_room.py tests the room itself."""
    if request.module.__name__.endswith("test_room"): return
    import room
    monkeypatch.setattr(room.Room, "meet", lambda self, s, d=1, k=None, who="": dict(s=s, d=d, k="move", kn="", ok=True, why="test", f=5, g=1, p=.1, A=[], talk=[["a", "b"]] * 2, x={}, who=who, at=time.time()))
