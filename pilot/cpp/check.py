"""Build a temporary C++ scorer and compare it with the saved pilot results."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
