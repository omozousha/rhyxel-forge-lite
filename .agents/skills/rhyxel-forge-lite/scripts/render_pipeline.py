#!/usr/bin/env python3
"""
render_pipeline.py — One-Command Orchestrator for rhyxel-forge-lite (v4.14)
Runs:
  1. sprite_audit.py (script lock, action coverage, alpha & border-bleed check)
  2. validate_scene.py --strict-props (bounds, shot_type-aware prop ratios, impact freezes)
  3. --mode snap: captures 3x3 snaps_sheet.jpg and stops for visual causality review
  4. --mode full: full frame render -> optional 2-pass loudnorm -> ffmpeg H.264 High@4.1 mux -> post_render_audit.py
"""
import json, tempfile
from scene_review import review, route_groups, timeline
from post_render_audit import duration_error
import argparse, glob, os, subprocess, sys
from pathlib import Path


def run(cmd, cwd=None):
    print(f"\n>>> {' '.join(str(c) for c in cmd)}")
    res = subprocess.run(cmd, cwd=cwd)
    if res.returncode != 0:
        print(f"PIPELINE STOPPED (exit {res.returncode})")
        sys.exit(res.returncode)


def stitch_sheet(snaps_dir, out_path, offset=0):
    from PIL import Image, ImageDraw
    snaps = sorted(glob.glob(os.path.join(snaps_dir, "snap_*.jpg")))
    snaps = snaps[offset:]
    if not snaps:
        print(f"WARN: No snaps found in {snaps_dir}")
        return
    w, h = 360, 640
    sheet = Image.new("RGB", (w * 3, h * 3), (10, 12, 18))
    draw = ImageDraw.Draw(sheet)
    for i, p in enumerate(snaps[:9]):
        im = Image.open(p).convert("RGB").resize((w, h), Image.LANCZOS)
        x, y = (i % 3) * w, (i // 3) * h
        sheet.paste(im, (x, y))
        draw.rectangle([x, y, x + 230, y + 26], fill=(0, 0, 0))
        draw.text((x + 8, y + 6), os.path.basename(p), fill=(255, 220, 90))
    sheet.save(out_path, quality=92)
    print(f"Saved contact sheet -> {out_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["audit", "snap", "full"], default="audit")
    ap.add_argument("--series", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--asset-root", default=".")
    ap.add_argument("--zones", nargs="+", required=True, help="One or more bg_zones_*.json files")
    ap.add_argument("--routes", default="", help="Optional JSON file of [{id,points,allowZoneId?}] walking routes to sweep")
    ap.add_argument("--html", required=True)
    ap.add_argument("--out-dir", required=True, help="Build dir for frames/snaps")
    ap.add_argument("--renderer", default="render_frames.mjs")
    ap.add_argument("--times", default="")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--dur", type=float, default=None)
    ap.add_argument("--audio", default="", help="Master WAV audio file")
    ap.add_argument("--loudnorm", action="store_true", help="Run 2-pass loudnorm before mux")
    ap.add_argument("--mp4", default="", help="Output MP4 path (required for --mode full)")
    ap.add_argument("--sheet", default="", help="Audit contact sheet output path")
    ap.add_argument("--strict-props", action="store_true", default=True)
    args = ap.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    args.scenes = manifest["scenes"]
    times = timeline(manifest)
    if args.fps != 30 or args.dur not in (None, manifest["duration_s"]):
        ap.error("Use 30 fps and match manifest duration_s")
    args.dur = manifest["duration_s"]
    here = Path(__file__).resolve().parent
    py = sys.executable
    # Resolve renderer relative to cwd first, then to the skill's scripts dir
    renderer = args.renderer
    if not os.path.exists(renderer):
        renderer = str(here / args.renderer)

    # Gate 1: Sprite & Continuity Audit (includes alpha + border-bleed check)
    run([
        py, str(here / "sprite_audit.py"),
        "--series", args.series,
        "--manifest", args.manifest,
        "--asset-root", args.asset_root,
    ])

    # Gate 2: Spatial, Motion & Prop-Scale Validation
    groups = route_groups(args, args.scenes)
    with tempfile.TemporaryDirectory() as tmp:
        for z, routes in groups.items():
            cmd = [py, str(here / "validate_scene.py"), "--zones", z,
                   "--html", args.html, "--manifest", args.manifest, "--strict-props"]
            if len(groups) > 1:
                cmd.append("--motion-only-html")
                if routes:
                    file = Path(tmp) / "routes.json"
                    file.write_text(json.dumps(routes), encoding="utf-8")
                    cmd += ["--routes", str(file)]
            elif args.routes:
                cmd += ["--routes", args.routes]
            run(cmd)

    if args.mode == "audit":
        print("\nALL PRE-RENDER AUDITS PASSED.")
        return

    os.makedirs(args.out_dir, exist_ok=True)
    if args.mode == "snap":
        samples = [str(t) for triple in times.values() for t in triple]
        offset = len(samples) if args.times else 0
        if args.times:
            samples.append(args.times)
        run(["node", renderer, "--html", args.html, "--out", args.out_dir, "--snap", "--times", ",".join(samples)])
        review(args, times, create=True)
        stitch_sheet(os.path.join(args.out_dir, "snaps"), os.path.join(args.out_dir, "snaps_sheet.jpg"), offset)
        print("\nSNAP COMPLETE — inspect snaps_sheet.jpg before running --mode full.")
        return

    # Mode full
    if not args.mp4 or not args.audio:
        print("ERROR: --mp4 and --audio are required for --mode full", file=sys.stderr)
        sys.exit(1)

    review(args, times)
    audio_in = args.audio
    if args.loudnorm:
        norm_wav = os.path.join(args.out_dir, "_audio_loudnorm_2pass.wav")
        run([py, str(here / "audio_loudnorm.py"), "--in", args.audio, "--out", norm_wav])
        audio_in = norm_wav

    seconds = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
        "stream=duration", "-of", "csv=p=0", audio_in], text=True).strip()
    if not seconds or seconds == "N/A":
        ap.error("Cannot determine audio stream duration")
    error = duration_error(float(seconds), args.dur, "MASTER")
    if error:
        ap.error(error)

    run(["node", renderer, "--html", args.html, "--out", args.out_dir, "--fps", str(args.fps), "--dur", str(args.dur)])

    frame_pat = os.path.join(args.out_dir, "frames", "f_%05d.jpg")
    run([
        "ffmpeg", "-y",
        "-framerate", str(args.fps), "-start_number", "0", "-i", frame_pat,
        "-i", audio_in,
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
        "-crf", "23", "-maxrate", "8000k", "-bufsize", "16000k", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        args.mp4,
    ])

    audit_cmd = [py, str(here / "post_render_audit.py"), "--mp4", args.mp4, "--manifest", args.manifest]
    if args.sheet:
        audit_cmd += ["--sheet", args.sheet]
    run(audit_cmd)
    print(f"\nFULL PIPELINE COMPLETE -> {args.mp4}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, FileNotFoundError) as exc:
        sys.exit(f"PIPELINE STOPPED: {exc}")
