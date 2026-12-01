from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


@pytest.fixture(scope="session")
def examples() -> Path:
    return EXAMPLES


@pytest.fixture(scope="session", autouse=True)
def require_yosys():
    from edaflow.reader import find_yosys

    if not find_yosys():
        pytest.skip("Yosys is not installed; the test-suite needs it", allow_module_level=True)


@pytest.fixture
def analyze(tmp_path):
    """Write Verilog text to a temp file and run the full pipeline on it."""
    from edaflow.pipeline import run_analysis

    def _run(verilog: str, top=None, filename="t.v"):
        p = tmp_path / filename
        p.write_text(verilog)
        return run_analysis([p], top=top)

    return _run


def issues(result, check: str, obj=None):
    return [i for i in result.issues if i.check == check and (obj is None or i.object == obj)]
