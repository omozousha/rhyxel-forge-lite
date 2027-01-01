#!/usr/bin/env python3
"""
post_render_audit.py — Automated Post-Encode MP4 QA Audit for rhyxel-forge-lite.
Verifies video/audio stream specs, integrated loudness (-14 LUFS +/- 1.0),
unintentional black frames, unintentional frozen frames (excluding registered
deliberate_impact_freezes intervals), and generates a 3x3 contact sheet from the final MP4.
"""
import argparse, json, os, re, subprocess, sys


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')


def duration_error(actual, expected, label):
    if not abs(actual - expected) <= 1 / 30 + 1e-6:
        return f"[{label}] duration {actual:.6f}s, expected {expected:.6f}s (+/- one frame)"


def check_streams(mp4_path, expected=None):
    errors = []
    res = run([
        'ffprobe', '-v', 'error', '-show_entries',
        'stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels,duration',
        '-show_entries', 'format=duration',
        '-of', 'json', mp4_path
    ])
    if res.returncode != 0:
        return [f"[FFPROBE] Failed to read {mp4_path}: {res.stderr.strip()}"], 0.0
    data = json.loads(res.stdout)
    duration = float(data.get('format', {}).get('duration', 0.0))
    v = next((s for s in data.get('streams', []) if s.get('codec_type') == 'video'), None)
    a = next((s for s in data.get('streams', []) if s.get('codec_type') == 'audio'), None)

    if not v:
        errors.append("[VIDEO] Missing video stream")
    else:
        if v.get('width') != 1080 or v.get('height') != 1920:
            errors.append(f"[VIDEO] Wrong resolution {v.get('width')}x{v.get('height')} (expected 1080x1920)")
        if v.get('codec_name') != 'h264':
            errors.append(f"[VIDEO] Wrong codec {v.get('codec_name')} (expected h264)")
        fr = v.get('r_frame_rate', '0/1')
        num, den = (fr.split('/') + ['1'])[:2]
        fps = float(num) / max(1.0, float(den))
        if abs(fps - 30.0) > 0.2:
            errors.append(f"[VIDEO] Wrong FPS {fps:.2f} (expected 30.0)")

    if not a:
        errors.append("[AUDIO] Missing audio stream")
    else:
        if a.get('codec_name') != 'aac':
            errors.append(f"[AUDIO] Wrong codec {a.get('codec_name')} (expected aac)")
        if str(a.get('sample_rate')) != '48000':
            errors.append(f"[AUDIO] Wrong sample rate {a.get('sample_rate')} Hz (expected 48000)")
    if expected is not None:
        for label, seconds in [('MP4', duration), ('VIDEO', (v or {}).get('duration', 0)), ('AUDIO', (a or {}).get('duration', 0))]:
            error = duration_error(float(seconds), expected, label)
            if error:
                errors.append(error)
    return errors, duration


def check_loudness(mp4_path, target=-14.0, tol=1.0):
    res = run([
        'ffmpeg', '-i', mp4_path, '-af', 'ebur128=framelog=verbose',
        '-f', 'null', '-'
    ])
    if res.returncode:
        return [f"[FFMPEG] {res.stderr[-500:]}"], None
    m = re.findall(r'I:\s*(-?\d+(?:\.\d+)?)\s*LUFS', res.stderr)
    if not m:
        return ["[AUDIO] Could not parse integrated LUFS from ebur128"], None
    lufs = float(m[-1])
    if abs(lufs - target) > tol:
        return [f"[AUDIO] Loudness {lufs:.1f} LUFS out of range ({target:.1f} ± {tol:.1f} LUFS)"], lufs
    return [], lufs


def check_black_frames(mp4_path, min_dur=0.25):
    res = run([
        'ffmpeg', '-i', mp4_path, '-vf', f'blackdetect=d={min_dur}:pix_th=0.05',
        '-an', '-f', 'null', '-'
    ])
    if res.returncode:
        return [f"[FFMPEG] {res.stderr[-500:]}"]
    hits = re.findall(r'black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)', res.stderr)
    errors = []
    for s, e, d in hits:
        errors.append(f"[BLACKFRAME] Black segment {float(s):.2f}s–{float(e):.2f}s ({float(d):.2f}s)")
    return errors


