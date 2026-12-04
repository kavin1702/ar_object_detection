"""
cadkit.py - shared helpers for the CAD R&D scripts.

Every numbered script (01_, 02_, ...) imports this file, so the real logic lives in one place.
Units: STEP files from most CAD tools are in millimetres, and so is everything here.
Frame: CAD frame (Z is up, right-handed). Unity conversion is done only in 04_export_for_unity.py.
"""
import json
import math
from pathlib import Path

import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Plane

TOL = 1e-3          # 0.001 mm, geometry tolerance
AXIS_TOL = 0.05     # 0.05 mm, two axes closer than this are "the same axis"


# --------------------------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------------------------
def load_parts(step_path):
    """Read a STEP file and return a list of (name, cq.Solid).

    A single part gives one entry. An assembly gives one entry per solid, named from the
    assembly tree (for example "Hex Nut M8"), because names are useful hints later.
    """
    step_path = str(step_path)
    parts = []
    try:
        assy = cq.Assembly.importStep(step_path)
        for name, sub in _walk(assy):
            for s in sub.Solids():
                parts.append((name, s))
    except Exception:
        parts = []
    if not parts:  # plain part, or the assembly reader failed
        shape = cq.importers.importStep(step_path).val()
        for i, s in enumerate(shape.Solids()):
            parts.append((Path(step_path).stem if i == 0 else f"{Path(step_path).stem}_{i}", s))
    return parts


def _walk(assy, loc=None):
    loc = assy.loc if loc is None else loc * assy.loc
    if assy.obj is not None:
        shape = assy.obj if isinstance(assy.obj, cq.Shape) else cq.Compound.makeCompound(
            [o for o in assy.obj.vals() if isinstance(o, cq.Shape)])
        yield assy.name, shape.moved(loc)
    for child in assy.children:
        yield from _walk(child, loc)


# --------------------------------------------------------------------------------------------
# Small vector helpers (plain tuples keep the maths easy to read)
# --------------------------------------------------------------------------------------------
def v(p):          return (p.X(), p.Y(), p.Z())
def sub(a, b):     return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def add(a, b):     return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def mul(a, k):     return (a[0] * k, a[1] * k, a[2] * k)
def dot(a, b):     return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def norm(a):       return math.sqrt(dot(a, a))
def r(x, n=3):     return round(x, n) + 0.0  # + 0.0 turns -0.0 into 0.0


def bbox_info(shape):
    bb = shape.BoundingBox()
    return {"min": [r(bb.xmin), r(bb.ymin), r(bb.zmin)],
            "max": [r(bb.xmax), r(bb.ymax), r(bb.zmax)],
            "size": [r(bb.xlen), r(bb.ylen), r(bb.zlen)]}


def face_kind(face):
    return BRepAdaptor_Surface(face.wrapped).GetType()


# --------------------------------------------------------------------------------------------
# Hole finder (rule based)
# --------------------------------------------------------------------------------------------
def _axis_of(face):
    """Return (origin, unit_dir, kind, params) for a cylinder or cone face, else None."""
    ad = BRepAdaptor_Surface(face.wrapped)
    t = ad.GetType()
    if t == GeomAbs_Cylinder:
        c = ad.Cylinder()
        ax = c.Axis()
        return v(ax.Location()), v(ax.Direction()), "cylinder", {"radius": c.Radius()}
    if t == GeomAbs_Cone:
        c = ad.Cone()
        ax = c.Axis()
        return v(ax.Location()), v(ax.Direction()), "cone", {
            "semi_angle": c.SemiAngle(), "ref_radius": c.RefRadius(), "apex": v(c.Apex())}
    return None


def _is_concave(face, origin, direction):
    """True when the face wraps around empty space (a hole), False for a boss or shaft.

    The face normal points out of the material. In a hole it points toward the axis.
    """
    # Sample the middle of the face in its own (u, v) parameters. (face.Center() would be
    # the centre of mass, which for a full cylinder sits on the axis, not on the face.)
    u0, u1, v0, v1 = face._uvBounds()
    nv, pv = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)  # normal respects face orientation
    p = (pv.x, pv.y, pv.z)
    n = (nv.x, nv.y, nv.z)
    rel = sub(p, origin)
    radial = sub(rel, mul(direction, dot(rel, direction)))  # axis -> point, perpendicular part
    return dot(n, radial) < 0


def _t_range(face, origin, direction):
    """Where the face starts and ends along the axis (as distances from origin)."""
    ts = []
    for e in face.Edges():
        for k in range(11):
            p = e.positionAt(k / 10)
            ts.append(dot(sub((p.x, p.y, p.z), origin), direction))
    return min(ts), max(ts)


