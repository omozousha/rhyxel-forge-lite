#!/usr/bin/env python3
"""
pixel_forge_qa.py — Deterministic Sprite Finishing, Palette Lock, Scale-Drift & Signal-Color QA Tool.
Inspired by 0x0funky/agent-sprite-forge (MIT) and integrated into rhyxel-forge-lite v4.4.

Capabilities:
  1. Audit per-row frame scale drift (>12% height deviation from row median) & foot baseline jumps.
  2. Audit palette discipline (unique opaque colors & semi-transparent soft-fringe pixel count).
  3. Quantize & lock a sprite sheet to a crisp master palette with binary alpha (0 soft pixels).
  4. Estimate contact-foot movement speed (px/sec) to eliminate foot-sliding in walk/run cycles.
  5. Swap temporary signal colors (e.g., quadruped legs / colored gloves) back to master palette colors.
"""
import argparse, json, sys
import numpy as np
from PIL import Image


def parse_hex(h):
    h = h.strip().lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: #{h}")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.int16)


def swap_signal_colors(arr, swaps, tol=36):
    out = arr.copy()
    rgb = out[:, :, :3].astype(np.int16)
    alpha = out[:, :, 3]
    total_replaced = 0
    for item in swaps:
        src = parse_hex(item["from"])
        dst = parse_hex(item["to"])
        local_tol = int(item.get("tol", tol))
        dist = np.sqrt(np.sum((rgb - src) ** 2, axis=2))
        mask = (alpha > 10) & (dist <= local_tol)
        count = int(mask.sum())
        total_replaced += count
        out[mask, 0] = int(dst[0])
        out[mask, 1] = int(dst[1])
        out[mask, 2] = int(dst[2])
    return out, total_replaced


