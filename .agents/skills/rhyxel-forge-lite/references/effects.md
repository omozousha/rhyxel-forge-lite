### 3. Zero-Dither Modular VFX, Coupled Action Binding & Static-vs-Animated Layers *(v4.7 — inspired by `seraseraqqq/vfxsmith-skill`, MIT)*
1. **Zero-Dither Hard-Stepped Pixel VFX + Separate Emission Pass**: Build procedural slash arcs, spell bursts, runes, and impact sparks with **hard-stepped flat hex color ramps** (crisp `1px` dark rim `C[0]`, stepped mid-tones `C[1..3]`, white-hot leading highlight `C[4..5]`) — **never use checkerboard/Bayer dithering** to fake fades. Express soft glow **only** on a separate additive emission/light pass (`globalCompositeOperation = 'lighter'`) so pixel silhouettes stay razor-sharp.
2. **Modular Reusable VFX Parts**: Decompose every signature effect into reusable sub-layers/components (`blade_arc`, `core_flash`, `sparks`, `shock_ring`, `debris`) with explicit local pivots `[px, py]` so effects can be toggled, recolored, and recombined into multi-stage combos sharing identical pixel grammar.
3. **Coupled VFX-Path-to-Action Socket Binding**: Author attack VFX trajectory/timing **together with** the character's weapon/hand socket (`socket_x`, `socket_y`) and hitstop beat timestamps so blade arcs, beams, and magic bursts originate cleanly from the hand/weapon tip rather than floating like detached stickers.
4. **Strict Static-vs-Animated Scene Separation**: Keep the unified pixel-look background strictly as a **static PNG/JPG**. Layer looping environmental life (torch flames, floating runes, banners, waterwheels, dust motes, glowing crystals) as **separate transparent sprite/GIF/canvas overlays** so worlds feel alive without redrawing the base room.

### 4. Atmospheric Pixel Lighting, Reflections & Ground Interaction *(v4.8 — inspired by `DeadInternetStudios/wet-pixels`)*
Implement natively in HTML5 Canvas whenever a scene features night/dim lighting, lanterns/torches/magic sources, wet stone/rain/water, or soft surfaces (snow/mud/dusty ruins):
1. **Dynamic Point-Light & Cast Shadow Coupling**: Move warm/cool radial light pools and sprite rim tints dynamically with handheld light sockets (`socket_x`, `socket_y` for lanterns, torches, glowing blades, spells) and angle each character's ground shadow away from the dominant nearby light source.
2. **Wet Floor / Puddle Reflections**: On rain, puddle, damp stone, or polished ruin floors, draw a clipped, vertically flipped low-opacity sprite reflection beneath the foot baseline (`anchor_y`) with subtle pixel-stepped horizontal wave offset so characters visibly sit *in* the world.
3. **Persistent Footprints & Surface Trails**: On snow, mud, rain puddles, sand, or thick ruins dust, stamp crisp, slowly fading footprints, ripples, or pixel dust puffs at `(anchor_x, anchor_y)` on each walk contact beat.


### 8. Anime Action Engine (`08-anime-action` Synthesis)
1. **2-Second Anime Hook** (pick at least 1): Eye Close-Up, Speed Lines Burst, White Flash-Reveal, Blade Unsheath gleam (combat only), Power-Up Aura Explosion, Mood Particle Gust, Title Card Slam, or Dramatic Silhouette / Eyelid Opening.
2. **Directional Pixel Rim Lighting (`rimColor` + `rimDir`)**: `gold`, `cyan`, `purple`, `white` — use crisp 1–2 px directional edge highlights instead of blurry `shadowBlur`.
3. **Stillness vs. Motion & Impact Freezes**: `0.15s–0.65s` deliberate impact freezes (`deliberate_impact_freezes`).
4. **Dramatic Silence**: Cut BGM + ambient to complete silence for `0.8–1.5s` right before a major impact or reveal.

### 9. Modular Runtime VFX Library (`scripts/pixel_vfx.js`)
Copy or include `scripts/pixel_vfx.js` in HTML scenes to access deterministic, zero-dither helpers:
- `createPixelBuffer(w, h)` — low-res logical pixel buffer (`360×640` / `540×960`) upscaled nearest-neighbor to `1080×1920`.
- `drawSpriteFX(ctx, img, row, col, x, y, targetH, opts)` — crisp directional rim-light, hit-flash silhouette, and landing squash-and-stretch (`getLandingSquash`).
- `drawFloorReflection(ctx, img, row, col, x, y, targetH, opts)` — clipped rippled wet-floor reflection beneath `anchor_y`.
- `drawAfterimages(ctx, img, trail, targetH, opts)` — tinted dash/combo ghost trails.
- `drawSlashArc(ctx, x, y, opts)` — hard-stepped multi-tone slash crescent bound to weapon sockets.
- `drawShockRing(ctx, x, y, progress, opts)` — expanding stepped pixel shockwave ellipse.
- `generateBurstParticles(opts)` & `drawPixelParticles(ctx, x, y, particles, t, opts)` — seeded gravity/bounce debris and sparks.
- `drawChromaticPunch(ctx, srcCanvas, offsetPx, alpha)` — brief additive RGB-split impact punch.
