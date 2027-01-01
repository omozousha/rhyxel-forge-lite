# Rhyxel Forge Lite

An agent skill for producing vertical pixel-art anime shorts. Build scenes in
HTML, check sprite placement and movement, review scene previews, then export
1080 × 1920 video at 30 fps with normalized stereo audio.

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
