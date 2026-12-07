#!/usr/bin/env python3
"""Regression test verifying zero unretracted long BRICK travels and clean wipes."""

import math
import pathlib
import re
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "bricklayers.py"
SAMPLES = [
    REPO_ROOT / "sample_gcode" / "Sample_3DBenchy_5walls_classic.gcode",
    REPO_ROOT / "sample_gcode" / "Sample_BrickLayersChallengeSimple_5walls.gcode",
]

RE_X = re.compile(r"X(-?\d+\.?\d*)")
RE_Y = re.compile(r"Y(-?\d+\.?\d*)")
RE_E = re.compile(r"E(-?\d+\.?\d*)")


def audit_gcode(path: pathlib.Path) -> dict:
    x = y = 0.0
    retracted = 0.0
    in_wipe = False
    unret_gt2mm = 0
    unret_gt10mm = 0
    max_unret_mm = 0.0
    bad_wipe = 0
    rel_e = False
    cur_e = 0.0

    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = raw.strip()
        if s.startswith(";WIPE_START"):
            in_wipe = True
        elif s.startswith(";WIPE_END"):
            in_wipe = False
        if in_wipe and "BRICK: Travel Fix" in s:
            bad_wipe += 1

        code = s.split(";", 1)[0].strip()
        if not code:
            continue
        if code.startswith("M83"):
            rel_e = True
            continue
        if code.startswith("M82"):
            rel_e = False
            continue
        if code.startswith("G92"):
            me = RE_E.search(code)
            if me:
                cur_e = float(me.group(1))
            continue
        if not (code.startswith("G0 ") or code.startswith("G1 ")):
            continue

        mx, my, me = RE_X.search(code), RE_Y.search(code), RE_E.search(code)
        nx = float(mx.group(1)) if mx else x
        ny = float(my.group(1)) if my else y
        de = 0.0
        if me:
            ev = float(me.group(1))
            de = ev if rel_e else (ev - cur_e)
            cur_e = (cur_e + ev) if rel_e else ev

        dist = math.hypot(nx - x, ny - y)
        if de < -0.05:
            retracted += de
        elif de > 0.05 and retracted < 0:
            retracted = min(0.0, retracted + de)
        elif dist > 0.01 and retracted > -0.1 and "BRICK:" in s:
            if dist > 2.0:
                unret_gt2mm += 1
            if dist > 10.0:
                unret_gt10mm += 1
            if dist > max_unret_mm:
                max_unret_mm = dist
        x, y = nx, ny

    return {
        "unret_gt2mm": unret_gt2mm,
        "unret_gt10mm": unret_gt10mm,
        "max_unret_mm": round(max_unret_mm, 2),
        "bad_wipe": bad_wipe,
    }


def main() -> int:
    for sample in SAMPLES:
        with tempfile.TemporaryDirectory() as td:
            out = pathlib.Path(td) / sample.name
            out.write_bytes(sample.read_bytes())
            res = subprocess.run(
                [sys.executable, str(SCRIPT), "-startAtLayer", "3", "-extrusionMultiplier", "1.05", "-enabled", "1", str(out)],
                capture_output=True,
                text=True,
            )
            assert res.returncode == 0, f"{sample.name} failed (rc={res.returncode}): {res.stderr}"
            stats = audit_gcode(out)
            print(f"[PASS] {sample.name}: {stats}")
            assert stats["unret_gt2mm"] == 0, f"Unretracted >2mm travels found in {sample.name}: {stats}"
            assert stats["unret_gt10mm"] == 0, f"Unretracted >10mm travels found in {sample.name}: {stats}"
            assert stats["bad_wipe"] == 0, f"Travel Fix injected inside wipe block in {sample.name}: {stats}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
