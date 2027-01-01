#!/usr/bin/env python3
"""
sprite_audit.py — Universal Sprite Sheet, Grid, Action Coverage & Context Continuity Auditor.
Works for ANY series configured via series_config.json + episode_manifest.json.

Checks:
1. Every character asset referenced in the episode exists on disk.
2. Actual image dimensions match declared grid (cols x rows) so 4x8 sheets never get sliced as 4x4.
3. Every action required by the episode's scenes (e.g., idle, walk, magic, shocked, talk)
   exists in that character's registered sprite sheets.
4. Weapon/costume continuity matches scene context (e.g., town/origin scenes forbid sword_drawn).
5. Script Lock check: warns/fails if script_locked is false or script text is missing for a remake.

On ANY missing sprite/action, prints a ready-to-use Template E generation prompt so the
pipeline proactively creates the missing sprite sheet before rendering.
"""
import argparse, json, os, sys

try:
    from PIL import Image
except ImportError:
    Image = None

DEFAULT_REQUIRED_ACTIONS = ["idle", "walk"]

ISO_DIRECTIONS_8 = ["S", "SW", "W", "NW", "N", "NE", "E", "SE"]
ISO_DIRECTIONS_5_MIRROR = ["S", "SE", "E", "NE", "N"]

DIRECTION_LABELS = {
    "S": "South (front view facing camera)",
    "SW": "South-West (3/4 front-left isometric)",
    "W": "West (pure left profile)",
    "NW": "North-West (3/4 back-left isometric)",
    "N": "North (back view facing away)",
    "NE": "North-East (3/4 back-right isometric)",
    "E": "East (pure right profile)",
    "SE": "South-East (3/4 front-right isometric)",
}

ACTION_BEATS = {
    "jump": {
        "frames": 6,
        "grid": [3, 2],
        "preset": "attack",
        "beats": [
            "crouch anticipation (knees bent, arms back)",
            "launch push-off (body extending upward)",
            "rising pose (leading knee tucked)",
            "apex hang (weightless peak, cloak lifted)",
            "falling descent (legs preparing to catch ground)",
            "landing squash (knees absorb impact on baseline)",
        ],
    },
    "fly": {
        "frames": 4,
        "grid": [2, 2],
        "preset": "idle",
        "beats": [
            "hover lean forward (arms swept back, trailing legs)",
            "gentle rise (hair and cloak lifted downward)",
            "glide peak (balanced airborne silhouette)",
            "slight dip (preparing to loop smoothly back to frame 0)",
        ],
    },
    "dash": {
        "frames": 4,
        "grid": [2, 2],
        "preset": "attack",
        "beats": [
            "coiled sprint crouch (strong forward lean)",
            "explosive burst stride (horizontal smear energy)",
            "mid-dash stretch (rear leg fully extended)",
            "skid brake recovery (foot planted, cloak whipping forward)",
        ],
    },
    "attack": {
        "frames": 6,
        "grid": [3, 2],
        "preset": "attack",
        "beats": [
            "stance ready",
            "wind-up anticipation (weapon pulled back)",
            "fast strike swing (wide silhouette)",
            "impact contact hold (full extension)",
            "follow-through arc",
            "recovery back to ready stance",
        ],
    },
    "cast": {
        "frames": 4,
        "grid": [2, 2],
        "preset": "attack",
        "beats": [
            "gather pose (hands close, chest slightly back)",
            "charge rise (arms lifted, cloak billowing)",
            "release thrust (palm/staff extended toward target)",
            "settle hold",
        ],
    },
    "magic": {
        "frames": 4,
        "grid": [2, 2],
        "preset": "attack",
        "beats": [
            "gather energy close to torso",
            "channel peak (arms raised, crisp silhouette)",
            "cast release forward",
            "recover calmly",
        ],
    },
    "hurt": {
        "frames": 4,
        "grid": [2, 2],
        "preset": "attack",
        "beats": [
            "impact recoil (head and shoulders snapped back)",
            "stagger step backward",
            "bracing recovery",
            "return to guarded stance",
        ],
    },
    "lift": {
        "frames": 4,
        "grid": [2, 2],
        "preset": "attack",
        "beats": [
            "deep squat reaching down",
            "grip lock and strain",
            "heaving upward to chest height",
            "holding object overhead/front cleanly",
        ],
    },
}


