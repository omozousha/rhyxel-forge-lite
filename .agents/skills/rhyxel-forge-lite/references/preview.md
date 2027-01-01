### 5e. Mandatory Per-Scene Preview Gate Before Full Episode Render *(v4.12)*
Never jump directly from HTML authoring to rendering all `1,800+` frames as one video. **Preview every scene separately first** and fix defects in isolation before full assembly:
1. **Per-Scene Preview Artifact (Required for Each Scene in `episode_manifest.json`)**:
   - Export a focused preview strip per scene (`previews/scene_<id>.jpg` showing start / mid-action / end frames, plus zoomed crop on walking feet, hands, or focal VFX/UI) and optionally a short standalone clip (`previews/scene_<id>.mp4`) for high-motion/climax beats.
   - Present or inspect **every** scene preview visually with an image viewer **before** launching full-episode frame rendering and muxing.
2. **Per-Scene Checklist (Zero Pass-Through Defects)**:
   - **Motion & Zero Unintended Freeze**: Ensure even static dialogue/overlay scenes (e.g., phone screen, close-up) include subtle camera push-in (`+2–4%`) or ambient motion so no unintended `freezedetect` segment (`at least manifest freeze_min_s, default 0.45s`) occurs.
   - **Physical Staging & Gaze**: When a line highlights a prop (e.g., knife/journal on a table), make the character turn/walk toward it and give the prop clear contrast/highlight framing.
   - **Hook & Title Framing**: Keep opening titles/subtitles cleanly away from black eyelid-bar seams or transition crop edges.
   - **Material-Integrated VFX**: Make damage effects (claw tears, cracks, scorch marks) match the pixel texture and surface they hit—never float smooth vector triangles/shapes over glass, iron latches, or baked emblems.
3. **Iterate Per Scene, Then Assemble**: When a defect is spotted in one scene, patch **only that scene**, re-render that scene's preview to confirm clean results, and only after all scenes pass, render the full frame range and mux into the single final MP4.
