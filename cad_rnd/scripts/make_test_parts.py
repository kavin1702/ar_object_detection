"""
Builds small STEP test parts with KNOWN answers, so the R&D scripts can be checked.

Run:  python scripts/make_test_parts.py
Makes test_parts/*.step and test_parts/*.expected.json

Why: before we trust our hole finder on real customer files, it must get these simple,
known parts 100% right. Each part has a JSON "answer sheet" written by hand below.
"""
import json
from pathlib import Path

import cadquery as cq

OUT = Path(__file__).resolve().parent.parent / "test_parts"
OUT.mkdir(exist_ok=True)


def save(name, shape, expected):
    cq.exporters.export(shape, str(OUT / f"{name}.step"))
    (OUT / f"{name}.expected.json").write_text(json.dumps(expected, indent=2))
    print(f"made {name}.step")


# 1. Plate 120 x 80 x 10 mm with 4 kinds of holes.
plate = (
    cq.Workplane("XY").box(120, 80, 10)
    # Through hole, 8 mm, at (-40, 20)
    .faces(">Z").workplane().center(-40, 20).hole(8)
    # Blind hole, 6 mm, 5 mm deep, at (-40, -20)
    .faces(">Z").workplane(centerOption="CenterOfBoundBox").center(-40, -20).hole(6, depth=5)
    # Counterbored hole: 6.6 mm through, 11 mm counterbore, 4 mm deep, at (0, 0)
    .faces(">Z").workplane(centerOption="CenterOfBoundBox").cboreHole(6.6, 11, 4)
    # Countersunk hole: 5.5 mm through, 10 mm at the top, 90 degrees, at (40, 0)
    .faces(">Z").workplane(centerOption="CenterOfBoundBox").center(40, 0).cskHole(5.5, 10, 90)
)
save("plate_with_holes", plate, {
    "size_mm": [120, 80, 10],
    "holes": [
        {"type": "through", "diameter": 8.0, "depth": 10.0, "centre_xy": [-40, 20]},
        {"type": "blind", "diameter": 6.0, "depth": 5.0, "centre_xy": [-40, -20]},
        {"type": "counterbore", "diameter": 6.6, "depth": 10.0, "cbore_diameter": 11.0, "cbore_depth": 4.0, "centre_xy": [0, 0]},
        {"type": "countersink", "diameter": 5.5, "depth": 10.0, "csk_diameter": 10.0, "csk_angle": 90, "centre_xy": [40, 0]},
    ],
})


# 2. Simple M8 bolt, nut and washer (simplified shapes, no thread geometry).
def hex_prism(across_flats, height):
    return cq.Workplane("XY").polygon(6, across_flats / 0.8660254).extrude(height)

bolt = hex_prism(13, 5.3).union(cq.Workplane("XY").circle(4).extrude(-30))
nut = hex_prism(13, 6.8).cut(cq.Workplane("XY").circle(3.4).extrude(6.8)).translate((0, 0, -26))
washer = (cq.Workplane("XY").circle(8).circle(4.2).extrude(1.6)).translate((0, 0, -19.6))

assy = cq.Assembly(name="bolt_set")
assy.add(bolt, name="Hex Bolt M8x30", color=cq.Color("gray"))
assy.add(washer, name="Washer M8", color=cq.Color("gray"))
assy.add(nut, name="Hex Nut M8", color=cq.Color("gray"))
assy.save(str(OUT / "bolt_nut_washer.step"))
(OUT / "bolt_nut_washer.expected.json").write_text(json.dumps({
    "fasteners": [
        {"name": "Hex Bolt M8x30", "type": "bolt", "size": "M8", "length": 30, "across_flats": 13},
        {"name": "Washer M8", "type": "washer", "size": "M8"},
        {"name": "Hex Nut M8", "type": "nut", "size": "M8", "across_flats": 13},
    ]
}, indent=2))
print("made bolt_nut_washer.step")