def _overlaps_allowed(start, end, allowed_ranges, margin=0.15):
    for a, b in allowed_ranges:
        if start >= (a - margin) and end <= (b + margin):
            return True
    return False


def check_freeze_frames(mp4_path, allowed_freezes=None, min_dur=0.45, duration=None):
    allowed_freezes = allowed_freezes or []
    res = run([
        'ffmpeg', '-i', mp4_path, '-vf', f'freezedetect=n=-60dB:d={min_dur}',
        '-an', '-f', 'null', '-'
    ])
    if res.returncode:
        return [f"[FFMPEG] {res.stderr[-500:]}"], []
    starts = [float(x) for x in re.findall(r'lavfi\.freezedetect\.freeze_start:\s*([\d.]+)', res.stderr)]
    ends = [float(x) for x in re.findall(r'lavfi\.freezedetect\.freeze_end:\s*([\d.]+)', res.stderr)]
    errors = []
    warnings = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else (duration if duration is not None else float("inf"))
        if _overlaps_allowed(s, e, allowed_freezes):
            warnings.append(f"[IMPACT_FREEZE_OK] Deliberate anime freeze {s:.2f}s–{e:.2f}s allowed")
        else:
            errors.append(f"[FREEZE] Unintended frozen video segment {s:.2f}s–{e:.2f}s ({e-s:.2f}s)")
    return errors, warnings


def generate_contact_sheet(mp4_path, duration, out_path):
    if duration <= 0:
        return False
    fps_val = 9.0 / duration
    res = run([
        'ffmpeg', '-y', '-i', mp4_path,
        '-vf', f'fps={fps_val:.6f},scale=360:-1,tile=3x3',
        '-frames:v', '1', out_path
    ])
    return res.returncode == 0 and os.path.exists(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mp4', required=True, help='Path to final rendered MP4')
    ap.add_argument('--manifest', default='', help='Optional episode manifest JSON containing deliberate_impact_freezes')
    ap.add_argument('--sheet', default='', help='Output path for 3x3 contact sheet JPG')
    ap.add_argument('--lufs-target', type=float, default=-14.0)
    ap.add_argument('--lufs-tol', type=float, default=1.0)
    ap.add_argument('--freeze-min-dur', type=float, default=None)
    ap.add_argument('--lenient-freeze', action='store_true', help='Downgrade unintended freezes to warnings instead of failing')
    args = ap.parse_args()

    allowed_freezes = []
    mdata = {}
    if args.manifest:
        mdata = json.load(open(args.manifest, encoding='utf-8'))
        allowed_freezes = mdata.get('deliberate_impact_freezes', [])

    errors = []
    warnings = []

    stream_errs, duration = check_streams(args.mp4, mdata['duration_s'] if args.manifest else None)
    errors.extend(stream_errs)

    lufs_errs, lufs = check_loudness(args.mp4, target=args.lufs_target, tol=args.lufs_tol)
    errors.extend(lufs_errs)

    errors.extend(check_black_frames(args.mp4))

    freeze_errs, freeze_warns = check_freeze_frames(args.mp4, allowed_freezes=allowed_freezes, min_dur=args.freeze_min_dur if args.freeze_min_dur is not None else mdata.get('freeze_min_s', 0.45), duration=duration)
    warnings.extend(freeze_warns)
    if args.lenient_freeze:
        warnings.extend(freeze_errs)
    else:
        errors.extend(freeze_errs)

    sheet_out = args.sheet or os.path.splitext(args.mp4)[0] + '_sheet.jpg'
    sheet_ok = generate_contact_sheet(args.mp4, duration, sheet_out)

    if not sheet_ok:
        errors.append("[SHEET] Contact sheet generation failed")
    print(f"AUDIT SUMMARY: {os.path.basename(args.mp4)} | duration={duration:.2f}s | LUFS={lufs if lufs is not None else 'N/A'} | sheet={'OK' if sheet_ok else 'FAILED'} ({sheet_out})")
    for w in warnings:
        print("  WARN:", w)
    if errors:
        print(f"POST-RENDER AUDIT FAILED ({len(errors)} issue(s)):")
        for e in errors:
            print("  ERROR:", e)
        sys.exit(1)
    print("POST-RENDER AUDIT PASSED.")


if __name__ == '__main__':
    main()
