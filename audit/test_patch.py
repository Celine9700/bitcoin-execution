"""Regression tests for three defects found after release 1 was frozen.

Release 1 records hashes of its own code, so the fixes live in execution-next.patch.
These tests patch and build a temporary copy. The frozen files are only read.
Needs git, CMake and a C++20 compiler.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
