"""Guard Starlette's TestClient against the deprecated httpx fallback."""

import subprocess
import sys


def test_starlette_testclient_import_does_not_emit_deprecation_warning():
    script = """
import warnings
from starlette.exceptions import StarletteDeprecationWarning

warnings.simplefilter("error", StarletteDeprecationWarning)
import starlette.testclient

assert starlette.testclient.TestClient is not None
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0, (
        "Starlette TestClient must import through httpx2 without its deprecated "
        f"httpx fallback. stderr: {result.stderr}"
    )