def _slug(text):
    return "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in str(text).strip().lower()).strip("_")


def build_iso8_turnaround_prompt(char_name, char_cfg, context_tag="general", mirror_5=False):
    race = char_cfg.get("race", "human")
    scale_note = char_cfg.get("scale", 1.0)
    appearance = char_cfg.get("appearance_lock", f"Original character {char_name}")
    outfit = char_cfg.get("outfit_lock", "consistent series outfit")
    mother_ref = char_cfg.get("mother_ref", "")
    weapon_state = "unarmed / weapon sheathed on back" if context_tag in ("town", "guild", "origin", "safe") else "scene-appropriate held gear"
    dirs = ISO_DIRECTIONS_5_MIRROR if mirror_5 else ISO_DIRECTIONS_8
    layout = "5 columns x 1 row" if mirror_5 else "4 columns x 2 rows"
    ref_line = f"REFERENCE LOCK: Attach mother_ref '{mother_ref}' in image_references.\n" if mother_ref else ""
    dir_lines = "\n".join(f"- Cell {i}: {d} — {DIRECTION_LABELS[d]}" for i, d in enumerate(dirs))
    return (
        f"CHARACTER LOCK: {char_name} ({race}, scale={scale_note}). {appearance}. Outfit: {outfit}.\n"
        f"{ref_line}"
        f"CONTINUITY STATE: {weapon_state} (context: {context_tag}).\n"
        f"GRID & LAYOUT: Exact {layout} isometric turnaround sprite sheet, uniform equal cells, "
        f"identical character height, feet locked on the exact same baseline in every cell.\n"
        f"DIRECTIONS:\n{dir_lines}\n"
        f"STYLE: Crisp 2:1 isometric pixel-art anime sprite, clean dark outlines, sharp cel shading.\n"
        f"BACKGROUND: Pure alpha transparent PNG background ONLY.\n"
        f"EXCLUDE: Checkerboard grid, solid backdrop, baked ground shadows, text labels, duplicate angles."
    )


def build_action_prompt(char_name, char_cfg, action, context_tag="general", direction="E"):
    race = char_cfg.get("race", "human")
    scale_note = char_cfg.get("scale", 1.0)
    appearance = char_cfg.get("appearance_lock", f"Original character {char_name}")
    outfit = char_cfg.get("outfit_lock", "consistent series outfit")
    mother_ref = char_cfg.get("mother_ref", "")
    spec = ACTION_BEATS.get(action.lower(), {
        "frames": 4,
        "grid": [2, 2],
        "preset": "uniform",
        "beats": [
            f"{action} anticipation",
            f"{action} peak motion",
            f"{action} follow-through",
            f"{action} settle/loop",
        ],
    })
    cols, rows = spec["grid"]
    ref_line = f"REFERENCE LOCK: Attach mother_ref '{mother_ref}' in image_references.\n" if mother_ref else ""
    dir_label = DIRECTION_LABELS.get(direction.upper(), direction)
    beat_lines = "\n".join(f"- Frame {i}: {b}" for i, b in enumerate(spec["beats"]))
    return (
        f"CHARACTER LOCK: {char_name} ({race}, scale={scale_note}). {appearance}. Outfit: {outfit}.\n"
        f"{ref_line}"
        f"ACTION: {action.upper()} facing {dir_label} (context: {context_tag}).\n"
        f"GRID & LAYOUT: Exact {cols} columns x {rows} rows focused action sheet ({spec['frames']} distinct poses), "
        f"uniform equal cells, consistent proportions and locked foot pivot baseline.\n"
        f"KEYFRAME BEATS:\n{beat_lines}\n"
        f"STYLE: Crisp 2:1 isometric pixel-art anime sprite, clean dark outlines, sharp cel shading.\n"
        f"BACKGROUND: Pure alpha transparent PNG background ONLY.\n"
        f"EXCLUDE: Duplicate frames, checkerboard grid, solid backdrop, baked shadows, text labels."
    )


