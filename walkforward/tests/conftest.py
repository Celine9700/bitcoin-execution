"""Uses the execution study's invented markets, replayed by its real engine."""
import importlib.util
import io
from pathlib import Path
import shutil
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
_spec = importlib.util.spec_from_file_location("execution_fixtures", HERE.parents[1] / "execution" / "tests" / "conftest.py")
_fixtures = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_fixtures)

import data  # release 1, found through the path its fixtures add
import pipeline

DAYS = [f"2026-10-{d:02}" for d in range(5, 10)]


@pytest.fixture(scope="session")
def made(tmp_path_factory):
    """Five invented days where futures lead spot, taken through the whole pipeline once."""
    folder = tmp_path_factory.mktemp("made")
    data.SAMPLES = folder / "samples"
    for i, day in enumerate(DAYS):
        for name, lines in _fixtures.market(day, 5, 1 + i).items():
            signals, fills, _ = data.run_engine(io.BytesIO(b"".join(lines)), data.INSTRUMENTS[name],
                                                order=data.ORDER if name == "SPOT" else 0)
            data.save_samples(day, name, False, signals, fills)
        pipeline.prepare((day, data.SAMPLES, folder))
    return folder


@pytest.fixture
def cache(made, tmp_path):
    """A private copy, because some tests damage it."""
    return Path(shutil.copytree(made, tmp_path / "cache"))
