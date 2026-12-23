"""Older tests check buying and selling themselves; the strict VCP condition and the market-strength rule have their own tests (test_vcp.py, test_pivot.py)."""
import os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
@pytest.fixture(autouse=True)
def vcp_off(request, monkeypatch):
    import vcp; monkeypatch.setattr(vcp.Vcp, "strict", lambda self: False)
    import pivot
    if "test_pivot" not in request.node.nodeid: monkeypatch.setattr(pivot.Pivot, "why", lambda self, n=None: None)
