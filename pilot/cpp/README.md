# Cross-check the pilot in C++20

From the project root, run `python -B pilot/cpp/check.py` with Python 3.11+
and a C++20-capable `g++` on the path. The reference is `pilot/results.json`.
The runner uses the same checksum-verified archive as `replay.py` and can
download it if missing. Allow several minutes for the full day.

The runner compiles into a temporary directory, tests a small synthetic case,
then sends timestamp, bid and ask ticks, and both displayed sizes over a pipe.
C++ searches a rolling buffer for the last quote at or before each cutoff.
Each completed two-second window contributes to all six delays or none.
The test requires exact counts and absolute differences of at most
`1e-7` basis points for mean signed midpoint changes, spread-crossing estimates,
and estimates after a hypothetical one-basis-point fee per side.

This verifies sampling and scoring only. Both paths share Python's order-book
reconstruction. The C++ settings are fixed to this pilot. The crossing estimate
assumes execution at the displayed prices and provides no evidence of actual fills.