def _radius_at(face_info, t):
    """Radius of a cylinder or cone face at axis position t."""
    if face_info["kind"] == "cylinder":
        return face_info["radius"]
    # cone: radius changes linearly with t
    apex_t = dot(sub(face_info["apex"], face_info["origin"]), face_info["dir"])
    return abs(t - apex_t) * math.tan(face_info["semi_angle"])


def find_holes(solid):
    """Find drilled holes in one solid. Returns a list of dicts (mm, CAD frame)."""
    # Step 1: every concave cylinder or cone face is a candidate hole wall.
    walls = []
    for f in solid.Faces():
        a = _axis_of(f)
        if a is None:
            continue
        origin, d, kind, params = a
        if not _is_concave(f, origin, d):
            continue
        walls.append({"face": f, "origin": origin, "dir": d, "kind": kind, **params})

    # Step 2: group walls that share one axis (same line in space) = one hole.
    groups = []
    for w in walls:
        for g in groups:
            ref = g[0]
            parallel = abs(abs(dot(w["dir"], ref["dir"])) - 1) < 1e-6
            rel = sub(w["origin"], ref["origin"])
            off_axis = norm(sub(rel, mul(ref["dir"], dot(rel, ref["dir"]))))
            if parallel and off_axis < AXIS_TOL:
                g.append(w)
                break
        else:
            groups.append([w])

    holes = []
    for g in groups:
        ref = g[0]
        origin = ref["origin"]
        d = ref["dir"]
        # Use one common direction and origin for every wall in the group.
        for w in g:
            w["dir"] = d if dot(w["dir"], d) > 0 else mul(w["dir"], -1)
            w["origin"] = origin
            w["t0"], w["t1"] = _t_range(w["face"], origin, d)

        t_min = min(w["t0"] for w in g)
        t_max = max(w["t1"] for w in g)
        depth = t_max - t_min

        # Step 3: which end is open? Probe a point just past each end, on the axis.
        eps = 0.05
        p_low = add(origin, mul(d, t_min - eps))
        p_high = add(origin, mul(d, t_max + eps))
        low_open = not solid.isInside(cq.Vector(*p_low), TOL)
        high_open = not solid.isInside(cq.Vector(*p_high), TOL)
        if not (low_open or high_open):
            continue  # an internal void, not a drilled hole
        through = low_open and high_open

        # Make the axis point INTO the part from the entry side (the side you drill from).
        # For a through hole, the entry is the end with the bigger opening (cbore / csk side).
        def end_radius(t):
            return max(_radius_at(w, t) for w in g if w["t0"] - 0.01 <= t <= w["t1"] + 0.01)
        if through:
            r_hi, r_lo = end_radius(t_max), end_radius(t_min)
            if abs(r_hi - r_lo) > TOL:
                entry_high = r_hi > r_lo
            else:
                # Plain through hole: both ends look the same. Pick the end so that the
                # drilling direction points "down" along its main axis (top of the part = entry).
                main_axis = max(range(3), key=lambda i: abs(d[i]))
                entry_high = d[main_axis] > 0
        else:
            entry_high = high_open
        entry_t = t_max if entry_high else t_min
        into = mul(d, -1) if entry_high else d
        entry_point = add(origin, mul(d, entry_t))

        cylinders = sorted([w for w in g if w["kind"] == "cylinder"], key=lambda w: w["radius"])
        cones = [w for w in g if w["kind"] == "cone"]
        if not cylinders:
            continue  # a cone on its own is a chamfer, not a hole
        main = cylinders[0]
        hole = {
            "type": "through" if through else "blind",
            "diameter": r(2 * main["radius"]),
            "depth": r(depth),
            "entry_point": [r(x) for x in entry_point],
            "axis_into_part": [r(x) for x in into],
            "faces": len(g),
        }

        # Step 4: extra features at the entry end.
        bigger = [c for c in cylinders if c["radius"] > main["radius"] + TOL]
        if bigger:
            cb = bigger[-1]
            hole["type"] = "counterbore"
            hole["cbore_diameter"] = r(2 * cb["radius"])
            hole["cbore_depth"] = r(cb["t1"] - cb["t0"])
        elif cones:
            cn = cones[0]
            hole["type"] = "countersink"
            hole["csk_diameter"] = r(2 * max(_radius_at(cn, cn["t0"]), _radius_at(cn, cn["t1"])), 2)
            hole["csk_angle"] = r(math.degrees(2 * cn["semi_angle"]), 1)
        if not through and hole["type"] in ("counterbore", "countersink"):
            hole["blind"] = True
        holes.append(hole)

    holes.sort(key=lambda h: (h["entry_point"][0], h["entry_point"][1], h["entry_point"][2]))
    return holes