def quantize_binary_alpha(img, n_colors=48, alpha_thresh=128):
    """Quantize ONLY opaque foreground pixels so transparent background never steals palette slots or shifts skin tones."""
    arr = np.array(img.convert("RGBA"))
    alpha = arr[:, :, 3]
    opaque_mask = alpha >= alpha_thresh

    if not opaque_mask.any():
        return img.convert("RGBA")

    fg_pixels = arr[opaque_mask, :3]
    # Pack foreground pixels into a 1D-tall RGB strip so MEDIANCUT sees 100% foreground colors
    n_fg = fg_pixels.shape[0]
    strip_w = 512
    strip_h = (n_fg + strip_w - 1) // strip_w
    padded = np.zeros((strip_h * strip_w, 3), dtype=np.uint8)
    padded[:n_fg] = fg_pixels
    if strip_h * strip_w > n_fg:
        padded[n_fg:] = fg_pixels[-1]
    strip_img = Image.fromarray(padded.reshape((strip_h, strip_w, 3)), mode="RGB")
    q_strip = strip_img.quantize(colors=int(n_colors), method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q_fg = np.array(q_strip.convert("RGB")).reshape((-1, 3))[:n_fg]

    out = np.zeros_like(arr)
    out[opaque_mask, :3] = q_fg
    out[opaque_mask, 3] = 255
    return Image.fromarray(out, mode="RGBA")


def audit_sheet(arr, cols, rows, fps=8.0, drift_thresh=0.12, baseline_thresh=0.08):
    h, w, _ = arr.shape
    cw, ch = w // cols, h // rows
    alpha = arr[:, :, 3]

    # Palette & soft-pixel metrics
    opaque = alpha == 255
    soft = (alpha > 0) & (alpha < 255)
    soft_count = int(soft.sum())
    if (alpha > 10).any():
        vis_rgb = arr[alpha > 10, :3]
        # Unique RGB count (fast packed int32)
        packed = (vis_rgb[:, 0].astype(np.int32) << 16) | (vis_rgb[:, 1].astype(np.int32) << 8) | vis_rgb[:, 2].astype(np.int32)
        unique_colors = int(np.unique(packed).size)
    else:
        unique_colors = 0

    warnings = []
    row_reports = []

    for r in range(rows):
        heights, bottoms, widths = [], [], []
        for c in range(cols):
            cell_a = alpha[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            ys, xs = np.where(cell_a > 20)
            if ys.size == 0:
                heights.append(0)
                bottoms.append(None)
                widths.append(0)
                continue
            heights.append(int(ys.max() - ys.min() + 1))
            bottoms.append(int(ys.max()))
            widths.append(int(xs.max() - xs.min() + 1))

        valid_h = [x for x in heights if x > 0]
        valid_b = [x for x in bottoms if x is not None]
        if not valid_h:
            continue

        med_h = float(np.median(valid_h))
        med_b = float(np.median(valid_b))
        med_w = float(np.median([x for x in widths if x > 0]))

        row_warns = []
        for c, (fh, fb) in enumerate(zip(heights, bottoms)):
            if fh == 0:
                continue
            h_drift = abs(fh - med_h) / med_h
            if h_drift > drift_thresh:
                msg = f"Row {r} Col {c}: [SCALE_DRIFT] h={fh}px vs row median {med_h:.1f}px ({h_drift*100:.1f}%)"
                warnings.append(msg)
                row_warns.append(msg)
            if fb is not None:
                b_drift = abs(fb - med_b) / med_h
                if b_drift > baseline_thresh:
                    msg = f"Row {r} Col {c}: [BASELINE_FLOAT] foot_y={fb}px vs median {med_b:.1f}px ({b_drift*100:.1f}%)"
                    warnings.append(msg)
                    row_warns.append(msg)

        # Conservative contact-foot stride speed estimate (~0.32 * body_width per step)
        est_px_per_sec = round(med_w * 0.32 * fps, 1)
        row_reports.append({
            "row": r,
            "median_height_px": round(med_h, 1),
            "median_baseline_y": round(med_b, 1),
            "recommended_walk_speed_px_s": est_px_per_sec,
            "warnings": row_warns,
        })

    return {
        "image_size": [w, h],
        "cell_size": [cw, ch],
        "grid": [cols, rows],
        "unique_visible_colors": unique_colors,
        "soft_fringe_pixels": soft_count,
        "warnings": warnings,
        "rows": row_reports,
    }


def main():
    ap = argparse.ArgumentParser(description="ASF-inspired pixel sprite QA, palette lock & signal-color tool")
    ap.add_argument("--input", required=True, help="Input RGBA sprite sheet PNG")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=4)
    ap.add_argument("--fps", type=float, default=8.0, help="Playback FPS for stride speed estimation")
    ap.add_argument("--quantize-colors", type=int, default=0, help="If >0, lock palette to N colors with binary alpha")
    ap.add_argument("--swap-signals", default="", help="Optional JSON file with [{'from':'#RRGGBB','to':'#RRGGBB','tol':36}]")
    ap.add_argument("--output", default="", help="Optional output PNG path when quantizing or swapping signals")
    ap.add_argument("--json", action="store_true", help="Print JSON report")
    args = ap.parse_args()

    img = Image.open(args.input).convert("RGBA")
    arr = np.array(img)
    swapped_px = 0

    if args.swap_signals:
        with open(args.swap_signals, "r", encoding="utf-8") as f:
            swaps = json.load(f)
        arr, swapped_px = swap_signal_colors(arr, swaps)
        img = Image.fromarray(arr, mode="RGBA")

    if args.quantize_colors and args.quantize_colors > 0:
        img = quantize_binary_alpha(img, n_colors=args.quantize_colors)
        arr = np.array(img)

    if args.output:
        img.save(args.output)

    report = audit_sheet(arr, args.cols, args.rows, fps=args.fps)
    if args.swap_signals:
        report["signal_pixels_swapped"] = swapped_px
    if args.output:
        report["output_written"] = args.output

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"PIXEL FORGE QA: {args.input} ({report['image_size'][0]}x{report['image_size'][1]}, grid {args.cols}x{args.rows})")
        print(f"  Palette: {report['unique_visible_colors']} unique colors | Soft alpha fringe pixels: {report['soft_fringe_pixels']}")
        for rr in report["rows"]:
            print(f"  Row {rr['row']}: median_h={rr['median_height_px']}px, foot_y={rr['median_baseline_y']}px, est_stride_speed={rr['recommended_walk_speed_px_s']} px/s")
        if report["warnings"]:
            print(f"  WARNINGS ({len(report['warnings'])}):")
            for w in report["warnings"]:
                print(f"    - {w}")
        else:
            print("  STATUS: CLEAN (0 scale-drift / baseline warnings)")


if __name__ == "__main__":
    main()
