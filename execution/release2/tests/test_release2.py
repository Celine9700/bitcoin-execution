import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
import data
import model
import release2 as r
import study
