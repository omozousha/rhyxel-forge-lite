# Rhyxel Forge Lite

An agent skill for producing vertical pixel-art anime shorts. Build scenes in
HTML, check sprite placement and movement, review scene previews, then export
1080 × 1920 video at 30 fps with normalized stereo audio.

**Current version:** `v4.15.0` · **SkillEvaluator Quality:** `96.5/100 (Grade A)` · **Tests:** `20/20 passed`

## What's New in v4.15.0

- **Sprite compiler (`pixel_forge_qa.py`):** orphan pixel cleanup (`--clean-orphans`), row-locked frame auto-alignment (`--auto-align`), duplicate pose detection (`[DUPLICATE_POSE]`), shared master palette lock with perceptual **OKLab** matching (`--export-palette`, `--master-palette`), animation timing manifest export (`--export-manifest`, `--timing-preset`), and animated row preview GIF export (`--export-gif`).
- **Modern pixel rendering & VFX (`pixel_vfx.js` & `scene_base.template.html`):** logical pixel buffer (`createPixelBuffer`), crisp directional pixel rim-light and hit-flash silhouettes (no `shadowBlur`), variable-duration playback (`getAnimFrame`), wet-floor reflections, afterimages, zero-dither slash arcs, shock rings, deterministic particles, chromatic punch, breathing squash, and cape sway.
- **Style presets (`templates/style_presets.json`):** ready-to-use baselines for `hd2d_cinematic`, `indie_action_sakuga`, and `cozy_modern_jrpg`.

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
