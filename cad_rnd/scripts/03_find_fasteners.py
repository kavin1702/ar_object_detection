"""
03_find_fasteners.py - recognise bolts, nuts and washers in an assembly.

Run:  python scripts/03_find_fasteners.py test_parts/bolt_nut_washer.step
If "<name>.expected.json" exists next to the file, the result is checked against it.

Rules (simplified first version, no threads modelled):
  bolt   = hex prism (6 flat sides) + a solid round shaft
  nut    = hex prism + a round hole through it
  washer = thin ring (flat, with a hole), thickness < 1/4 of its outer diameter
  size   = nearest ISO metric size (M3 ... M24) from the shaft / hole diameter,
           then double-checked against the ISO across-flats size.
"""
import json
import sys
from pathlib import Path

import cadkit


def main(path, out_dir="output"):
    found = []
    for name, solid in cadkit.load_parts(path):
        f = cadkit.classify_fastener(name, solid)
        if f:
            found.append(f)
            details = ", ".join(f"{k}={v}" for k, v in f.items() if k not in ("name", "type", "size"))
            print(f"- {name:<18} -> {f['type']:<6} {f['size']:<4} ({details})")
        else:
            print(f"- {name:<18} -> not a fastener")

    out = Path(out_dir) / f"{Path(path).stem}.fasteners.json"
    cadkit.write_json(out, found)
    print(f"\nsaved {out}")

    exp_file = Path(path).parent / (Path(path).stem + ".expected.json")
    if exp_file.exists() and "fasteners" in json.loads(exp_file.read_text()):
        return check(found, json.loads(exp_file.read_text())["fasteners"])
    return True


def check(found, expected):
    print("\nchecking against expected answers:")
    ok_all = True
    for e in expected:
        got = next((f for f in found if f["name"] == e["name"]), None)
        problems = []
        if got is None:
            problems.append("not recognised")
        else:
            for key in ("type", "size", "across_flats", "length"):
                if key in e and (got.get(key) is None or
                                 (got[key] != e[key] if isinstance(e[key], str) else abs(got[key] - e[key]) > 0.05)):
                    problems.append(f"{key}: got {got.get(key)}, want {e[key]}")
        ok = not problems
        ok_all &= ok
        print(f"  {'PASS' if ok else 'FAIL'}  {e['name']}" + ("" if ok else "  -> " + "; ".join(problems)))
    print("\nRESULT:", "ALL PASS" if ok_all else "SOME FAILED")
    return ok_all


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python scripts/03_find_fasteners.py <file.step>")
    sys.exit(0 if main(sys.argv[1]) else 1)
