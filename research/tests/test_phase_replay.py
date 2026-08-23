"""Small invented streams only, including exact ties and a final unfilled observation."""
import hashlib
import io
import json
import tarfile

import numpy as np
import pytest

from execution import data, reference
from research import phase_replay as phase


@pytest.fixture(scope="module")
