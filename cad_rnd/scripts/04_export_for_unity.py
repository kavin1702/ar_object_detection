"""
04_export_for_unity.py - make the two files Unity will load.

Run:  python scripts/04_export_for_unity.py test_parts/plate_with_holes.step
Makes:
  output/<name>.glb            the shaded 3D model (glTF binary, Unity loads it with glTFast)
  output/<name>.features.json  size, holes, fasteners and wireframe edges

Coordinates in features.json:
  Everything is in METRES and already in glTF's frame (+Y up, right-handed), the same frame as
  the .glb, so both line up. glTFast turns glTF into Unity space by flipping X, so in Unity:
      unity = (-x, y, z)   from any point in features.json.
  The CAD file itself is millimetres with +Z up; conversion here is  (x, y, z)mm -> (x, z, -y)/1000.
"""
import json
import struct
import sys
from pathlib import Path

import cadquery as cq

import cadkit

MM = 0.001  # mm -> metres


def to_gltf(p):
    """CAD point (mm, Z up) -> glTF point (m, Y up)."""
    x, y, z = p
    return [cadkit.r(x * MM, 6), cadkit.r(z * MM, 6), cadkit.r(-y * MM, 6)]


def to_gltf_dir(d):
    x, y, z = d
    return [cadkit.r(x, 6), cadkit.r(z, 6), cadkit.r(-y, 6)]


def main(path, out_dir="output"):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(path).stem
    parts = cadkit.load_parts(path)

    # 1. GLB: one node per part, so Unity can show / hide / colour each part on its own.
    # glTF is always metres, but the exporter writes the numbers as they are (mm), so scale first.
    assy = cq.Assembly(name=f"{stem}_model")
    for name, solid in parts:
        assy.add(solid.scale(MM), name=name, color=cq.Color(0.75, 0.78, 0.82))
    glb = out_dir / f"{stem}.glb"
    # Tolerances control how fine the triangles are (now in metres): 0.05 mm chord, 0.2 rad angle.
    assy.export(str(glb), "GLTF", tolerance=0.05 * MM, angularTolerance=0.2)

    # 2. features.json
    features = {"source": Path(path).name, "units": "metres", "frame": "glTF (+Y up, right-handed)",
                "parts": []}
    whole = cq.Compound.makeCompound([s for _, s in parts])
    bb = whole.BoundingBox()
    features["size_mm"] = [cadkit.r(bb.xlen), cadkit.r(bb.ylen), cadkit.r(bb.zlen)]
    for name, solid in parts:
        sb = solid.BoundingBox()
        part = {
            "name": name,
            "size_mm": [cadkit.r(sb.xlen), cadkit.r(sb.ylen), cadkit.r(sb.zlen)],
            "bounds_min": to_gltf((sb.xmin, sb.ymax, sb.zmin)),
            "bounds_max": to_gltf((sb.xmax, sb.ymin, sb.zmax)),
            "holes": [],
            "fastener": cadkit.classify_fastener(name, solid),
            "edges": [[to_gltf(p) for p in line] for line in cadkit.edge_polylines(solid)],
        }
        for h in cadkit.find_holes(solid):
            h["entry_point"] = to_gltf(h["entry_point"])
            h["axis_into_part"] = to_gltf_dir(h["axis_into_part"])
            part["holes"].append(h)
        features["parts"].append(part)

    fjson = out_dir / f"{stem}.features.json"
    fjson.write_text(json.dumps(features, indent=1))

    # 3. Quick self check: does the GLB have the same size as the CAD file?
    gmin, gmax = glb_bounds(glb)
    gsize = [cadkit.r((b - a) / MM, 2) for a, b in zip(gmin, gmax)]
    print(f"saved {glb}  ({glb.stat().st_size // 1024} KB)")
    print(f"saved {fjson}  ({fjson.stat().st_size // 1024} KB)")
    print(f"CAD size  (x, y, z) mm : {features['size_mm']}")
    print(f"GLB size  (x, y, z) mm : {gsize}   <- y and z swap because glTF is Y up")
    n_edges = sum(len(p["edges"]) for p in features["parts"])
    n_holes = sum(len(p["holes"]) for p in features["parts"])
    n_fast = sum(1 for p in features["parts"] if p["fastener"])
    print(f"parts {len(parts)}, edges {n_edges}, holes {n_holes}, fasteners {n_fast}")
    x, y, z = features["size_mm"]
    ok = all(abs(a - b) < 0.1 for a, b in zip(gsize, (x, z, y)))
    print("size check:", "PASS" if ok else "FAIL (check units in the GLB)")
    return ok


def glb_bounds(glb_path):
    """World-space min/max of every mesh in the GLB, following node translation/rotation/scale."""
    data = Path(glb_path).read_bytes()
    json_len = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + json_len])
    lo, hi = [1e9] * 3, [-1e9] * 3

    def matmul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

    def local_matrix(node):
        if "matrix" in node:  # glTF stores column-major
            m = node["matrix"]
            return [[m[c * 4 + r_] for c in range(4)] for r_ in range(4)]
        x, y, z, w = node.get("rotation", [0, 0, 0, 1])
        sx, sy, sz = node.get("scale", [1, 1, 1])
        tx, ty, tz = node.get("translation", [0, 0, 0])
        rot = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
               [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
               [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
        sc = (sx, sy, sz)
        return [[rot[i][0] * sc[0], rot[i][1] * sc[1], rot[i][2] * sc[2], (tx, ty, tz)[i]]
                for i in range(3)] + [[0, 0, 0, 1]]

    def visit(node_id, parent):
        node = gltf["nodes"][node_id]
        world = matmul(parent, local_matrix(node))
        if "mesh" in node:
            for prim in gltf["meshes"][node["mesh"]]["primitives"]:
                acc = gltf["accessors"][prim["attributes"]["POSITION"]]
                for cx in (acc["min"][0], acc["max"][0]):
                    for cy in (acc["min"][1], acc["max"][1]):
                        for cz in (acc["min"][2], acc["max"][2]):
                            p = [world[i][0] * cx + world[i][1] * cy + world[i][2] * cz + world[i][3]
                                 for i in range(3)]
                            for i in range(3):
                                lo[i] = min(lo[i], p[i])
                                hi[i] = max(hi[i], p[i])
        for c in node.get("children", []):
            visit(c, world)

    ident = [[1 if i == j else 0 for j in range(4)] for i in range(4)]
    for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        visit(root, ident)
    return lo, hi


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python scripts/04_export_for_unity.py <file.step>")
    sys.exit(0 if main(sys.argv[1]) else 1)
