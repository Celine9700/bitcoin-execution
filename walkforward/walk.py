"""Rolling comparison of ridge regression, boosted trees and a small neural network.

  python walk.py run        fit and score every fold, write reports/folds/<n>.json
  python walk.py report     combine the folds and measure decision time, write reports/results.json
"""
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
import platform
import sys
import time
