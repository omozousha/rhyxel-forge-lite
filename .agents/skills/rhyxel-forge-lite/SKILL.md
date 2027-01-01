---
name: rhyxel-forge-lite
description: Create, revise, render and audit vertical 9:16 isometric pixel-art anime story shorts. Use for episode continuity, sprite sheets, HTML animation, collision checks, scene previews, synchronized SFX and MP4 delivery.
---
# Rhyxel Forge Lite v4.14

Series-agnostic production engine and **bundled runtime/QA toolkit** for vertical `9:16` (`1080x1920`, `30 fps`) isometric 2:1 pixel-art anime story Shorts. Works for **any** series configured via `series_config.json` + `series_state.json` + `episode_manifest.json` + `bg_zones_<id>.json`.

## Production workflow

Read the linked reference at each applicable step. Use the skill directory for script paths and the episode directory for project inputs. See [setup](references/setup.md) for dependencies and installation. Verify Python, Pillow, NumPy, Node 22+, Chrome, FFmpeg and FFprobe before rendering.

1. Read the canonical script, series config and state. Follow [character and continuity rules](references/characters.md) for mother images, palette, motion and scale. Never improvise a remake from metadata.
2. Start with the JSON files under `templates/`. Replace placeholders. Set positive `duration_s` and unique scene IDs (letters, digits, underscores, hyphens). For multiple scenes specify contiguous `start_s` and exclusive `end_s` from zero through duration, each at least one frame long. Single scenes default to the full episode. Use 30 fps.
3. Follow [spatial staging](references/staging.md) and [effects](references/effects.md). Start from `templates/scene_base.template.html`. Map each scene's `bg_zones` to a supplied zone filename. For multiple zones use distinct filenames and named HTML paths. Declare all walking routes in their zone files or pass `--routes` JSON with a `scene_id` on each route. Inline literal followRoute arrays are ambiguous across backgrounds. Verify named paths match declared coordinates manually.
4. Run snap and inspect **every** strip using the [preview checklist](references/preview.md). Set optional scene `preview_crop` to [left, top, right, bottom] in canvas pixels for a 540x360 detail at mid-action. Default is the center. Capture extra motion samples with `--times` as needed.
5. Only after visual inspection, add each accepted ID to the `reviewed` list in `build/previews/review.json`. Preserve generated hashes. Snap resets approvals. Repeat after any edits, including external assets and linked scripts whose contents are not tracked. Never infer visual approval from file existence.
6. Prepare the master using [audio and SFX](references/audio.md). Supply raw audio with `--loudnorm` or an already normalized master without that flag. Duration must match within one frame.
7. Run full with the same inputs. Verify MP4 audit and contact sheet, then update `series_state.json` manually. Use manifest `freeze_min_s` (default 0.45 seconds) for freeze detection. Register intentional impact freezes in `deliberate_impact_freezes`.

## Commands

Run from the episode directory with script paths adjusted to the installed skill. Use a dedicated build folder. The renderer replaces its frames and snaps directories.

```bash
# Step 0 (for new sprite sheets): Palette/soft-pixel/scale-drift/stride check + FG-only lock
python scripts/pixel_forge_qa.py --input hero_walk_6f.png --cols 3 --rows 2 --fps 8.0 --quantize-colors 48 --output hero_walk_6f_locked48.png

# Step 1: Audit + 9-frame visual causality snapshot
python scripts/render_pipeline.py --mode snap --series series_config.json --manifest episode_manifest.json --asset-root . --zones bg_zones.template.json --html scene.html --out-dir build --times "0.8,4,12,18,26,36,45,52,58"
# Inspect build/previews/scene_*.jpg and record approvals before proceeding.
python scripts/render_pipeline.py --mode full --loudnorm --series series_config.json --manifest episode_manifest.json --asset-root . --zones bg_zones.template.json --html scene.html --out-dir build --audio master_raw.wav --mp4 out.mp4 --sheet audit_sheet.jpg
```

### 10. Packaging & Safe Zones
- **Safe Zones**: Top `>= 120 px`, Bottom `>= 240 px`, Right `>= 140 px`, Left `>= 48 px`.
- **Voice Bible Lock**: Keep exact `voice` and `style` strings per character inside `series_config.json`.
- **End Card**: Semi-transparent overlay (`rgba(4,6,12,0.62)`) over the live cliffhanger frame.

## Verify the installation

From the skill directory run `python -B -m unittest discover -s tests` and `python -B tests/smoke.py`. The smoke test uses temporary synthetic scenes and audio and simulates approvals only for that fixture.
