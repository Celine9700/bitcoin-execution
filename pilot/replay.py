"""Reproduce one descriptive BTC spot experiment, offline after the first run."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import tarfile
from bisect import bisect_left, insort
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple
