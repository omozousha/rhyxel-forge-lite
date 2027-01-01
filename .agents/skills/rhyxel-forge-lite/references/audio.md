### 8b. Precision SFX Kit Sync & Mix Layering *(v4.13 — powered by `wyzowl/sfx-kit`, CC0 1.0)*
Upgrade every episode's audio bed using **`https://github.com/wyzowl/sfx-kit`** (320 original CC0 1.0 WAVs, `48 kHz / 24-bit`, matched loudness scale, true peaks `<= -3 dBTP`, metadata in `sounds.json`, `GUIDE.md`, and `catalogue.md`):
1. **Golden Frame-Accurate Placement Rule (`sync.at`)**:
   - Never guess SFX start times by ear or start hits at `0.0s` of the file. Always place every sound at:
     ```
     start_time = max(0.0, event_time - sync.at / playback_rate)
     ```
     (If `event_time - sync.at < 0`, e.g., an opening riser in the first second, start at `0.0s` and trim the leading `|event_time - sync.at|`.)
2. **Selection & Fit Gate (`use_for` / `avoid_for` / `fits_seconds`)**:
   - Match each on-screen beat to `sounds.json` using `use_for`, `tags`, and `fits_seconds`.
   - **Speech Safety**: Whenever `timing.onset..timing.body_end` overlaps VO/dialogue, apply `under_voiceover_db` ducking (`-1` to `-8 dB`). **Never** place sounds whose `avoid_for` starts with `"On top of speech"` (bass booms, sub drops, loud stings, alarms, noisy glitches) over active spoken lines.
3. **Core Anime Beat → SFX Kit Category Mapping**:
   - **Opening / Title Slam**: `riser-1s-soft` → `shimmer-medium-bright` or `cinematic hit` / `sting-bright-long` synced to title peak.
   - **Camera Push-In / Fast Cut**: `whoosh-fast-soft`, `whoosh-medium-soft`, `swish-medium`, or `move-zoom-in` (`sync.at` on move midpoint/peak).
   - **Dramatic Silence Lead-In**: `reverse-whoosh-medium-strong` (cut cleanly to dead silence at `silence_start`).
   - **Impact Freeze / Breach / Door Slam**: `cinematic hit` / `boom` / `foley` wood impact anchored strictly on the `deliberate_impact_freezes` start timestamp.
   - **UI / Phone / Signal Lost**: `phone`, `click-tap-soft`, `digital-glitch-clear`, `digital-denied`, or `notification` error tone.
   - **Props & Environment**: `everyday props` (book/pages), `mechanical-lock-light` / latch, `appear/vanish` for magic/spores.
   - **Cliffhanger End Card**: `sting-warm-short` or deep sub drop synced right as the end card slams in.
4. **Pre-Loudnorm Mix Workflow**:
   - Mix VO (`Voice Bible`) + BGM + synced `48 kHz` SFX stems into `master_raw.wav` first (keeping true peaks clean and clearing BGM/SFX during `dramatic_silence_windows`), then run `scripts/audio_loudnorm.py --in master_raw.wav --out master_norm.wav --target-i -14.0` before muxing.
