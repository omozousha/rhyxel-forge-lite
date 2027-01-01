## Bundled Files
- `scripts/render_frames.mjs`: **Headless Chromium frame renderer** (raw Chrome DevTools Protocol over WebSocket, zero npm dependencies). Spawns Chrome/Chromium/Edge, opens the scene HTML, waits for `window.__READY__`, then loops `window.__setTime(t)` → `Page.captureScreenshot`. Modes: full (`frames/f_00000.jpg …` at `--fps`/`--dur`) and `--snap --times` (`snaps/snap_0001.jpg …`). Auto-detects the browser from `--chrome`, `CHROME_PATH`, the Playwright cache (`ms-playwright`), or `PATH`.
- `scripts/pixel_forge_qa.py` *(v4.4+ — inspired by `0x0funky/agent-sprite-forge`, MIT)*: **Deterministic sprite finishing & physics QA tool** — audits unique color count & soft alpha fringe pixels, catches per-row `SCALE_DRIFT` (`>12%`) and `BASELINE_FLOAT` (`>8%`), locks AI sprites to a crisp shared master palette using **foreground-only quantization** with binary alpha (`--quantize-colors 48`, preserving true skin tones), swaps temporary signal colors back to master palette (`--swap-signals`), and computes contact-foot stride speed (`px/s`) to eliminate foot-sliding.
- `scripts/render_pipeline.py`: **One-command orchestrator** (`--mode audit | snap | full`) chaining `sprite_audit.py` → `validate_scene.py --strict-props` → `--snap` + `snaps_sheet.jpg` → `audio_loudnorm.py` (2-pass) → `render_frames.mjs` → `ffmpeg` (`f_%05d.jpg`, `H.264 High@4.1`) → `post_render_audit.py`.
- `scripts/sprite_audit.py`: **Hard semantic sprite, alpha & border-bleed QA gate** (exits `1` on missing remake canonical script, missing sprite files, `cols×rows` grid mismatch, missing required actions, opaque corner pixels `alpha > 10`, or continuity violations; warns on cell `BORDER_BLEED`). Auto-emits **Template E** prompts.
- `scripts/validate_scene.py`: **Hard pre-render spatial, motion & prop-scale QA gate** with perspective-aware `shot_type` (`interior_isometric`, `exterior_porch`, `foreground_closeup`, `wide_landscape`).
- `scripts/audio_loudnorm.py`: **Two-pass FFmpeg EBU R128 normalizer** (`-14.0 LUFS`, `-1.5 dBTP`, `48 kHz` stereo) run *before* muxing so MP4 lands at `-14.0 ± 0.3 LUFS` on the first encode.
- `scripts/post_render_audit.py`: **Hard post-encode MP4 QA audit** (`1080x1920`, `30 fps`, `h264`, `aac 48kHz`, `-14.0 ± 1.0 LUFS`, `blackdetect`, `freezedetect` excluding `deliberate_impact_freezes`, `3x3` contact sheet).
- `scripts/sprite_metrics.py` *(v4.10)*: Measures exact opaque standing height (`refH`) & per-row foot baseline (`bottoms`) for every sprite sheet so `SPRITE_META` eliminates cell-padding scale drift.
- `scripts/spatial_nav.js` & `scripts/debug_zones_overlay.py`: Spatial helper & debug overlay generator.
- `templates/scene_base.template.html`: **Non-module `1080×1920` boilerplate** with full-bleed `drawBg()` (`img.width × img.height`), `followRoute()` returning `[x, y]`, safe zones, `drawSubtitle()`, `drawSpeedLines()`, `drawEndCard()`, and exact `window.__READY__ = true;`.
- `templates/series_state.template.json`: **Cross-episode world-state ledger** tracking room damage (`door_state`), character injuries, unlocked abilities, weapon rules, and anchor images.
- `templates/series_config.template.json`, `templates/episode_manifest.template.json`, `templates/bg_zones.template.json`, `templates/bg_zones_guild_interior.json`.

## Dependencies (verify before first run)

| Tool | Required by | Notes |
|---|---|---|
| Python 3.9+ | all `.py` scripts | `python` on Windows, `python3` on Linux/macOS |
| Pillow (`PIL`) | `sprite_audit.py`, `pixel_forge_qa.py`, `sprite_metrics.py`, `render_pipeline.py` (`stitch_sheet`), `debug_zones_overlay.py` | `pip install pillow` |
| NumPy | `pixel_forge_qa.py` only | `pip install numpy` |
| Node.js 22+ | `render_frames.mjs` | needs global `WebSocket` + `fetch` (Node 22+ has both) |
| Chrome / Chromium / Edge | `render_frames.mjs` | auto-detected; override with `--chrome <path>` or `CHROME_PATH` |
| FFmpeg + FFprobe | `audio_loudnorm.py`, mux step in `render_pipeline.py`, `post_render_audit.py` | must be on `PATH` |

Quick check: `python -c "import PIL, numpy; print('ok')"` and `ffmpeg -version`.

### External (not bundled)
- **SFX kit** (`wyzowl/sfx-kit`, CC0 1.0) — referenced by §8b. Not shipped in this skill; fetch `sounds.json` + WAVs from the upstream repo before using the SFX sync workflow.
- **`series_state.json`** — `templates/series_state.template.json` is a schema only. Nothing in `scripts/` reads or writes it; the ledger is maintained manually (by the agent) per §1.

## Multi-Agent Installation (Claude Code · Codex · Antigravity · Muse AI)

`SKILL.md` follows the Agent Skills format (`name` + `description` frontmatter), which Claude Code, Codex, Antigravity, and Muse AI all read. Only the **scan path** differs. Keep **one** source of truth and junction/symlink each tool to it — never copy.

```
<project>/.agents/skills/rhyxel-forge-lite/      <- SOURCE OF TRUTH (this folder)
<project>/.claude/skills/rhyxel-forge-lite       <- junction -> .agents/skills/rhyxel-forge-lite
<project>/.codex/skills/rhyxel-forge-lite        <- junction -> .agents/skills/rhyxel-forge-lite
<project>/.gemini/skills/rhyxel-forge-lite       <- junction -> .agents/skills/rhyxel-forge-lite
```

Windows (PowerShell):
```powershell
New-Item -ItemType Junction -Path "<project>\.claude\skills\rhyxel-forge-lite" -Target "<project>\.agents\skills\rhyxel-forge-lite"
```
Linux/macOS:
```bash
ln -s ../../.agents/skills/rhyxel-forge-lite <project>/.claude/skills/rhyxel-forge-lite
```

Global install (loads from any folder): add the same link under `~/.claude/skills/`, `~/.codex/skills/`, `~/.gemini/skills/`, `~/.agents/skills/`.