def build_generation_jobs(series_cfg, manifest, asset_root=".", force_iso8=False, mirror_5=False, extra_actions=None):
    """Build a structured queue of missing iso-8 turnaround and missing action sprite jobs."""
    jobs = []
    seen = set()
    characters = series_cfg.get("characters", {})
    context_rules = series_cfg.get("context_rules", {})
    extra = {a.strip() for a in (extra_actions or []) if a.strip()}
    manifest_iso8 = bool(manifest.get("require_iso8")) or force_iso8

    for sc in manifest.get("scenes", []):
        ctx_tag = sc.get("context", "general")
        sc_iso8 = bool(sc.get("require_iso8")) or manifest_iso8
        required_global = set(context_rules.get(ctx_tag, {}).get("required_actions", DEFAULT_REQUIRED_ACTIONS)) | extra
        for actor in sc.get("actors", []):
            cname = actor.get("name")
            if cname not in characters:
                continue
            ccfg = characters[cname]
            slug = _slug(cname)
            sheets = ccfg.get("sprite_sheets", [])
            palette_ref = f"assets/{slug}.hex"
            mother_ref = ccfg.get("mother_ref", "")
            available = set()
            has_iso8 = False
            for sh in sheets:
                acts = set(sh.get("actions", []))
                tags = set(sh.get("tags", []))
                available |= acts
                if (acts | tags) & {"iso8_turnaround", "turnaround_8", "iso5_turnaround"}:
                    has_iso8 = True

            if sc_iso8 and not has_iso8:
                key = (cname, "iso8_turnaround", mirror_5)
                if key not in seen:
                    seen.add(key)
                    grid = [5, 1] if mirror_5 else [4, 2]
                    out_png = f"assets/{slug}_{'iso5' if mirror_5 else 'iso8'}_turnaround.png"
                    jobs.append({
                        "character": cname,
                        "kind": "iso8_turnaround",
                        "action": "iso8_turnaround",
                        "context": ctx_tag,
                        "grid": grid,
                        "frames": grid[0] * grid[1],
                        "directions": ISO_DIRECTIONS_5_MIRROR if mirror_5 else ISO_DIRECTIONS_8,
                        "mirror_5": bool(mirror_5),
                        "mother_ref": mother_ref,
                        "output_suggestion": out_png,
                        "prompt": build_iso8_turnaround_prompt(cname, ccfg, ctx_tag, mirror_5=mirror_5),
                        "recommended_qa_cmd": (
                            f"python scripts/pixel_forge_qa.py --input {out_png} --cols {grid[0]} --rows {grid[1]} "
                            f"--clean-orphans --auto-align --quantize-colors 48 --export-palette {palette_ref} "
                            f"--export-gif assets/{slug}_iso_preview.gif --output assets/{slug}_iso_locked.png"
                        ),
                    })

            needed = set(actor.get("required_actions", [])) | required_global
            for act in sorted(needed - available):
                key = (cname, "missing_action", act)
                if key in seen:
                    continue
                seen.add(key)
                spec = ACTION_BEATS.get(act.lower(), {"frames": 4, "grid": [2, 2], "preset": "uniform"})
                cols, rows = spec["grid"]
                direction = actor.get("direction", "E")
                out_png = f"assets/{slug}_{_slug(act)}.png"
                jobs.append({
                    "character": cname,
                    "kind": "missing_action",
                    "action": act,
                    "context": ctx_tag,
                    "direction": direction,
                    "grid": [cols, rows],
                    "frames": spec["frames"],
                    "timing_preset": spec["preset"],
                    "mother_ref": mother_ref,
                    "output_suggestion": out_png,
                    "prompt": build_action_prompt(cname, ccfg, act, ctx_tag, direction=direction),
                    "recommended_qa_cmd": (
                        f"python scripts/pixel_forge_qa.py --input {out_png} --cols {cols} --rows {rows} "
                        f"--clean-orphans --auto-align --master-palette {palette_ref} "
                        f"--timing-preset {spec['preset']} --export-manifest assets/{slug}_{_slug(act)}.json "
                        f"--export-gif assets/{slug}_{_slug(act)}.gif --output assets/{slug}_{_slug(act)}_locked.png"
                    ),
                })

    if force_iso8 and not manifest.get("scenes"):
        for cname, ccfg in characters.items():
            slug = _slug(cname)
            grid = [5, 1] if mirror_5 else [4, 2]
            out_png = f"assets/{slug}_{'iso5' if mirror_5 else 'iso8'}_turnaround.png"
            jobs.append({
                "character": cname,
                "kind": "iso8_turnaround",
                "action": "iso8_turnaround",
                "context": "general",
                "grid": grid,
                "frames": grid[0] * grid[1],
                "directions": ISO_DIRECTIONS_5_MIRROR if mirror_5 else ISO_DIRECTIONS_8,
                "mirror_5": bool(mirror_5),
                "mother_ref": ccfg.get("mother_ref", ""),
                "output_suggestion": out_png,
                "prompt": build_iso8_turnaround_prompt(cname, ccfg, "general", mirror_5=mirror_5),
                "recommended_qa_cmd": (
                    f"python scripts/pixel_forge_qa.py --input {out_png} --cols {grid[0]} --rows {grid[1]} "
                    f"--clean-orphans --auto-align --quantize-colors 48 --export-palette assets/{slug}.hex "
                    f"--export-gif assets/{slug}_iso_preview.gif --output assets/{slug}_iso_locked.png"
                ),
            })
    return jobs