# --------------------------------------------------------------------------------------------
# Fastener finder (rule based): bolt, nut, washer
# --------------------------------------------------------------------------------------------
# ISO metric coarse: nominal d, minor (tap) d, across flats (ISO 4032 / 4017), washer ID (ISO 7089)
METRIC = [
    # size,  d,   minor,  AF,  washer_id
    ("M3",   3.0,  2.39,  5.5,  3.2),
    ("M4",   4.0,  3.14,  7.0,  4.3),
    ("M5",   5.0,  4.02,  8.0,  5.3),
    ("M6",   6.0,  4.77, 10.0,  6.4),
    ("M8",   8.0,  6.47, 13.0,  8.4),
    ("M10", 10.0,  8.16, 16.0, 10.5),
    ("M12", 12.0,  9.85, 18.0, 13.0),
    ("M16", 16.0, 13.55, 24.0, 17.0),
    ("M20", 20.0, 16.93, 30.0, 21.0),
    ("M24", 24.0, 20.32, 36.0, 25.0),
]


def _hex_across_flats(solid, axis):
    """If the solid has 6 flat side faces parallel to axis forming a hexagon, return the
    across-flats size in mm, else None."""
    sides = []
    for f in solid.Faces():
        if face_kind(f) != GeomAbs_Plane:
            continue
        n = f.normalAt()
        n = (n.x, n.y, n.z)
        if abs(dot(n, axis)) < 1e-6:          # side wall: normal is perpendicular to axis
            c = f.Center()
            sides.append((n, (c.x, c.y, c.z)))
    if len(sides) != 6:
        return None
    # Opposite faces have opposite normals. Across flats = distance between them.
    widths = []
    for n, c in sides:
        for n2, c2 in sides:
            if dot(n, n2) < -0.999:
                widths.append(abs(dot(sub(c, c2), n)))
    return r(sum(widths) / len(widths), 2) if widths else None


def classify_fastener(name, solid):
    """Return a dict like {"type": "nut", "size": "M8", ...} or None if not a fastener."""
    cyl = []
    for f in solid.Faces():
        a = _axis_of(f)
        if a and a[2] == "cylinder":
            origin, d, _, p = a
            cyl.append({"r": p["radius"], "dir": d, "origin": origin,
                        "concave": _is_concave(f, origin, d), "face": f})
    if not cyl:
        return None
    axis = cyl[0]["dir"]
    # length along the axis
    ts = [dot((vx.X, vx.Y, vx.Z), axis) for vx in solid.Vertices()]
    length = max(ts) - min(ts)
    af = _hex_across_flats(solid, axis)
    holes = [c for c in cyl if c["concave"]]
    shafts = [c for c in cyl if not c["concave"]]

    result = None
    if af and holes and not shafts:
        d = 2 * min(c["r"] for c in holes)
        size = min(METRIC, key=lambda m: abs(m[2] - d))  # nut hole ~ minor diameter
        result = {"type": "nut", "size": size[0], "across_flats": af, "height": r(length, 2)}
    elif af and shafts:
        d = 2 * min(c["r"] for c in shafts)
        size = min(METRIC, key=lambda m: abs(m[1] - d))
        _, shaft_t1 = _t_range(min(shafts, key=lambda c: c["r"])["face"], (0, 0, 0), axis)
        shaft_t0, _ = _t_range(min(shafts, key=lambda c: c["r"])["face"], (0, 0, 0), axis)
        result = {"type": "bolt", "size": size[0], "across_flats": af,
                  "length": r(shaft_t1 - shaft_t0, 2), "shank_diameter": r(d, 2)}
    elif not af and holes and shafts:
        inner = 2 * min(c["r"] for c in holes)
        outer = 2 * max(c["r"] for c in shafts)
        if length < 0.25 * outer:                    # thin ring = washer
            size = min(METRIC, key=lambda m: abs(m[4] - inner))
            result = {"type": "washer", "size": size[0], "inner_diameter": r(inner, 2),
                      "outer_diameter": r(outer, 2), "thickness": r(length, 2)}
    if result is None:
        return None
    if af:
        expected_af = dict((m[0], m[3]) for m in METRIC)[result["size"]]
        result["across_flats_matches_iso"] = abs(expected_af - af) < 0.5
    result["name"] = name
    return result


# --------------------------------------------------------------------------------------------
# Wireframe (feature edges) for Unity
# --------------------------------------------------------------------------------------------
def edge_polylines(solid, chord_mm=0.5):
    """Every B-rep edge as a list of points. Straight edges = 2 points, curves = more."""
    out = []
    for e in solid.Edges():
        if e.geomType() == "LINE":
            pts = [e.startPoint(), e.endPoint()]
        else:
            n = max(8, min(128, int(e.Length() / chord_mm)))
            pts = [e.positionAt(i / n) for i in range(n + 1)]
        out.append([[r(p.x), r(p.y), r(p.z)] for p in pts])
    return out


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2))
