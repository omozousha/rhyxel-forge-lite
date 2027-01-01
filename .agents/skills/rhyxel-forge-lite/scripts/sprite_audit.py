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
    args = ap.parse_args()

    series_cfg = json.load(open(args.series, encoding="utf-8"))
    manifest = json.load(open(args.manifest, encoding="utf-8"))

    errors, warnings, prompts = audit_episode(series_cfg, manifest, asset_root=args.asset_root)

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
