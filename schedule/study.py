"""Three ways to work the same five-minute bitcoin orders.

  python study.py run       fit the signal, replay the seven days, write cache/<day>.csv
  python study.py report    compare the policies, write reports/results.json

Needs the walk-forward inputs (../walkforward/pipeline.py) and release 1's raw spot archives.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "walkforward"))
import pipeline
