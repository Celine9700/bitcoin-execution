# What a second look found

After release 1 was locked, a separate review looked for defects in it and in the trading simulator. Release 1 records hashes of its own code, so its files stay exactly as they were. The fixes are in [a patch](execution-next.patch) for a future version.

## Release 1

| Defect | When it matters | Status |
|---|---|---|
| The previous-day check could compare futures with a spot price that was stale or broken | Only in the check that borrows yesterday's futures data | Fixed in the patch. Release 2 has its own check |
| A read error could look like a complete replay | If the disk or network fails after a whole line | Fixed in the patch. Release 2 remembers stream errors |
| With the strict clock, a first message exactly at a cutoff was treated as visible, and the Python reference never finished | Only if the first message of a day lands exactly on a cutoff | Fixed in the patch. It falls before the one-minute warmup |

[The regression tests](test_patch.py) build a temporary patched copy and check three things. The new tests pass with the fixes, two of them fail without the fixes, and the locked files still match their recorded hashes. The third is not run without its fix because the old reference would never finish.

## Trading simulator and statistics

[Eight checks](session_check.cpp) cover trades that reduce a position, a lost first snapshot, an old snapshot arriving during an outage, a refusal that crosses a second outage and negative delays. Six failed at first. All eight pass now.

[The bootstrap tests](test_bootstrap.py) list every possible resample of short series and compare them with the code. They also compare Holm's correction with testing every combination. A missing day used to produce a tiny p-value. Now it raises an error.

## Run the checks

From the repository root, with Python 3.13, CMake, git and g++:

~~~powershell
python -m pytest -q audit
g++ -std=c++20 -O2 -static audit/session_check.cpp -o session_check.exe
.\session_check.exe
~~~
