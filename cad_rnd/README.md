# CAD R&D kit: read a CAD file, find its size, wireframe, holes and fasteners

This folder is the **R&D (research) step** before we build the real backend.
It answers one question: *can a computer read a customer's CAD file and pull out the
facts we need for the AR overlay, with no one measuring by hand?*

It is plain Python. It does not touch the Unity project.

## What each script does

| Script | What it answers | Output |
|---|---|---|
| `scripts/make_test_parts.py` | Makes two test CAD files with **known answers** | `test_parts/*.step` + `*.expected.json` |
| `scripts/01_inspect_step.py` | Can we read the file? How big is it? What faces does it have? | printed report |
| `scripts/02_find_holes.py` | Where are the holes, what type, what size, how deep? | `output/<name>.holes.json` |
| `scripts/03_find_fasteners.py` | Which parts are bolts, nuts, washers, and what M size? | `output/<name>.fasteners.json` |
| `scripts/04_export_for_unity.py` | Make the files Unity will load | `output/<name>.glb` + `output/<name>.features.json` |
| `scripts/run_all.py` | Runs everything above and prints PASS / FAIL | summary |
| `scripts/cadkit.py` | Shared code used by all the scripts (the real logic is here) | - |

The test parts:

* `plate_with_holes.step`: a 120 x 80 x 10 mm plate with a through hole (8 mm), a blind hole
  (6 mm, 5 mm deep), a counterbored hole (6.6 mm, 11 mm x 4 mm counterbore) and a countersunk hole
  (5.5 mm, 10 mm at 90 degrees).
* `bolt_nut_washer.step`: an assembly with a hex bolt M8 x 30, an M8 washer and an M8 hex nut.

## Setup on Windows (one time, about 10 minutes)

1. **Install Python 3.13 (64-bit)** from https://www.python.org/downloads/windows/
   On the first installer screen, tick **"Add python.exe to PATH"**.
2. Open **PowerShell** in this folder (`cad_rnd`). In File Explorer: click the address bar,
   type `powershell`, press Enter.
3. Make a private Python environment for this kit and install the CAD engine:
   ```powershell
   py -3.13 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
   If PowerShell says running scripts is disabled, run this once, then try again:
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
4. Check everything works:
   ```powershell
   python scripts\run_all.py
   ```
   You should see **PASS** on all six lines.

Next time, you only need step 2 and `.\.venv\Scripts\Activate.ps1`.

## Try it on your own CAD file

Export your model from your CAD tool (SolidWorks, Fusion 360, Inventor, FreeCAD, Onshape, Creo)
as **STEP (.step or .stp)**, then:

```powershell
python scripts\01_inspect_step.py "D:\path\to\your_part.step"
python scripts\02_find_holes.py   "D:\path\to\your_part.step"
python scripts\03_find_fasteners.py "D:\path\to\your_assembly.step"
python scripts\04_export_for_unity.py "D:\path\to\your_part.step"
```

Why STEP and not OBJ / FBX / STL? Those are only triangles. A STEP file keeps the real
geometry: "this face is a cylinder of radius 4 mm on this axis". That is what lets us find a hole
exactly instead of guessing from triangles.

## How the hole finder works (no AI, just rules)

1. Take every **cylinder** and **cone** face in the part.
2. Keep only **concave** ones (the face wraps around air, like the inside of a hole). The face
   normal points toward the axis. A shaft or boss is the opposite, so it is skipped.
3. **Group** faces that share the same axis line: one group is one hole.
4. Probe a point just past each end of the group, on the axis. **Air at both ends = through
   hole. Air at one end = blind hole.**
5. A wider cylinder at the entry end = **counterbore**. A cone at the entry end = **countersink**.

It also works when the part is rotated or moved, because it only uses the axes, not X/Y/Z.

## How the fastener finder works (rules, first version)

* **Bolt** = a hexagon (6 flat side faces) + a solid round shaft.
* **Nut** = a hexagon + a round hole.
* **Washer** = a thin flat ring (thickness under 1/4 of its outer diameter).
* **Size** = the nearest ISO metric size (M3 to M24) from the shaft or hole diameter, then checked
  against the ISO across-flats size (M8 = 13 mm).

Real downloaded fasteners often have modelled threads, chamfers and part names like "ISO 4032 M8".
That is the next thing to test with real files (see "What is next").

## The files Unity will load

* `<name>.glb`: the shaded 3D model, in **metres**, glTF frame (+Y up). Unity loads it at runtime
  with the **glTFast** package (`com.unity.cloud.gltfast`).
* `<name>.features.json`: same frame and units as the GLB, so they line up. It holds:
  * `size_mm` of the whole model and of each part
  * `parts[].holes[]`: type, diameter, depth, `entry_point`, `axis_into_part`
  * `parts[].fastener`: bolt / nut / washer, M size, across flats, length
  * `parts[].edges[]`: the wireframe as polylines (straight edge = 2 points, curve = many points)

**Unity conversion:** glTFast flips X when it brings glTF into Unity, so for any point
in `features.json`, Unity position = `(-x, y, z)`. The GLB is flipped for you by glTFast.

## Numbers from the test run

```
plate_with_holes.step   120 x 80 x 10 mm, 14 faces, 29 edges
  through      dia 8.0   depth 10.0
  blind        dia 6.0   depth 5.0
  counterbore  dia 6.6   depth 10.0  cbore 11.0 x 4.0
  countersink  dia 5.5   depth 10.0  csk 10.0 @ 90 deg
  -> 4 / 4 PASS

bolt_nut_washer.step
  Hex Bolt M8x30 -> bolt M8, 13 mm across flats, 30 mm long
  Washer M8      -> washer M8, 8.4 / 16 mm, 1.6 thick
  Hex Nut M8     -> nut M8, 13 mm across flats, 6.8 high
  -> 3 / 3 PASS

GLB size matches CAD size on both files (PASS)
```

## What is next (the R&D checklist)

1. Run `run_all.py` on your PC and confirm 6 x PASS.
2. Run the scripts on **3 to 5 of your real company STEP files** and note what is wrong.
3. Download real fasteners (McMaster-Carr or a supplier site, STEP format) and test
   `03_find_fasteners.py` on threaded, chamfered models.
4. Decide the open questions in the R&D document (section 9): which CAD formats to accept,
   how big files can be, and where the server runs.
5. Then wrap these scripts in a small web API (FastAPI) so Unity can upload a file and get back
   the `.glb` + `features.json`.
