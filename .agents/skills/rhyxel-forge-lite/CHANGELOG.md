# v4.16.0

- Add 8-direction isometric turnaround (`4×2`) and compact 5-direction + mirror (`5×1`) prompt generation (`--turnaround-8`, `--mirror-5`) to `scripts/sprite_audit.py`.
- Add automatic missing-action job queue (`--emit-jobs`, `--require-actions`) with tailored keyframe beats for `jump`, `fly`, `dash`, `attack`, `cast`, `magic`, `hurt`, `lift` and custom actions, paired with ready-to-run `pixel_forge_qa.py` finishing commands.
- Add `getDirection8(dx, dy, opts)` to `scripts/pixel_vfx.js` and `templates/scene_base.template.html` supporting full 8-way and 5-way mirror modes.
- Add regression tests in `tests/test_iso8_actions.py`.

# v4.15.0

- **Stage 1 — Sprite Compiler:** Upgrade `pixel_forge_qa.py` with orphan pixel cleanup (`--clean-orphans`), row-locked frame auto-alignment (`--auto-align`, `--baseline-y`), duplicate pose detection (`[DUPLICATE_POSE]`), master palette export/lock using perceptual OKLab color matching (`--export-palette`, `--master-palette`), and animation timing manifest export (`--export-manifest`, `--timing-preset`). Add `getAnimFrame(t, durationsMs, loop)` to `templates/scene_base.template.html`.
- **Stage 2 — Modern Pixel VFX:** Add `scripts/pixel_vfx.js` with zero-dither slash arcs, shock rings, deterministic burst particles, afterimages, wet-floor reflections, landing squash-and-stretch, chromatic impact punch, and logical pixel buffers. Replace `shadowBlur` in `templates/scene_base.template.html` with crisp directional pixel rim-light and hit-flash silhouettes.
- **Stage 3 — Pro Polish:** Add `templates/style_presets.json` (`hd2d_cinematic`, `indie_action_sakuga`, `cozy_modern_jrpg`), secondary motion helpers (`getBreathingSquash`, `drawCapeSway`) in `scripts/pixel_vfx.js`, and animated row preview GIF export (`--export-gif`, `--gif-row`, `--gif-scale`) in `scripts/pixel_forge_qa.py`.
- Add regression tests in `tests/test_pixel_forge_qa.py` and `tests/test_pixel_vfx.py`.

# v4.14.1

- Document setup, script responsibilities, production limits and recovery steps.
- Reject invalid sprite grids, reference row indices and fully transparent sheets before exporting metrics.
- Add regression tests for sprite measurements and command-line errors.

# v4.14

Scene review records, zone-specific routes, manifest timing, audio and output duration checks, FFmpeg failure handling, regression tests and Node 22 baseline.

# Through v4.13

Universal production system for vertical 9:16 (1080x1920) isometric 2:1 pixel-art anime story shorts. v4.13 adds wyzowl/sfx-kit (CC0 1.0) frame-accurate sync.at SFX placement, under_voiceover_db ducking, and Anime Beat-to-SFX mapping before two-pass -14.0 LUFS loudnorm, plus v4.12 per-scene preview gate, v4.11 tight shadows & clean alternating walk sheets, v4.10 opaque-height scaling (sprite_metrics.py) & walk-facing lock (getWalkFlip), v4.9 A* collision/occlusion, v4.8 Wet Pixels, v4.7 VfxSmith zero-dither VFX, Mother Image pack, pixel_forge_qa.py, series_state.json, and Triple QA Gates.
