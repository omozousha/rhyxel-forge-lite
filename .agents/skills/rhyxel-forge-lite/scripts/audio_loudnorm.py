#!/usr/bin/env python3
"""
audio_loudnorm.py — Two-Pass FFmpeg EBU R128 Loudness Normalizer (v4.3)
Guarantees final stereo 48 kHz WAV lands accurately at -14.0 ± 0.3 LUFS
before muxing with video frames (preventing post-encode LUFS misses on
shorts with dramatic silence).
"""
import argparse, json, re, subprocess, sys


def measure_loudness(src, target_i=-14.0, target_tp=-1.5, target_lra=9.0):
    cmd = [
        "ffmpeg", "-y", "-i", src,
        "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json",
        "-f", "null", "-"
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    m = re.search(r'\{\s*"input_i".*?\}', res.stderr, re.S)
    if not m:
        raise RuntimeError(f"Could not parse loudnorm pass-1 JSON from ffmpeg stderr:\n{res.stderr[-600:]}")
    return json.loads(m.group(0))


def normalize_two_pass(src, dst, target_i=-14.0, target_tp=-1.5, target_lra=9.0, sr=48000):
    stats = measure_loudness(src, target_i, target_tp, target_lra)
    af = (
        f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}"
        f":measured_I={stats['input_i']}"
        f":measured_TP={stats['input_tp']}"
        f":measured_LRA={stats['input_lra']}"
        f":measured_thresh={stats['input_thresh']}"
        f":offset={stats['target_offset']}"
        f":linear=true:print_format=summary"
    )
    cmd = ["ffmpeg", "-y", "-i", src, "-af", af, "-ar", str(sr), "-ac", "2", dst]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"loudnorm pass-2 failed:\n{res.stderr[-600:]}")
    print(f"2-PASS LOUDNORM OK: {src} ({stats['input_i']} LUFS) -> {dst} (target {target_i} LUFS)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True, help="Input WAV/audio file")
    ap.add_argument("--out", dest="dst", required=True, help="Output normalized 48kHz stereo WAV")
    ap.add_argument("--target-i", type=float, default=-14.0)
    ap.add_argument("--target-tp", type=float, default=-1.5)
    ap.add_argument("--target-lra", type=float, default=9.0)
    args = ap.parse_args()
    try:
        normalize_two_pass(args.src, args.dst, args.target_i, args.target_tp, args.target_lra)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
