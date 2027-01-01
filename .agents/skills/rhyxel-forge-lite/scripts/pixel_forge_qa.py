#!/usr/bin/env python3
"""
pixel_forge_qa.py — Deterministic Sprite Finishing, Palette Lock, Scale-Drift & Signal-Color QA Tool.
Inspired by 0x0funky/agent-sprite-forge (MIT) and integrated into rhyxel-forge-lite.

Capabilities:
  1. Audit per-row frame scale drift (>12% height deviation from row median) & foot baseline jumps.
  2. Detect duplicate or near-duplicate poses within each animation row.
  3. Clean isolated orphan noise pixels and auto-align frames to a locked horizontal center + foot baseline.
  4. Quantize foreground-only colors or lock to a shared master palette using perceptual OKLab distance.
  5. Estimate contact-foot movement speed (px/sec) and export an animation timing manifest JSON.
  6. Swap temporary signal colors (e.g., quadruped legs / colored gloves) back to master palette colors.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from PIL import Image


def parse_hex(h):
    h = h.strip().lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: #{h}")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.int16)


def rgb_to_hex(rgb):
    return f"#{int(rgb[0]):02x}{int(rgb[1]):02x}{int(rgb[2]):02x}"


def srgb_to_oklab(rgb_u8):
    """Convert uint8 sRGB array (..., 3) to perceptual OKLab float32 array (..., 3)."""
    c = rgb_u8.astype(np.float32) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_ = np.cbrt(l)
    m_ = np.cbrt(m)
    s_ = np.cbrt(s)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b_ = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return np.stack([L, a, b_], axis=-1)


def load_palette(path):
    """Load a master palette from a .json or .hex file as (N, 3) uint8 RGB array."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        data = json.loads(text)
        items = data.get("colors", []) if isinstance(data, dict) else data
    else:
        items = []
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("//") or line.startswith(";"):
                continue
            items.append(line.split()[0])
    if not items:
        raise ValueError(f"Palette file {path} contains no colors")
    rgb = np.array([parse_hex(item) for item in items], dtype=np.uint8)
    return rgb


def save_palette(arr, path, n_colors=48, alpha_thresh=128):
    """Extract opaque foreground colors (quantizing if needed) and save to .json or .hex."""
    img = quantize_binary_alpha(Image.fromarray(arr, mode="RGBA"), n_colors=n_colors, alpha_thresh=alpha_thresh)
    q_arr = np.array(img)
    mask = q_arr[:, :, 3] >= alpha_thresh
    if not mask.any():
        raise ValueError("Cannot export palette from a fully transparent sprite sheet")
    vis_rgb = q_arr[mask, :3]
    packed = (vis_rgb[:, 0].astype(np.int32) << 16) | (vis_rgb[:, 1].astype(np.int32) << 8) | vis_rgb[:, 2].astype(np.int32)
    uniq, counts = np.unique(packed, return_counts=True)
    order = np.argsort(-counts)
    uniq = uniq[order]
    hex_colors = [f"#{int(v):06x}" for v in uniq]
    p = Path(path)
    if p.suffix.lower() == ".json":
        p.write_text(json.dumps({"colors": hex_colors}, indent=2), encoding="utf-8")
    else:
        p.write_text("\n".join(hex_colors) + "\n", encoding="utf-8")
    return hex_colors


def map_to_palette_oklab(img, palette_rgb, alpha_thresh=128, chunk_size=8192):
    """Map every opaque foreground pixel to the closest color in palette_rgb using OKLab distance."""
    arr = np.array(img.convert("RGBA"))
    alpha = arr[:, :, 3]
    opaque_mask = alpha >= alpha_thresh
    if not opaque_mask.any():
        return Image.fromarray(np.zeros_like(arr), mode="RGBA")

    fg_rgb = arr[opaque_mask, :3]
    fg_lab = srgb_to_oklab(fg_rgb)
    pal_lab = srgb_to_oklab(palette_rgb)

    out_fg = np.empty_like(fg_rgb)
    for start in range(0, fg_lab.shape[0], chunk_size):
        end = min(start + chunk_size, fg_lab.shape[0])
        diff = fg_lab[start:end, None, :] - pal_lab[None, :, :]
        dist2 = np.sum(diff * diff, axis=2)
        idx = np.argmin(dist2, axis=1)
        out_fg[start:end] = palette_rgb[idx]

    out = np.zeros_like(arr)
    out[opaque_mask, :3] = out_fg
    out[opaque_mask, 3] = 255
    return Image.fromarray(out, mode="RGBA")


