# Cross-check the pilot in C++20

From the project root, run `python -B pilot/cpp/check.py` with Python 3.11+
and a C++20-capable `g++` on the path. The reference is `pilot/results.json`.
The runner uses the same checksum-verified archive as `replay.py` and can
download it if missing. Allow several minutes for the full day.

The runner compiles into a temporary directory, tests a small synthetic case,
then sends timestamp, bid and ask ticks, and both displayed sizes over a pipe.
