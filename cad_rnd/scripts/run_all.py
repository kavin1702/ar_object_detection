"""
run_all.py - one command that checks the whole kit works on this computer.

Run:  python scripts/run_all.py
It rebuilds the test parts, then runs scripts 01 to 04 on them and prints PASS / FAIL.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

steps = [
    ["scripts/make_test_parts.py"],
    ["scripts/01_inspect_step.py", "test_parts/plate_with_holes.step"],
    ["scripts/02_find_holes.py", "test_parts/plate_with_holes.step"],
    ["scripts/03_find_fasteners.py", "test_parts/bolt_nut_washer.step"],
    ["scripts/04_export_for_unity.py", "test_parts/plate_with_holes.step"],
    ["scripts/04_export_for_unity.py", "test_parts/bolt_nut_washer.step"],
]

results = []
for s in steps:
    print("\n" + "=" * 70 + "\n" + " ".join(s) + "\n" + "=" * 70, flush=True)
    code = subprocess.call([PY, "-W", "ignore", *s], cwd=ROOT)
    results.append((" ".join(s), code == 0))

print("\n\nSUMMARY")
for name, ok in results:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}")
sys.exit(0 if all(ok for _, ok in results) else 1)