def remove_orphan_pixels(arr, max_component_size=2, alpha_thresh=20):
    """Remove isolated opaque specks (8-connected components <= max_component_size)."""
    if max_component_size <= 0:
        return arr.copy(), 0
    out = arr.copy()
    mask = out[:, :, 3] >= alpha_thresh
    h, w = mask.shape
    ys, xs = np.where(mask)
    if ys.size == 0:
        return out, 0

    visited = set()
    removed = 0
    neighbors = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if (y0, x0) in visited:
            continue
        stack = [(y0, x0)]
        comp = []
        visited.add((y0, x0))
        too_big = False
        while stack:
            cy, cx = stack.pop()
            if not too_big:
                comp.append((cy, cx))
                if len(comp) > max_component_size:
                    too_big = True
            for dy, dx in neighbors:
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and (ny, nx) not in visited:
                    visited.add((ny, nx))
                    stack.append((ny, nx))
        if not too_big:
            for ry, rx in comp:
                out[ry, rx] = 0
                removed += 1
    return out, removed


def auto_align_sheet(arr, cols, rows, baseline_y=None, alpha_thresh=20):
    """Center each non-empty frame horizontally and lock its bottom opaque pixel to the row baseline."""
    h, w, _ = arr.shape
    cw, ch = w // cols, h // rows
    out = np.zeros_like(arr)
    aligned_frames = 0

    for r in range(rows):
        row_bottoms = []
        crops = []
        for c in range(cols):
            cell = arr[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            ys, xs = np.where(cell[:, :, 3] > alpha_thresh)
            if ys.size == 0:
                crops.append(None)
                continue
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            row_bottoms.append(y1 - 1)
            crops.append(cell[y0:y1, x0:x1])

        if not row_bottoms:
            continue
        target_bottom = int(baseline_y) if baseline_y is not None else int(round(float(np.median(row_bottoms))))
        target_bottom = max(0, min(ch - 1, target_bottom))

        for c, crop in enumerate(crops):
            if crop is None:
                continue
            ch_c, cw_c, _ = crop.shape
            dest_x = (cw - cw_c) // 2
            dest_y = target_bottom - (ch_c - 1)
            if dest_y < 0:
                dest_y = 0
            if dest_y + ch_c > ch:
                dest_y = max(0, ch - ch_c)
            if dest_x < 0:
                dest_x = 0
            if dest_x + cw_c > cw:
                dest_x = max(0, cw - cw_c)
            paste_h = min(ch_c, ch - dest_y)
            paste_w = min(cw_c, cw - dest_x)
            out[r * ch + dest_y:r * ch + dest_y + paste_h,
                c * cw + dest_x:c * cw + dest_x + paste_w] = crop[:paste_h, :paste_w]
            aligned_frames += 1

    return out, aligned_frames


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


def _crop_normalized_frame(cell, size=32, alpha_thresh=20):
    ys, xs = np.where(cell[:, :, 3] > alpha_thresh)
    if ys.size == 0:
        return None
    crop = cell[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    img = Image.fromarray(crop, mode="RGBA").resize((size, size), Image.Resampling.NEAREST)
    return np.array(img)


def frame_similarity(norm_a, norm_b, alpha_thresh=20):
    """Compute pose similarity [0..1] using alpha IoU and RGB agreement on overlapping pixels."""
    a1 = norm_a[:, :, 3] > alpha_thresh
    a2 = norm_b[:, :, 3] > alpha_thresh
    union = a1 | a2
    if not union.any():
        return 0.0
    inter = a1 & a2
    iou = float(inter.sum()) / float(union.sum())
    if not inter.any():
        return 0.0
    rgb_diff = np.abs(norm_a[inter, :3].astype(np.float32) - norm_b[inter, :3].astype(np.float32)) / 255.0
    rgb_sim = 1.0 - float(rgb_diff.mean())
    return round(0.55 * iou + 0.45 * rgb_sim, 4)


def build_frame_durations_ms(count, fps=8.0, preset="uniform"):
    """Build per-frame durations in milliseconds with optional anime-style timing curves."""
    base = 1000.0 / float(fps)
    if count <= 0:
        return []
    if preset == "walk":
        weights = [1.15 if i % 2 == 0 else 0.85 for i in range(count)]
    elif preset == "attack":
        # Anticipation hold -> snappy strike -> impact hold -> follow-through/settle
        if count == 1:
            weights = [1.0]
        elif count == 2:
            weights = [0.75, 1.25]
        elif count == 3:
            weights = [1.3, 0.55, 1.15]
        else:
            weights = [1.0] * count
            weights[0] = 1.35
            weights[1] = 0.55
            weights[2] = 1.45
            for i in range(3, count):
                weights[i] = 0.85 if i < count - 1 else 1.2
    elif preset == "idle":
        weights = [1.25 if i in (0, count - 1) else 0.85 for i in range(count)]
    else:
        weights = [1.0] * count
    scale = float(count) / sum(weights)
    return [max(16, int(round(base * w * scale))) for w in weights]


def audit_sheet(arr, cols, rows, fps=8.0, drift_thresh=0.12, baseline_thresh=0.08, dup_thresh=0.96):
    h, w, _ = arr.shape
    cw, ch = w // cols, h // rows
    alpha = arr[:, :, 3]

    # Palette & soft-pixel metrics
    soft = (alpha > 0) & (alpha < 255)
    soft_count = int(soft.sum())
    if (alpha > 10).any():
        vis_rgb = arr[alpha > 10, :3]
        packed = (vis_rgb[:, 0].astype(np.int32) << 16) | (vis_rgb[:, 1].astype(np.int32) << 8) | vis_rgb[:, 2].astype(np.int32)
        unique_colors = int(np.unique(packed).size)
    else:
        unique_colors = 0

    warnings = []
    row_reports = []

    for r in range(rows):
        heights, bottoms, widths, norm_frames, bboxes = [], [], [], [], []
        for c in range(cols):
            cell = arr[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
            ys, xs = np.where(cell[:, :, 3] > 20)
            if ys.size == 0:
                heights.append(0)
                bottoms.append(None)
                widths.append(0)
                norm_frames.append(None)
                bboxes.append(None)
                continue
            heights.append(int(ys.max() - ys.min() + 1))
            bottoms.append(int(ys.max()))
            widths.append(int(xs.max() - xs.min() + 1))
            norm_frames.append(_crop_normalized_frame(cell))
            bboxes.append([int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())])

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

        dup_pairs = []
        for c1 in range(cols):
            if norm_frames[c1] is None:
                continue
            for c2 in range(c1 + 1, cols):
                if norm_frames[c2] is None:
                    continue
                sim = frame_similarity(norm_frames[c1], norm_frames[c2])
                if sim >= dup_thresh:
                    dup_pairs.append({"cols": [c1, c2], "similarity": sim})
                    msg = f"Row {r} Col {c1}&{c2}: [DUPLICATE_POSE] similarity={sim:.3f}"
                    warnings.append(msg)
                    row_warns.append(msg)

        est_px_per_sec = round(med_w * 0.32 * fps, 1)
        row_reports.append({
            "row": r,
            "median_height_px": round(med_h, 1),
            "median_baseline_y": round(med_b, 1),
            "pivot": [cw // 2, int(round(med_b))],
            "recommended_walk_speed_px_s": est_px_per_sec,
            "duplicate_pairs": dup_pairs,
            "bboxes": bboxes,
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


def export_preview_gif(arr, cols, rows, out_path, row=0, fps=8.0, timing_preset="uniform", scale=4, bg_hex="#111827"):
    """Export an animated nearest-neighbor preview GIF for one sprite row using its timing curve."""
    if not 0 <= row < rows:
        raise ValueError(f"GIF row must be between 0 and {rows - 1}")
    if scale <= 0:
        raise ValueError("GIF scale must be positive")
    h, w, _ = arr.shape
    cw, ch = w // cols, h // rows
    bg_rgb = tuple(int(v) for v in parse_hex(bg_hex))
    durations = build_frame_durations_ms(cols, fps=fps, preset=timing_preset)
    frames = []
    frame_durations = []
    for c in range(cols):
        cell = arr[row * ch:(row + 1) * ch, c * cw:(c + 1) * cw]
        if not (cell[:, :, 3] > 20).any():
            continue
        bg = Image.new("RGBA", (cw, ch), (*bg_rgb, 255))
        fg = Image.fromarray(cell, mode="RGBA")
        comp = Image.alpha_composite(bg, fg).convert("RGB")
        if scale > 1:
            comp = comp.resize((cw * scale, ch * scale), Image.Resampling.NEAREST)
        frames.append(comp)
        frame_durations.append(durations[c])
    if not frames:
        raise ValueError(f"Row {row} contains no visible frames for GIF export")
    frames[0].save(
        out_path,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=frame_durations,
        loop=0,
        disposal=2,
    )
    return len(frames)


def export_manifest(report, source_file, fps=8.0, timing_preset="uniform"):
    """Build an Aseprite-inspired animation timing & pivot manifest JSON."""
    cw, ch = report["cell_size"]
    cols, _rows = report["grid"]
    frames = []
    rows_meta = []
    for rr in report["rows"]:
        r_idx = rr["row"]
        durations = build_frame_durations_ms(cols, fps=fps, preset=timing_preset)
        pivot = rr["pivot"]
        rows_meta.append({
            "row": r_idx,
            "refH": rr["median_height_px"],
            "bottom": rr["median_baseline_y"],
            "pivot": pivot,
            "recommended_walk_speed_px_s": rr["recommended_walk_speed_px_s"],
            "durations_ms": durations,
            "duplicate_pairs": rr["duplicate_pairs"],
        })
        for c_idx in range(cols):
            bbox = rr["bboxes"][c_idx]
            if bbox is None:
                continue
            frames.append({
                "row": r_idx,
                "col": c_idx,
                "duration_ms": durations[c_idx],
                "pivot": pivot,
                "bbox": bbox,
                "sockets": {"hand": None, "weapon_tip": None, "head": None},
            })
    return {
        "file": Path(source_file).name,
        "image_size": report["image_size"],
        "cell_size": [cw, ch],
        "grid": report["grid"],
        "fps": fps,
        "timing_preset": timing_preset,
        "unique_visible_colors": report["unique_visible_colors"],
        "rows": rows_meta,
        "frames": frames,
    }


def main():
    ap = argparse.ArgumentParser(description="Pixel sprite QA, auto-align, OKLab palette lock & timing manifest tool")
    ap.add_argument("--input", required=True, help="Input RGBA sprite sheet PNG")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=4)
    ap.add_argument("--fps", type=float, default=8.0, help="Playback FPS for stride speed and frame timing")
    ap.add_argument("--quantize-colors", type=int, default=0, help="If >0, lock palette to N colors with binary alpha")
    ap.add_argument("--master-palette", default="", help="Optional .hex or .json master palette for OKLab color lock")
    ap.add_argument("--export-palette", default="", help="Optional output .hex or .json path to save master palette")
    ap.add_argument("--export-manifest", default="", help="Optional output JSON path for animation timing manifest")
    ap.add_argument("--timing-preset", choices=["uniform", "walk", "attack", "idle"], default="uniform")
    ap.add_argument("--export-gif", default="", help="Optional output animated GIF path for row loop preview")
    ap.add_argument("--gif-row", type=int, default=0, help="Row index to export when using --export-gif")
    ap.add_argument("--gif-scale", type=int, default=4, help="Nearest-neighbor upscale factor for preview GIF")
    ap.add_argument("--gif-bg", default="#111827", help="Matte hex background color for preview GIF")
    ap.add_argument("--clean-orphans", action="store_true", help="Remove isolated 1-2 px noise specks")
    ap.add_argument("--max-orphan-size", type=int, default=2, help="Max connected-component size for orphan removal")
    ap.add_argument("--auto-align", action="store_true", help="Center frames horizontally and lock foot baselines per row")
    ap.add_argument("--baseline-y", type=int, default=None, help="Optional fixed foot baseline Y inside each cell")
    ap.add_argument("--dup-thresh", type=float, default=0.96, help="Similarity threshold for [DUPLICATE_POSE] warnings")
    ap.add_argument("--swap-signals", default="", help="Optional JSON file with [{'from':'#RRGGBB','to':'#RRGGBB','tol':36}]")
    ap.add_argument("--output", default="", help="Optional output PNG path after processing")
    ap.add_argument("--json", action="store_true", help="Print JSON report")
    args = ap.parse_args()

    if args.cols <= 0 or args.rows <= 0:
        ap.error("Grid columns and rows must be positive")
    if args.fps <= 0:
        ap.error("FPS must be positive")

    try:
        with Image.open(args.input) as source:
            if source.width % args.cols or source.height % args.rows:
                ap.error(f"{source.width}x{source.height} sheet is not divisible by {args.cols}x{args.rows}")
            img = source.convert("RGBA")
    except OSError as exc:
        ap.error(f"{args.input}: {exc}")

    arr = np.array(img)
    swapped_px = 0
    orphans_removed = 0
    aligned_frames = 0

    if args.swap_signals:
        with open(args.swap_signals, "r", encoding="utf-8") as f:
            swaps = json.load(f)
        arr, swapped_px = swap_signal_colors(arr, swaps)
        img = Image.fromarray(arr, mode="RGBA")

    if args.clean_orphans:
        arr, orphans_removed = remove_orphan_pixels(arr, max_component_size=args.max_orphan_size)
        img = Image.fromarray(arr, mode="RGBA")

    if args.auto_align:
        arr, aligned_frames = auto_align_sheet(arr, args.cols, args.rows, baseline_y=args.baseline_y)
        img = Image.fromarray(arr, mode="RGBA")

    if args.master_palette:
        try:
            palette_rgb = load_palette(args.master_palette)
        except (OSError, ValueError) as exc:
            ap.error(f"master palette: {exc}")
        img = map_to_palette_oklab(img, palette_rgb)
        arr = np.array(img)
    elif args.quantize_colors and args.quantize_colors > 0:
        img = quantize_binary_alpha(img, n_colors=args.quantize_colors)
        arr = np.array(img)

    if args.export_palette:
        n_pal = args.quantize_colors if args.quantize_colors > 0 else 48
        try:
            save_palette(arr, args.export_palette, n_colors=n_pal)
        except (OSError, ValueError) as exc:
            ap.error(f"export palette: {exc}")

    if args.output:
        img.save(args.output)

    report = audit_sheet(arr, args.cols, args.rows, fps=args.fps, dup_thresh=args.dup_thresh)
    if args.swap_signals:
        report["signal_pixels_swapped"] = swapped_px
    if args.clean_orphans:
        report["orphans_removed"] = orphans_removed
    if args.auto_align:
        report["aligned_frames"] = aligned_frames
    if args.export_palette:
        report["palette_written"] = args.export_palette
    if args.output:
        report["output_written"] = args.output
    if args.export_manifest:
        manifest = export_manifest(report, args.output or args.input, fps=args.fps, timing_preset=args.timing_preset)
        Path(args.export_manifest).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        report["manifest_written"] = args.export_manifest
    if args.export_gif:
        try:
            gif_frames = export_preview_gif(
                arr, args.cols, args.rows, args.export_gif,
                row=args.gif_row, fps=args.fps, timing_preset=args.timing_preset,
                scale=args.gif_scale, bg_hex=args.gif_bg,
            )
        except (OSError, ValueError) as exc:
            ap.error(f"export gif: {exc}")
        report["gif_written"] = args.export_gif
        report["gif_frames"] = gif_frames

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"PIXEL FORGE QA: {args.input} ({report['image_size'][0]}x{report['image_size'][1]}, grid {args.cols}x{args.rows})")
        print(f"  Palette: {report['unique_visible_colors']} unique colors | Soft alpha fringe pixels: {report['soft_fringe_pixels']}")
        if args.clean_orphans:
            print(f"  Orphans removed: {orphans_removed}")
        if args.auto_align:
            print(f"  Frames auto-aligned: {aligned_frames}")
        for rr in report["rows"]:
            dup_note = f", dup_pairs={len(rr['duplicate_pairs'])}" if rr["duplicate_pairs"] else ""
            print(f"  Row {rr['row']}: median_h={rr['median_height_px']}px, foot_y={rr['median_baseline_y']}px, est_stride_speed={rr['recommended_walk_speed_px_s']} px/s{dup_note}")
        if report["warnings"]:
            print(f"  WARNINGS ({len(report['warnings'])}):")
            for w in report["warnings"]:
                print(f"    - {w}")
        else:
            print("  STATUS: CLEAN (0 scale-drift / baseline / duplicate warnings)")


if __name__ == "__main__":
    main()
