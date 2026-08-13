"""Offline phase stress on the October 9 validation day.

Run with python -B -m research.phase_replay from the repository root.
Requires g++ and the original local raw archives and samples. Each archive
is streamed once. The four phases share events and are not independent days.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
