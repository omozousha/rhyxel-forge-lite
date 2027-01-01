# Rhyxel Forge Lite

An agent skill for producing vertical pixel-art anime shorts. Build scenes in
HTML, check sprite placement and movement, review scene previews, then export
1080 × 1920 video at 30 fps with normalized stereo audio.

**Current version:** `v4.16.0` · **SkillEvaluator Quality:** `96.5/100 (Grade A)` · **Tests:** `24/24 passed`

## Features

- **Sprite QA & Compiler (`pixel_forge_qa.py`, `sprite_metrics.py`, `sprite_audit.py`):**
  - Clean orphan noise pixels, auto-align frames to locked foot baselines, and detect `[DUPLICATE_POSE]` rows.
  - Foreground-only palette quantization with binary alpha (0 soft fringe pixels).
  - Shared master palette export/lock across sheets using perceptual **OKLab** color matching.
  - Exact opaque-height scaling, foot-pivot measurement, stride-speed estimation, and signal-color swapping.
  - Export animation timing manifests (`uniform`, `walk`, `attack`, `idle`) and nearest-neighbor row preview GIFs.
- **Modern Pixel Rendering & VFX (`pixel_vfx.js`, `scene_base.template.html`):**
  - Logical low-res pixel buffer (`360×640`, `480×854`, `540×960`) blitted crisp to `1080×1920`.
  - Directional pixel rim-light and hit-flash silhouettes without blurry `shadowBlur`.
  - Variable-duration playback (`getAnimFrame`), breathing/landing squash-and-stretch, and velocity-driven cape sway.
  - Wet-floor reflections, dash afterimages, zero-dither slash arcs, shock rings, deterministic particles, and chromatic impact punch.
- **Style Presets & Continuity (`templates/`):**
  - Ready-to-use art-direction baselines: `hd2d_cinematic`, `indie_action_sakuga`, and `cozy_modern_jrpg`.
  - Mother-image reference packs, series config, world-state ledger (`series_state.json`), and safe-zone subtitle wrapping.
- **Spatial Staging & Collision (`spatial_nav.js`, `debug_zones_overlay.py`, `validate_scene.py`):**
  - A* pathfinding around room obstacles, multi-background route-sweep validation, and foreground furniture occlusion.
  - Visual collider overlay generation and perspective-aware prop scale checks.
- **Preview Gate, Audio & MP4 Export (`render_pipeline.py`, `scene_review.py`, `audio_loudnorm.py`, `post_render_audit.py`):**
  - Automated Chromium frame capture at 30 fps with mandatory per-scene preview review before full render.
  - Two-pass stereo loudness normalization (`−14 LUFS`, 48 kHz AAC) and timeline duration validation.
  - Post-render audit for stream formats, loudness, black frames, and freeze detection with deliberate impact-freeze support.

## What's New in v4.16.0

- **8-direction isometric turnaround (`sprite_audit.py`):** emit `4×2` full 8-way (`S, SW, W, NW, N, NE, E, SE`) or compact `5×1` mirror (`--mirror-5`) prompts with `--turnaround-8`.
- **Automatic missing-action job queue (`--emit-jobs`, `--require-actions`):** detects missing scene actions (e.g. `jump`, `fly`, `dash`, `attack`, `cast`, `magic`, `hurt`, `lift`, or custom actions) and writes structured `mother_ref`-locked prompts plus ready-to-run `pixel_forge_qa.py` commands.
- **Runtime 8-direction facing (`getDirection8`):** added to `scripts/pixel_vfx.js` and `templates/scene_base.template.html` with full 8-way and `5mirror` modes.

## What's New in v4.15.0

- **Sprite compiler (`pixel_forge_qa.py`):** orphan pixel cleanup (`--clean-orphans`), row-locked frame auto-alignment (`--auto-align`), duplicate pose detection (`[DUPLICATE_POSE]`), shared master palette lock with perceptual **OKLab** matching (`--export-palette`, `--master-palette`), animation timing manifest export (`--export-manifest`, `--timing-preset`), and animated row preview GIF export (`--export-gif`).
- **Modern pixel rendering & VFX (`pixel_vfx.js` & `scene_base.template.html`):** logical pixel buffer (`createPixelBuffer`), crisp directional pixel rim-light and hit-flash silhouettes (no `shadowBlur`), variable-duration playback (`getAnimFrame`), wet-floor reflections, afterimages, zero-dither slash arcs, shock rings, deterministic particles, chromatic punch, breathing squash, and cape sway.
- **Style presets (`templates/style_presets.json`):** ready-to-use baselines for `hd2d_cinematic`, `indie_action_sakuga`, and `cozy_modern_jrpg`.

