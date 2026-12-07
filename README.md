# Bricklayers
Interlocking Layers Post-Processing Script for PrusaSlicer, OrcaSlicer, and BambuStudio

> ### Retraction, Oozing & Wall-Blob Fix (Fork Patch)
> This fork fixes five retraction/travel bugs in `v0.2.1` that caused long unretracted travels, PETG/PLA oozing, and wall blobs (especially in Bambu Studio / OrcaSlicer):
> 1. **Fake zero-distance travels:** `generate_deffered_perimeters()` and `kept_loops` previously called `travel_to(target, ..., target, ...)`, causing `distance(start, target) == 0 < 1.5 mm` and emitting `; BRICK: Travel (no-retraction)` even across long multi-part jumps. Real nozzle start coordinates (`myline.previous` / `last_noninternalperimeter_state`) are now passed.
> 2. **Unretracted exit jumps (`BRICK: Calculated to next coordinate`):** Raw `G1 X Y` exit moves after deferred and kept perimeters now route through `travel_to()` with full retraction, wipe, and Z-hop (respecting `already_retracted` / `leave_retracted` to prevent double retracts).
> 3. **Exact wipe E-debt & `loop is None` full retraction:** When `loop is None`, full `retraction_length` is retracted instead of a partial fraction; in `wipe()`, retraction debt now sums the exact emitted `moving_extrusions`.
> 4. **No Travel-Fix injection inside wipe blocks:** Preserves slicer wipe blocks (`if simulator.moved_in_xy and not feature.wiping:`, aligned with community PR #52).
> 5. **Absolute Extrusion (`M82`) exit ordering:** Defers `M82` + `G92 E` restoration until *after* relative-extrusion exit `travel_to()` moves so both `M83` and `M82` G-code preserve exact `E` balance.
>
> #### Verified Results on Official Sample G-code (`sample_tests/test_retraction_fix.py`)
> | Sample File | Upstream `v0.2.1` (`>2mm` / `>10mm` / max) | This Fork (`>2mm` / `>10mm` / max) |
> | :--- | :---: | :---: |
> | `Sample_3DBenchy_5walls_classic.gcode` | `650` / `393` / `45.69 mm` | **`0` / `0` / `1.35 mm`** |
> | `Sample_BrickLayersChallengeSimple_5walls.gcode` (`M82`) | `96` / `62` / `17.65 mm` | **`0` / `0` / `1.31 mm`** |
>
> *(Note: Direct-drive printers like Bambu Lab P1P/X1C see ~1–4% print time delta with zero stringing/oozing on PETG and PLA. For very soft TPU or long Bowden extruders, you can adjust `travel_threshold` in `travel_to()` if desired.)*

## Video about this script:
[![Brick Layers for everybody](https://img.youtube.com/vi/qqJOa46OTTs/maxresdefault.jpg)](https://www.youtube.com/watch?v=qqJOa46OTTs)

---
# We are back: v0.2.1

I made major changes on travel, retraction, and wiping. It is printing much better. 

But just like a 0.6mm nozzle, it seems Brick Layers is prone to stringing - time to start playing with settings and share our findings!

!['CaliCat' printed with Brick Layers on the Elegoo Centauri Carbon](docs/img/v0.2.1.jpg)

---

## Install Python or Pypy
To use the script, you need **Python 3** installed in your machine:
- [Download Python 3](https://www.python.org/downloads/) CPython, or
- [Download PyPy 3](https://pypy.org/download.html) PYPY (faster)

---

## Setup in your Slicer
Edit the **"Post processing scripts"** section in your slicer.

!['Post-processing Scripts' example, in Orca Slicer](docs/img/postprocessingscripts_orca.png)

**Make sure to update the path** to match:
- Your **Python installation** folder.
- The folder where **you saved `bricklayers.py`**.

### **Windows Examples 🖥️**
- Normal Python (CPython):<br>
```"%USERPROFILE%\AppData\Local\Programs\Python\Python313\python.exe" "C:\3DPrinting\Scripts\bricklayers.py" -startAtLayer 3 -extrusionMultiplier 1.05 -enabled 1;```
- PYPY3:<br>
```"C:\3DPrinting\pypy3.11-v7.3.19-win64\pypy3.exe" "C:\3DPrinting\Scripts\bricklayers.py" -startAtLayer 3 -extrusionMultiplier 1.05 -enabled 1;```

### **Mac/Linux Examples 🍏 🐧**
- CPython (installed globally):<br>
```/usr/local/bin/python3 /Volumes/3DPrinting/Scripts/bricklayers.py -startAtLayer 3 -extrusionMultiplier 1.05 -enabled 1;```
- CPython (installed locally):<br>
```/Users/YourName/.pyenv/shims/python3 /Volumes/3DPrinting/Scripts/bricklayers.py -startAtLayer 3 -extrusionMultiplier 1.05 -enabled 1;```
- PyPy3 (installed globally):<br>
```/usr/local/bin/pypy3 /Volumes/3DPrinting/Scripts/bricklayers.py -startAtLayer 3 -extrusionMultiplier 1.05 -enabled 1;```
- PyPy3 (installed locally):<br>
```/Users/YourName/.pyenv/versions/pypy3/bin/pypy3 /Volumes/3DPrinting/Scripts/bricklayers.py -startAtLayer 3 -extrusionMultiplier 1.05 -enabled 1;```

### **Wall Generator** and **Walls printing order**:
In "Quality", "Walls printing order" be sure you select **"Inner/Outer"** - this is very important for the right detection of the Loops 'Depth':

!['Wall generator' to 'Classic' and 'Inner/Outer', in Orca Slicer](docs/img/wallorder_orca.png)

In **Prusa Slicer** you can choose **Classic** or **Arachne**, both work equaly fine. 
But on **Orca Slicer** and **Bambu Studio** forks, Arachne sometimes creates orphaned loops that will turn into minor glitches in Brick Layers (I cannot fix, so far) - so I recommend **'Classic'**.

### **Disable Arc fitting** (for now)
The plan, from the beginning, is to support ARC. But it's not completely done yet - it needs an algorithm to calculate Bounding Boxes of the exact area an arc of any arbitrary angle occupies, ideally without making the script much slower.

### **Binary G-code** on Prusa Slicer:
You must **disable** `"Supports binary G-code"` in **Printers → General → Firmware** (Expert Mode)

The Binary G-code format is **incompatible with post-processing scripts**.

---

# How to see the Preview?

Saddly, none of the slicers show the changes automatically - which is weird since we can see they are running the Post-processing Script every time we slice.

We need to **drag the exported gcode file back to the Slicer** to see the results of any Post-Processing Script.

I wish this was different. Post-processing scripts would be more appealing if previewing was automatic.

More details: https://github.com/GeekDetour/BrickLayers/issues/20

---

## Command Line Interface
You can use the script to modify GCode files outside of the slicer.
First, I recommend you to check 2 examples in this file:
https://github.com/GeekDetour/BrickLayers/blob/main/sample_tests/simpletest.sh

Try running it once, as provided.

If you downloaded or cloned the repository, in your Terminal, go to the repository and:
```sh
cd sample_tests
chmod +x simpletest.sh
./simpletest.sh
```

You should see something like this:
![running the simpletest.sh on your machine](docs/img/cli_simpletest.png)



