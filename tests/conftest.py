"""Older tests check buying and selling themselves; the strict VCP condition has its own tests in test_vcp.py."""
import pytest
@pytest.fixture(autouse=True)
def vcp_off(monkeypatch):
    import vcp; monkeypatch.setattr(vcp.Vcp, "strict", lambda self: False)
