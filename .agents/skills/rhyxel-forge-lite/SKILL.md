---
name: rhyxel-forge-lite
description: Use for vertical pixel-art anime shorts, from sprite QA and HTML scene previews to audio mixing and MP4 export.
metadata:
  author: omozousha
  tags: "pixel-art, animation, video, ffmpeg"
  version: "4.16.0"
---
# Rhyxel Forge Lite v4.16.0

## Purpose

Create and audit 2:1 isometric pixel-art anime shorts. Deliver a vertical 1080x1920 MP4 at 30 fps with stereo audio and a contact sheet.

## Prerequisites

From the skill directory, install Pillow and NumPy with `python -m pip install -r requirements.txt`. Verify Python 3.9+, Node.js 22+, Chrome or Chromium, FFmpeg and FFprobe. See [setup](references/setup.md) for installation and browser discovery.

## Instructions

Keep episode inputs separate from the installed skill. Create the series config, continuity ledger, manifest and zone files from the bundled templates. Use only trusted scene HTML and scripts because the renderer runs local JavaScript with file access.

1. Read the canonical script, series config and state. Follow [character and continuity rules](references/characters.md) for mother images, palette, motion and scale. Never improvise a remake from metadata.
2. Start with the JSON files under `templates/`. Replace placeholders. Set positive `duration_s` and unique scene IDs (letters, digits, underscores, hyphens). For multiple scenes specify contiguous `start_s` and exclusive `end_s` from zero through duration, each at least one frame long. Single scenes default to the full episode. Use 30 fps.
3. Follow [spatial staging](references/staging.md) and [effects](references/effects.md). Start from `templates/scene_base.template.html`. Map each scene's `bg_zones` to a supplied zone filename. For multiple zones use distinct filenames and named HTML paths. Declare all walking routes in their zone files or pass `--routes` JSON with a `scene_id` on each route. Inline literal followRoute arrays are ambiguous across backgrounds. Verify named paths match declared coordinates manually.
4. Run snap and inspect **every** strip using the [preview checklist](references/preview.md). Set optional scene `preview_crop` to [left, top, right, bottom] in canvas pixels for a 540x360 detail at mid-action. Default is the center. Capture extra motion samples with `--times` as needed.
5. Only after visual inspection, add each accepted ID to the `reviewed` list in `build/previews/review.json`. Preserve generated hashes. Snap resets approvals. Repeat after any edits, including external assets and linked scripts whose contents are not tracked. Never infer visual approval from file existence.
6. Prepare the master using [audio and SFX](references/audio.md). Supply raw audio with `--loudnorm` or an already normalized master without that flag. Duration must match within one frame.
7. Run full with the same inputs. Verify MP4 audit and contact sheet, then update `series_state.json` manually. Use manifest `freeze_min_s` (default 0.45 seconds) for freeze detection. Register intentional impact freezes in `deliberate_impact_freezes`.

## Examples

Run from the episode directory. Replace `scripts/` with the installed script directory. These examples use a 60-second episode and one zone file. Use a dedicated build folder. The renderer replaces its frames and snaps directories.

```bash
# Step 0 (for new sprite sheets): Palette/soft-pixel/scale-drift/stride check + FG-only lock
python scripts/pixel_forge_qa.py --input hero_walk_6f.png --cols 3 --rows 2 --fps 8.0 --quantize-colors 48 --output hero_walk_6f_locked48.png

# Step 1: Audit + 9-frame visual causality snapshot
python scripts/render_pipeline.py --mode snap --series series_config.json --manifest episode_manifest.json --asset-root . --zones bg_zones.template.json --html scene.html --out-dir build --times "0.8,4,12,18,26,36,45,52,58"
# Inspect build/previews/scene_*.jpg and record approvals before proceeding.
python scripts/render_pipeline.py --mode full --loudnorm --series series_config.json --manifest episode_manifest.json --asset-root . --zones bg_zones.template.json --html scene.html --out-dir build --audio master_raw.wav --mp4 out.mp4 --sheet audit_sheet.jpg
```

## Packaging and safe zones
- **Safe Zones**: Top `>= 120 px`, Bottom `>= 240 px`, Right `>= 140 px`, Left `>= 48 px`.
- **Voice Bible Lock**: Keep exact `voice` and `style` strings per character inside `series_config.json`.
- **End Card**: Semi-transparent overlay (`rgba(4,6,12,0.62)`) over the live cliffhanger frame.

## Verify the installation

From the skill directory run `python -B -m unittest discover -s tests` and `python -B tests/smoke.py`. The smoke test uses temporary synthetic scenes and audio and simulates approvals only for that fixture.

## Scripts

| Script | Purpose |
| --- | --- |
| scripts/render_pipeline.py | Run audit, preview or full production from the manifest. |
| scripts/sprite_audit.py | Check continuity, coverage, grids, alpha and emit iso-8/action jobs. |
| scripts/pixel_forge_qa.py | Measure drift and stride, then quantize foreground colors. |
| scripts/sprite_metrics.py | Measure opaque height and foot baselines for HTML sprites. |
| scripts/debug_zones_overlay.py | Draw collider boundaries over a background for review. |
| scripts/spatial_nav.js | Import navigation helpers to route actors around obstacles. |
| scripts/pixel_vfx.js | Add zero-dither pixel VFX, directional rim-light and pixel buffers. |
| scripts/validate_scene.py | Check route sweeps, prop scale, motion and freezes. |
| scripts/scene_review.py | Group routes and track preview approvals for the pipeline. |
| scripts/render_frames.mjs | Capture timed JPEG frames from a Chromium scene. |
| scripts/audio_loudnorm.py | Normalize a stereo master in two passes. |
| scripts/post_render_audit.py | Inspect stream formats, duration, loudness, freezes and black frames. |

## Limitations

The pipeline expects 30 fps. Approval hashes exclude external artwork and linked scripts. Regenerate previews when those files change. Visual storytelling, sprite facing and continuity still require inspection.

## Error handling and validation

Stop on a failed audit. Fix the input, repeat the affected checks and review fresh previews before rendering. Do not deliver a failed encode.

## Troubleshooting

| Error | Cause | Solution |
| --- | --- | --- |
| Sheet is not divisible by the grid | Incorrect frame count or padding | Verify sheet dimensions and set positive row and column counts that divide them exactly. |
| ROUTE_COLLISION | Path intersects a collider | Inspect the zone overlay and reroute the actor. |
| Missing review | A scene lacks approval or inputs changed | Run snap, inspect the new strips and record accepted IDs. |
| MASTER duration | Audio and manifest differ by more than one frame | Align the master to the episode timeline and rerun the audit. |