def build_template_e_prompt(char_name, char_cfg, missing_actions, context_tag):
    race = char_cfg.get("race", "human")
    scale_note = char_cfg.get("scale", 1.0)
    appearance = char_cfg.get("appearance_lock", f"Original character {char_name}")
    outfit = char_cfg.get("outfit_lock", "consistent series outfit")
    weapon_state = "unarmed / weapon sheathed on back" if context_tag in ("town", "guild", "origin", "safe") else "scene-appropriate held gear"
    rows = (missing_actions + ["idle", "walk", "action", "reaction"])[:4]
    return (
        f"CHARACTER LOCK: {char_name} ({race}, scale={scale_note}). {appearance}. Outfit: {outfit}.\n"
        f"CONTINUITY STATE: {weapon_state} (context: {context_tag}).\n"
        f"GRID & LAYOUT: Exact 4 columns x 4 rows sprite sheet, uniform equal cells, "
        f"feet aligned on same baseline per row, generous padding.\n"
        f"ROW ACTIONS (4 smooth cyclic frames per row, left to right):\n"
        + "\n".join(f"- Row {i}: {act} loop" for i, act in enumerate(rows))
        + "\nSTYLE: Crisp 2:1 isometric pixel-art anime sprite, clean dark outlines, sharp cel shading.\n"
        f"BACKGROUND: Pure alpha transparent PNG background ONLY.\n"
        f"EXCLUDE: Checkerboard grid, solid backdrop, baked ground shadows, labels, text, copyrighted likenesses."
    )


