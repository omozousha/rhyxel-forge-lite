#!/usr/bin/env python3
"""Measure exact opaque reference height (refH) and per-row foot baseline (bottoms)
for any transparent sprite sheet so HTML scenes never drift from cell-padding differences.

Usage:
  python3 scripts/sprite_metrics.py hero.png --cols 4 --rows 4
  python3 scripts/sprite_metrics.py *.png --cols 4 --rows 4 --json
"""
import argparse
import json
import os
from PIL import Image


def measure_sheet(path, cols=4, rows=4, ref_row=0):
    if cols <= 0 or rows <= 0:
        raise ValueError("Grid columns and rows must be positive")
    if not 0 <= ref_row < rows:
        raise ValueError(f"Reference row must be between 0 and {rows - 1}")
    with Image.open(path) as source:
        if source.width % cols or source.height % rows:
            raise ValueError(f"{source.width}x{source.height} sheet is not divisible by {cols}x{rows}")
        im = source.convert("RGBA")
    cw, ch = im.width // cols, im.height // rows
    row_heights = []
    row_bottoms = []
    for r in range(rows):
        hs, bs = [], []
        for c in range(cols):
            alpha = im.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)).split()[-1]
            bb = alpha.getbbox()
            if bb:
                hs.append(bb[3] - bb[1])
                bs.append(bb[3])
        if hs:
            row_heights.append(round(sum(hs) / len(hs), 1))
            row_bottoms.append(round(sum(bs) / len(bs), 1))
        else:
            row_heights.append(0.0)
            row_bottoms.append(float(ch))
    ref_h = row_heights[ref_row] or max(row_heights)
    if not ref_h:
        raise ValueError("Sprite sheet is fully transparent")
    return {
        "file": os.path.basename(path),
        "cell": [cw, ch],
        "refH": ref_h,
        "rowHeights": row_heights,
        "bottoms": row_bottoms,
    }


def main():
    ap = argparse.ArgumentParser(description="Measure exact opaque sprite refH and per-row foot baselines")
    ap.add_argument("images", nargs="+", help="Path(s) to transparent sprite sheet PNG(s)")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=4)
    ap.add_argument("--ref-row", type=int, default=0, help="Idle/standing row index used as refH")
    ap.add_argument("--walk-facing", choices=["left", "right"], default="right",
                    help="Native walk facing of the sheet's walk row (inspect visually; do not guess)")
    ap.add_argument("--json", action="store_true", help="Output compact JSON object keyed by filename stem")
    args = ap.parse_args()

    results = {}
    for p in args.images:
        stem = os.path.splitext(os.path.basename(p))[0]
        try:
            results[stem] = measure_sheet(p, args.cols, args.rows, args.ref_row)
        except (OSError, ValueError) as exc:
            ap.error(f"{p}: {exc}")

    if args.json:
        js_meta = {
            k: {"refH": v["refH"], "bottoms": v["bottoms"], "walkFacing": args.walk_facing}
            for k, v in results.items()
        }
        print(json.dumps(js_meta, indent=2))
    else:
        for k, v in results.items():
            print(f"{k}: cell={v['cell'][0]}x{v['cell'][1]} | refH={v['refH']} | rowH={v['rowHeights']} | bottoms={v['bottoms']}")


if __name__ == "__main__":
    main()
