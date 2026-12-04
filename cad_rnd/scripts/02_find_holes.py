"""
02_find_holes.py - find holes and their type, size and depth.

Run:  python scripts/02_find_holes.py test_parts/plate_with_holes.step
If a matching "<name>.expected.json" exists next to the STEP file, the result is checked
against it and every hole is marked PASS or FAIL.

How it works (rules, no AI):
  1. Take every cylinder and cone face that is concave (wraps around air).
  2. Group faces that share one axis line: one group = one hole.
  3. Probe a point just past each end of the group. Air at both ends = through hole,
     air at one end = blind hole.
  4. A wider cylinder at the entry = counterbore. A cone at the entry = countersink.
"""
import json
import sys
from pathlib import Path

import cadkit


def main(path, out_dir="output"):
    results = []
    for name, solid in cadkit.load_parts(path):
        for h in cadkit.find_holes(solid):
            h["part"] = name
            results.append(h)

    print(f"{path}: {len(results)} hole(s)\n")
    for h in results:
        extra = ""
        if h["type"] == "counterbore":
            extra = f"  cbore {h['cbore_diameter']} x {h['cbore_depth']} deep"
        if h["type"] == "countersink":
            extra = f"  csk {h['csk_diameter']} @ {h['csk_angle']} deg"
        print(f"- {h['type']:<12} dia {h['diameter']:<6} depth {h['depth']:<6} "
              f"at {h['entry_point']}{extra}")

    out = Path(out_dir) / f"{Path(path).stem}.holes.json"
    cadkit.write_json(out, results)
    print(f"\nsaved {out}")

    expected_path = Path(path).parent / (Path(path).stem + ".expected.json")
    if expected_path.exists():
        expected = json.loads(expected_path.read_text()).get("holes")
        if expected:
            return check(results, expected)
    return True


def check(found, expected, tol=0.05):
    print("\nchecking against expected answers:")
    ok_all = True
    for e in expected:
        match = next((h for h in found
                      if abs(h["entry_point"][0] - e["centre_xy"][0]) < 0.5
                      and abs(h["entry_point"][1] - e["centre_xy"][1]) < 0.5), None)
        problems = []
        if match is None:
            problems.append("not found")
        else:
            for key in ("type", "diameter", "depth", "cbore_diameter", "cbore_depth",
                        "csk_diameter", "csk_angle"):
                if key not in e:
                    continue
                got = match.get(key)
                want = e[key]
                bad = got != want if isinstance(want, str) else (got is None or abs(got - want) > tol)
                if bad:
                    problems.append(f"{key}: got {got}, want {want}")
        ok = not problems
        ok_all &= ok
        print(f"  {'PASS' if ok else 'FAIL'}  {e['type']} at {e['centre_xy']}"
              + ("" if ok else "  -> " + "; ".join(problems)))
    extra = len(found) - len(expected)
    if extra > 0:
        ok_all = False
        print(f"  FAIL  {extra} extra hole(s) found that are not in the answer sheet")
    print("\nRESULT:", "ALL PASS" if ok_all else "SOME FAILED")
    return ok_all


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python scripts/02_find_holes.py <file.step>")
    sys.exit(0 if main(sys.argv[1]) else 1)