## Showcase — v4.16.0 Test Results

### 8-Direction Isometric Turnaround (Auto-Queue + QA Lock)

Generated from `sprite_audit.py --turnaround-8 --emit-jobs sprite_jobs.json`, chroma-keyed to true RGBA transparency, and finished with `pixel_forge_qa.py --clean-orphans --auto-align --quantize-colors 48`:

<p>
  <img src="examples/v416-showcase/aru_iso8_locked.png" width="520" alt="Aru 8-direction isometric turnaround sprite sheet (S, SW, W, NW / N, NE, E, SE)">
  <img src="examples/v416-showcase/aru_turntable_8dir.gif" width="180" alt="Aru rotating smoothly through all 8 isometric angles">
</p>

| Check | Result |
|---|---|
| Grid & size | `4×2` (`1344 × 756`, cells `336 × 378`) |
| Palette lock | `48` unique colors, `0` soft alpha fringe pixels |
| Alignment | Row 0 & Row 1 locked to `median_h = 315.0 px`, `foot_y = 351.0 px` |
| QA status | **CLEAN** (`0` scale-drift / baseline / duplicate warnings) |

### Enchanted Forest Demo (Pixel VFX & Interactive Boulder)

6-second `1080 × 1920` @ `30 fps` scene rendered through a unified `540 × 960` logical pixel buffer with directional pixel rim-light, wet-pond reflection, cape sway, dash afterimages, zero-dither slash arc, hit-flash freeze, shock ring, bouncing debris, and an interactive rune boulder (`intact` → `hit-flash` → `destroyed`).

<img src="examples/v416-showcase/forest-preview.jpg" width="420" alt="Contact sheet showing the enchanted forest demo and boulder shatter">

[Watch or download `forest-demo.mp4`](examples/v416-showcase/forest-demo.mp4) (`2.27 MB`, AAC stereo 48 kHz, **−14.7 LUFS**, `POST-RENDER AUDIT PASSED`).

## Example — Niskala — Lonceng Terakhir

> [!NOTE]
> This example was created using **OpenAI Codex** with Rhyxel Forge Lite v4.14.

Aru rings a temple bell to call a missing sibling home. The moon answers.
This 12-second scene features Indonesian subtitles, an original score and
synchronized sound effects. The video is 1080 × 1920 at 30 fps.

[Watch or download the MP4](examples/lonceng-terakhir/Lonceng-Terakhir.mp4) ·
[Download the editable scene and assets](examples/lonceng-terakhir/Lonceng-Sumber.zip)

<img src="examples/lonceng-terakhir/preview.jpg" width="360" alt="Nine frames showing Aru approaching the bell, casting a spell and waking an eye in the moon">

Extract the ZIP and open `Putar.html` in Chrome. Click **Putar adegan** to play.
To rebuild the scene with the included scripts, extract the archive directly
into `build/lonceng/` at the repository root. The prepared scene already
includes its route and audio, so skip `setup.py`, which resets the episode.

## Install

The skill lives in [.agents/skills/rhyxel-forge-lite](.agents/skills/rhyxel-forge-lite).
Copy that entire directory into your agent’s skills folder or follow the
[shared installation guide](.agents/skills/rhyxel-forge-lite/references/setup.md)
to link it across projects. Keep the folder name `rhyxel-forge-lite`.

Use Python 3.9+, Node.js 22+, Chromium or Chrome, and FFmpeg with FFprobe.
From the repository root, install the Python dependencies and run the checks.

```sh
cd .agents/skills/rhyxel-forge-lite
python -m pip install -r requirements.txt
python -B -m unittest discover -s tests
python -B tests/smoke.py
```

The smoke test renders two seconds of synthetic footage in a temporary
directory. It simulates review decisions for that fixture only.

## Make an episode

Invoke `$rhyxel-forge-lite` in an agent that supports skill mentions.
Start with the [production workflow](.agents/skills/rhyxel-forge-lite/SKILL.md)
and [templates](.agents/skills/rhyxel-forge-lite/templates/).

1. Supply the script, artwork and audio. Set scene times in the manifest.
2. Run `snap`, inspect each scene and record approvals in `previews/review.json`.
3. Run `full` with the same inputs. Check the MP4 audit and contact sheet.

Keep episode assets outside the skill directory. Repeat preview review after
editing external assets because the pipeline does not track their contents.

[Release notes](.agents/skills/rhyxel-forge-lite/CHANGELOG.md)

## Support

If this skill helps your projects, you can buy me a coffee on [Trakteer (`teer.id/omozousha`)](https://teer.id/omozousha).