def audit_episode(series_cfg, manifest, asset_root="."):
    errors = []
    warnings = []
    suggested_prompts = []

    characters = series_cfg.get("characters", {})
    context_rules = series_cfg.get("context_rules", {})
    scenes = manifest.get("scenes", [])

    # 1. Script Lock & Canonical Story Protection
    is_remake = manifest.get("is_remake", False)
    script_text = manifest.get("canonical_script", "").strip()
    script_path = manifest.get("script_file", "")
    has_script_file = bool(script_path and os.path.exists(os.path.join(asset_root, script_path)))
    if not script_text and not has_script_file:
        msg = "[SCRIPT_LOCK] Episode manifest has no canonical_script text or existing script_file!"
        if is_remake:
            errors.append(msg + " (HARD FAIL on remake — NEVER improvise a remake story from metadata!)")
        else:
            warnings.append(msg + " (Archive the approved VO script before rendering.)")

    # 2. Per-scene character, action, grid & continuity audit
    for sc in scenes:
        sc_id = sc.get("id", "?")
        ctx_tag = sc.get("context", "general")
        forbidden_tags = set(context_rules.get(ctx_tag, {}).get("forbidden_states", []))
        required_global = set(context_rules.get(ctx_tag, {}).get("required_actions", DEFAULT_REQUIRED_ACTIONS))

        for actor in sc.get("actors", []):
            cname = actor.get("name")
            if cname not in characters:
                errors.append(f"[CHARACTER] Scene '{sc_id}' references unregistered character '{cname}' in series_config.json")
                continue

            ccfg = characters[cname]
            sheets = ccfg.get("sprite_sheets", [])
            needed_actions = set(actor.get("required_actions", [])) | required_global

            # Check declared sprite sheet if explicitly specified
            chosen_id = actor.get("sheet_id")
            active_sheets = [s for s in sheets if s.get("id") == chosen_id] if chosen_id else sheets

            if not active_sheets:
                errors.append(f"[MISSING_SHEET] {cname} in scene '{sc_id}' has no sprite sheet registered (sheet_id={chosen_id})")
                suggested_prompts.append((cname, ctx_tag, sorted(needed_actions), build_template_e_prompt(cname, ccfg, sorted(needed_actions), ctx_tag)))
                continue

            # Check existence, image dimensions vs grid, and forbidden states
            available_actions = set()
            for sh in active_sheets:
                sh_id = sh.get("id", "?")
                rel_path = sh.get("path", "")
                full_path = os.path.join(asset_root, rel_path) if rel_path else ""
                if rel_path and not os.path.exists(full_path):
                    errors.append(f"[FILE_MISSING] {cname} sheet '{sh_id}' not found at '{full_path}'")
                elif Image and rel_path and os.path.exists(full_path):
                    w, h = Image.open(full_path).size
                    cols = int(sh.get("cols", 4))
                    rows = int(sh.get("rows", 4))
                    if w % cols != 0 or h % rows != 0:
                        warnings.append(f"[GRID_ODD] {cname} sheet '{sh_id}' ({w}x{h}) not evenly divisible by {cols}x{rows}")
                    cell_ratio = (w / cols) / max(1e-6, (h / rows))
                    if cell_ratio < 0.45 or cell_ratio > 2.2:
                        errors.append(
                            f"[GRID_MISMATCH] {cname} sheet '{sh_id}' ({w}x{h}) sliced as {cols}x{rows} "
                            f"yields distorted cell aspect ratio {cell_ratio:.2f} — check actual row count (e.g., 4x8 vs 4x4)!"
                        )

                states = set(sh.get("states", []))
                bad_states = states & forbidden_tags
                if bad_states:
                    errors.append(
                        f"[CONTINUITY] Scene '{sc_id}' (context='{ctx_tag}') uses {cname} sheet '{sh_id}' "
                        f"with forbidden state(s): {sorted(bad_states)}"
                    )
                for act in sh.get("actions", []):
                    available_actions.add(act)

            # Check missing required actions
            missing = sorted(needed_actions - available_actions)
            if missing:
                errors.append(
                    f"[MISSING_ACTION] {cname} in scene '{sc_id}' is missing required action(s): {missing} "
                    f"(available: {sorted(available_actions)})"
                )
                suggested_prompts.append((cname, ctx_tag, missing, build_template_e_prompt(cname, ccfg, missing, ctx_tag)))

    return errors, warnings, suggested_prompts



