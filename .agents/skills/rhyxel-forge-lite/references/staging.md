### 5. Proactive Sprite-Sheet, Grid, Alpha & Border-Bleed Check
Run via `render_pipeline.py --mode audit` (or directly via `sprite_audit.py`):
- **Missing Actions Initiative**: If any character lacks a required action, generate a focused transparent **`2×3` (6-frame)** or **`2×2` (4-frame)** sheet anchored to the character's `mother_ref` (or `4×4` if full legacy multi-row pack is required), register it in `series_config.json`, and re-run until exit `0`.
- **Alpha & Bleed Verification**: All 4 corners must be transparent (`alpha == 0`). Fix any `[BORDER_BLEED]` warning before rendering if limbs/weapons clip at cell edges.
- **Context Continuity**: Enforce `context_rules` (`origin`, `town`, `guild`, `combat`, etc.).


### 5b. Furniture Collision, Route-Sweep & Occlusion Sync Lock *(v4.9)*
Never let characters walk *through* benches, tables, barrels, or counters baked into a background:
1. **Map Every Solid Prop Before Animating**: Run `debug_zones_overlay.py --bg <bg> --zones bg_zones.json --out debug_zones.jpg` and **inspect visually** so red `BLOCK` colliders sit tightly on every real bench/table footprint in the background image (not guessed coordinates).
2. **Route Around Colliders with A* `findPath()` (`spatial_nav.js`)**: Replace straight linear walks across rooms with `findPath(start, goal, bgConfig, { cellSize: 24, clearance: 10 })` passed to `followRoute()`.
3. **Hard Full-Route Sweep Gate (`validate_scene.py`)**: Declare every walking path in `bg_zones.routes` (or pass `--routes` / `--html`). `validate_scene.py` sweeps every segment every `14 px` and **exits `1`** on `[ROUTE_BOUNDS]` or `[ROUTE_COLLISION]`. Inspect the overlay separately.
4. **Mid-Room Furniture Occlusion (`foreground_occluders`)**: Add `{ "id", "baseY", "occluder_poly" }` for benches, tables, or railings characters pass *behind*. `drawDepthSorted()` automatically masks any actor with `actor.footY < baseY` behind that furniture silhouette.


### 6. Room-Setup Consistency & Perspective-Aware Scale Lock
- **Single-Layout Rule (Day/Night & Angle Continuity)**: Always pass the established room image in `image_references` when generating lighting/time variants.
- **Cross-Episode Exterior Anchor**: When returning to the exterior of an established building across episodes, pass the prior episode's exterior image in `image_references` so roof, porch, stairs, and door damage match 100%.
- **Breakable / Rotating Hero Props**: Maintain consistent intact vs. shattered/opened variants anchored from the exact same silhouette/angle.
- **`shot_type` in `bg_zones_<id>.json`**:
  - `interior_isometric` / `exterior_porch`: **must** declare `prop_reference_heights` (`door` `1.12×–1.45×`, `table` `0.36×–0.56×`, `chair_seat`/`stool` `0.22×–0.36×`, `counter` `0.48×–0.72×`, `barrel` `0.40×–0.65×`, `fireplace_opening` `0.42×–0.80×`, `bed_length` `0.95×–1.35×`).
  - `foreground_closeup` / `wide_landscape`: skips distant-background door ratio errors cleanly when no foreground door shares the hero's plane.

### 7. Physical Causality & Interaction Logic Locks
Audit all 4 checks visually on `snaps_sheet.jpg` (`--mode snap`) **before** running `--mode full`:
1. **Persistent Destruction / Post-Damage Variant (No Ghost Doors)**: Generate a matching post-damage background variant via `image_references` whenever a door/window/prop is breached or shattered.
2. **Held Props & Wound Realism**: Never float held props beside a sprite lacking a holding pose; use a dedicated sprite sheet or exact hand-socket anchoring. Render injuries as crisp wound/scratch/bandage overlays, not floating red dots.
3. **Physical Touch Proximity Lock**: Calibrate final hand/body position within touching reach (`|hand_x - target_x| <= 0.18 × targetH`) whenever the script says a character touches, grabs, or picks up an object.
4. **Full-Bleed `drawBg()` & Runtime Readiness**: Start every scene from `templates/scene_base.template.html` so `drawBg()` always crops from `img.width × img.height`, `followRoute()` returns `[x, y]`, and `window.__READY__ = true;` is guaranteed.
