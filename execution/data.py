"""Turn raw OKX depth archives into small daily sample files, through the C++ engine."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = HERE / "cache" / "raw"
SAMPLES = HERE / "cache" / "samples"