def check_sprite_alpha_and_bleed(full_path, cols, rows):
    """v4.3 check: verify true RGBA transparency (corners alpha=0) and detect cell border bleed."""
    errs, warns = [], []
    try:
        from PIL import Image
        im = Image.open(full_path).convert("RGBA")
        w, h = im.size
        px = im.load()
        corners = [px[0, 0][3], px[w - 1, 0][3], px[0, h - 1][3], px[w - 1, h - 1][3]]
        if any(a > 10 for a in corners):
            errs.append(f"[ALPHA] {os.path.basename(full_path)} corner alpha={corners} (expected pure transparent RGBA background)")
        cw, ch = w // max(1, cols), h // max(1, rows)
        bleed_cells = 0
        for r in range(rows):
            for c in range(cols):
                x0, y0 = c * cw, r * ch
                x1, y1 = min(w - 1, x0 + cw - 1), min(h - 1, y0 + ch - 1)
                top_hit = sum(1 for x in range(x0, x1 + 1) if px[x, y0][3] > 180)
                bot_hit = sum(1 for x in range(x0, x1 + 1) if px[x, y1][3] > 180)
                left_hit = sum(1 for y in range(y0, y1 + 1) if px[x0, y][3] > 180)
                right_hit = sum(1 for y in range(y0, y1 + 1) if px[x1, y][3] > 180)
                if max(top_hit, bot_hit, left_hit, right_hit) > 4:
                    bleed_cells += 1
        if bleed_cells > 0:
            warns.append(f"[BORDER_BLEED] {os.path.basename(full_path)} has {bleed_cells}/{cols*rows} cell(s) touching cell boundary (risk of clipped limbs/props)")
    except Exception as e:
        warns.append(f"[ALPHA_CHECK] Could not inspect {os.path.basename(full_path)}: {e}")
    return errs, warns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", required=True, help="Path to series_config.json")
    ap.add_argument("--manifest", required=True, help="Path to episode_manifest.json")
    ap.add_argument("--asset-root", default=".", help="Base folder for relative sprite paths")
    ap.add_argument("--emit-prompts", default="", help="Optional output file (.md) for auto-generated missing sprite prompts")
    ap.add_argument("--emit-jobs", default="", help="Optional output JSON queue for missing iso-8 turnaround and action jobs")
    ap.add_argument("--turnaround-8", action="store_true", help="Include 8-direction isometric turnaround jobs for characters")
    ap.add_argument("--mirror-5", action="store_true", help="Use compact 5-direction + mirror isometric layout (S,SE,E,NE,N)")
    ap.add_argument("--require-actions", default="", help="Comma-separated extra required actions (e.g., jump,fly)")
    args = ap.parse_args()

    series_cfg = json.load(open(args.series, encoding="utf-8"))
    manifest = json.load(open(args.manifest, encoding="utf-8"))
    extra_actions = [a.strip() for a in args.require_actions.split(",") if a.strip()]

    errors, warnings, prompts = audit_episode(series_cfg, manifest, asset_root=args.asset_root)
    jobs = build_generation_jobs(
        series_cfg, manifest, asset_root=args.asset_root,
        force_iso8=args.turnaround_8, mirror_5=args.mirror_5, extra_actions=extra_actions,
    )
    if args.emit_jobs:
        with open(args.emit_jobs, "w", encoding="utf-8") as f:
            json.dump({"episode": manifest.get("episode", "?"), "jobs": jobs}, f, indent=2)
        print(f"SAVED GENERATION JOB QUEUE ({len(jobs)} job(s)) -> {args.emit_jobs}")
    elif args.turnaround_8 or extra_actions:
        print(f"\n=== AUTO-GENERATION JOBS ({len(jobs)}) ===")
        for j in jobs:
            print(f"\n[{j['kind']}] {j['character']} -> {j['action']} ({j['grid'][0]}x{j['grid'][1]})\n{j['prompt']}\nQA: {j['recommended_qa_cmd']}")

    # v4.3: Run alpha transparency & cell border-bleed check on all declared character sprites
    chars = series_cfg.get("characters", {})
    checked_paths = set()
    for cname, ccfg in chars.items():
        for sp in ccfg.get("sprite_sheets", []):
            p = os.path.join(args.asset_root, sp.get("path", ""))
            if os.path.isfile(p) and p not in checked_paths:
                checked_paths.add(p)
                a_errs, a_warns = check_sprite_alpha_and_bleed(p, int(sp.get("cols", 4)), int(sp.get("rows", 4)))
                errors.extend(a_errs)
                warnings.extend(a_warns)

    for w in warnings:
        print("  WARN:", w)

    if prompts:
        unique_blocks = []
        seen = set()
        for cname, ctx_tag, missing, txt in prompts:
            key = (cname, ctx_tag, tuple(missing))
            if key in seen:
                continue
            seen.add(key)
            unique_blocks.append(f"## Auto-Prompt: {cname} ({ctx_tag}) — missing {missing}\n```text\n{txt}\n```\n")
        if args.emit_prompts:
            with open(args.emit_prompts, "w", encoding="utf-8") as f:
                f.write("\n".join(unique_blocks))
            print(f"SAVED MISSING SPRITE PROMPTS -> {args.emit_prompts}")
        else:
            print("\n=== PROACTIVE MISSING SPRITE GENERATION PROMPTS ===")
            print("\n".join(unique_blocks))

    if errors:
        print(f"SPRITE & CONTINUITY AUDIT FAILED ({len(errors)} issue(s)):")
        for e in errors:
            print("  ERROR:", e)
        sys.exit(1)
    print(f"SPRITE & CONTINUITY AUDIT PASSED for '{manifest.get('episode', '?')}'.")


if __name__ == "__main__":
    main()
