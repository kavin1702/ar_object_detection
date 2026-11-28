"""
01_inspect_step.py - first look at a STEP file.

Run:  python scripts/01_inspect_step.py test_parts/plate_with_holes.step
Prints, for every solid: size (mm), volume, how many faces of each kind, and edge count.

Why: this is the "dimensions" part of the R&D. If this works on a file, the CAD engine can
read it, and we already know its size without anyone measuring.
"""
import sys
from collections import Counter

from OCP.GeomAbs import GeomAbs_SurfaceType

import cadkit

KIND_NAMES = {v: k.replace("GeomAbs_", "") for k, v in GeomAbs_SurfaceType.__members__.items()}


def main(path):
    parts = cadkit.load_parts(path)
    print(f"{path}: {len(parts)} solid(s)\n")
    report = []
    for name, solid in parts:
        kinds = Counter(KIND_NAMES.get(cadkit.face_kind(f), "Other") for f in solid.Faces())
        info = {
            "name": name,
            "bbox": cadkit.bbox_info(solid),
            "volume_mm3": cadkit.r(solid.Volume(), 1),
            "faces": dict(kinds),
            "edges": len(solid.Edges()),
            "valid": solid.isValid(),
        }
        report.append(info)
        sx, sy, sz = info["bbox"]["size"]
        print(f"- {name}")
        print(f"    size     : {sx} x {sy} x {sz} mm")
        print(f"    volume   : {info['volume_mm3']} mm3")
        print(f"    faces    : {sum(kinds.values())}  {dict(kinds)}")
        print(f"    edges    : {info['edges']}")
        print(f"    valid    : {info['valid']}")
    return report


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python scripts/01_inspect_step.py <file.step>")
    main(sys.argv[1])
