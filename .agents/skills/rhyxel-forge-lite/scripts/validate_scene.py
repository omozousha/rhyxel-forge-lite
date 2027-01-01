#!/usr/bin/env python3
"""
validate_scene.py — Hard Pre-Render Spatial, Furniture-Scale, Motion & Anime Freeze QA Gate
for rhyxel-forge-lite (v4.1).

Fails (exit code 1) if:
- Any character keyframe stands outside walkable_poly or intersects solid furniture colliders.
- Any behindZoneId lacks an occluder_poly mask.
- Any actor violates race height scale ratios (supports both heightPx and height_px).
- Any furniture prop in prop_reference_heights is wildly out of proportion relative to
  base_human_height_px (e.g., character taller than a door, giant table, miniature counter).
- Any deliberate_impact_freezes interval falls outside 0.15s–0.65s.
- Any HTML scene contains frozen static sprite calls.
"""
import argparse, json, re, sys

RACE_SCALE = {
    'human': 1.00,
    'elf': 1.04,
    'dwarf': 0.72,
    'child': 0.68,
    'goblin': 0.65,
    'golem': 1.18,
    'dragon': 2.35,
}

# Realistic architectural & furniture height ratios relative to 1.00x human height (1.72m baseline)
PROP_SCALE_RANGES = {
    'door':              (1.12, 1.45),
    'table':             (0.36, 0.56),
    'chair_seat':        (0.22, 0.36),
    'stool':             (0.22, 0.36),
    'counter':           (0.48, 0.72),
    'barrel':            (0.40, 0.65),
    'crate':             (0.28, 0.55),
    'fireplace_opening': (0.42, 0.80),
    'bed_length':        (0.95, 1.35),
    'window_height':     (0.45, 0.90),
}

def point_in_poly(x, y, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside

def check_actors(actors, cfg, base_h=None, scale_tol=0.10):
    errors = []
    wp = cfg.get('walkable_poly', [])
    colliders = cfg.get('colliders', [])
    szones = cfg.get('special_zones', {})
    base_h = base_h or cfg.get('base_human_height_px', 235)

    for a in actors:
        name = a.get('name', '?')
        x, y = float(a['x']), float(a['y'])
        zone_id = a.get('behindZoneId')
        race = a.get('race', 'human')

        if zone_id:
            if zone_id not in szones:
                errors.append(f"[ZONE] {name} references unknown behindZoneId='{zone_id}'")
            else:
                z = szones[zone_id]
                if not point_in_poly(x, y, z.get('poly', [])):
                    errors.append(f"[BOUNDS] {name} ({x:.0f},{y:.0f}) outside special zone '{zone_id}'")
                if len(z.get('occluder_poly', [])) < 3:
                    errors.append(f"[OCCLUDER] Special zone '{zone_id}' missing occluder_poly for {name}")
        else:
            if wp and not point_in_poly(x, y, wp):
                errors.append(f"[BOUNDS] {name} ({x:.0f},{y:.0f}) is OUTSIDE walkable floor polygon")
            for c in colliders:
                if c.get('poly') and point_in_poly(x, y, c['poly']):
                    errors.append(f"[COLLISION] {name} ({x:.0f},{y:.0f}) stands ON/INSIDE solid collider '{c.get('id')}'")

        h_val = a.get('heightPx', a.get('height_px'))
        if h_val is not None and race in RACE_SCALE:
            expected = base_h * RACE_SCALE[race]
            actual = float(h_val)
            ratio = actual / expected
            if abs(ratio - 1.0) > scale_tol:
                errors.append(f"[SCALE] {name} ({race}) height={actual:.0f}px vs expected={expected:.0f}px (off by {(ratio-1)*100:+.1f}%)")

    floor_actors = [a for a in actors if not a.get('behindZoneId')]
    for i in range(len(floor_actors)):
        for j in range(i + 1, len(floor_actors)):
            a, b = floor_actors[i], floor_actors[j]
            if a.get('scene') != b.get('scene'):
                continue
            dist = ((a['x'] - b['x']) ** 2 + (a['y'] - b['y']) ** 2) ** 0.5
            min_sep = min(a.get('minSep', 92), b.get('minSep', 92))
            if dist < min_sep:
                errors.append(f"[OVERLAP] {a['name']} & {b['name']} too close in scene '{a.get('scene')}': {dist:.0f}px < {min_sep}px")
    return errors

def check_prop_scales(cfg, base_h=None):
    errors = []
    warnings = []
    props = cfg.get('prop_reference_heights', {})
    base_h = float(base_h or cfg.get('base_human_height_px', 235))
    shot_type = cfg.get('shot_type', 'interior_isometric')
    if not props:
        if shot_type in ('foreground_closeup', 'wide_landscape'):
            print(f"  INFO: [PROP_SCALE] Skipping strict prop ratio requirement for shot_type='{shot_type}'.")
            return errors, warnings
        warnings.append("[PROP_SCALE] No prop_reference_heights declared in bg_zones JSON (add door/table/chair/counter px heights, or set shot_type='foreground_closeup'/'wide_landscape').")
        return errors, warnings

    for prop, px in props.items():
        if prop in PROP_SCALE_RANGES:
            lo, hi = PROP_SCALE_RANGES[prop]
            ratio = float(px) / base_h
            if ratio < lo or ratio > hi:
                ideal_lo = int(round(base_h * lo))
                ideal_hi = int(round(base_h * hi))
                rec_human = int(round(float(px) / ((lo + hi) / 2.0)))
                errors.append(
                    f"[PROP_SCALE] '{prop}' height={px}px is {ratio:.2f}x human({base_h:.0f}px), "
                    f"expected {lo:.2f}x–{hi:.2f}x ({ideal_lo}–{ideal_hi}px). "
                    f"Suggested base_human_height_px≈{rec_human}px for this background."
                )
    return errors, warnings

def check_impact_freezes(manifest_data):
    errors = []
    freezes = manifest_data.get('deliberate_impact_freezes', []) if isinstance(manifest_data, dict) else []
    for rng in freezes:
        if not (isinstance(rng, list) and len(rng) == 2):
            errors.append(f"[IMPACT_FREEZE] Invalid interval format: {rng} (expected [start_s, end_s])")
            continue
        dur = float(rng[1]) - float(rng[0])
        if dur < 0.15 or dur > 0.65:
            errors.append(f"[IMPACT_FREEZE] Interval {rng} duration={dur:.2f}s out of anime range (0.15s–0.65s)")
    return errors

def check_html_motion(html_path):
    text = open(html_path, encoding='utf-8').read()
    static_hits = re.findall(r'draw(?:Sprite|Sheet|Char)\([^)]*,\s*[0-3]\s*,\s*[0-3]\s*(?:,|\))', text)
    return static_hits


def check_foreground_occluders(cfg):
    errors = []
    for idx, occ in enumerate(cfg.get('foreground_occluders', [])):
        oid = occ.get('id', f'occ_{idx}')
        if not isinstance(occ.get('baseY'), (int, float)):
            errors.append(f"[OCCLUDER] foreground_occluders['{oid}'] missing numeric 'baseY'")
        if len(occ.get('occluder_poly', [])) < 3:
            errors.append(f"[OCCLUDER] foreground_occluders['{oid}'] needs >=3 points in 'occluder_poly'")
    return errors

def extract_html_routes(html_path):
    """Best-effort extractor for literal followRoute([[x,y], ...], ...) arrays in scene HTML."""
    text = open(html_path, encoding='utf-8').read()
    found = []
    for i, m in enumerate(re.finditer(r'followRoute\s*\(\s*(\[\s*\[.*?\]\s*\])', text, flags=re.S)):
        raw = m.group(1)
        try:
            pts = json.loads(raw)
            if isinstance(pts, list) and len(pts) >= 2 and all(isinstance(pt, list) and len(pt) == 2 for pt in pts):
                found.append({'id': f'html_route_{i+1}', 'points': pts})
        except Exception:
            pass
    return found

def check_routes(routes, cfg, step_px=14.0):
    """Sample every walking route segment every step_px and fail if any point leaves walkable_poly or enters a collider."""
    errors = []
    wp = cfg.get('walkable_poly', [])
    colliders = cfg.get('colliders', [])
    szones = cfg.get('special_zones', {})
    for r in routes:
        rid = r.get('id', '?')
        pts = r.get('points', [])
        zone_id = r.get('allowZoneId')
        active_wp = szones[zone_id].get('poly', wp) if (zone_id and zone_id in szones) else wp
        if zone_id and zone_id not in szones:
            errors.append(f"[ROUTE_ZONE] Unknown zone '{zone_id}' for route '{rid}'")
        if len(pts) < 2:
            errors.append(f"[ROUTE_POINTS] Route '{rid}' requires at least two points")
            continue
        hit_bounds = False
        hit_cols = set()
        for i in range(len(pts) - 1):
            x0, y0 = float(pts[i][0]), float(pts[i][1])
            x1, y1 = float(pts[i+1][0]), float(pts[i+1][1])
            dist = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
            n = max(1, int(dist / step_px) + 1)
            for k in range(n + 1):
                u = k / n
                x = x0 + (x1 - x0) * u
                y = y0 + (y1 - y0) * u
                if not hit_bounds and active_wp and not point_in_poly(x, y, active_wp):
                    errors.append(f"[ROUTE_BOUNDS] Route '{rid}' exits walkable_poly at ({x:.0f},{y:.0f}) on segment {i}->{i+1}")
                    hit_bounds = True
                if not zone_id:
                    for c in colliders:
                        cid = c.get('id', '?')
                        if cid not in hit_cols and c.get('poly') and point_in_poly(x, y, c['poly']):
                            errors.append(f"[ROUTE_COLLISION] Route '{rid}' walks THROUGH collider '{cid}' at ({x:.0f},{y:.0f}) on segment {i}->{i+1}")
                            hit_cols.add(cid)
    return errors

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zones', required=True, help='Path to bg_zones_*.json')
    ap.add_argument('--actors', default='', help='Optional JSON file of actor keyframes; defaults to sample_actors in zones JSON')
    ap.add_argument('--manifest', default='', help='Optional episode manifest JSON with deliberate_impact_freezes')
    ap.add_argument('--html', default='', help='Optional episode HTML to audit for frozen sprite calls')
    ap.add_argument('--strict-props', action='store_true', help='Fail if prop_reference_heights is missing')
    ap.add_argument('--routes', default='', help='Optional JSON file of [{id,points,allowZoneId?}] walking routes to sweep against colliders')
    ap.add_argument('--motion-only-html', action='store_true', help='Routes supplied separately by the multi-zone pipeline')
    args = ap.parse_args()

    cfg = json.load(open(args.zones))
    actors = json.load(open(args.actors)) if args.actors else cfg.get('sample_actors', [])
    errors = check_actors(actors, cfg)
    errors.extend(check_foreground_occluders(cfg))

    routes = list(cfg.get('routes', []))
    if args.routes:
        loaded = json.load(open(args.routes))
        routes.extend(loaded if isinstance(loaded, list) else [loaded])
    if args.html and not args.motion_only_html:
        routes.extend(extract_html_routes(args.html))
    if routes:
        errors.extend(check_routes(routes, cfg))

    p_errs, p_warns = check_prop_scales(cfg)
    errors.extend(p_errs)
    for w in p_warns:
        if args.strict_props:
            errors.append(w)
        else:
            print("  WARN:", w)

    if args.manifest:
        mdata = json.load(open(args.manifest))
        errors.extend(check_impact_freezes(mdata))

    if args.html:
        frozen = check_html_motion(args.html)
        if frozen:
            errors.append(f"[MOTION] Found {len(frozen)} potentially frozen static sprite call(s) in {args.html}: {frozen[:3]}")

    if errors:
        print(f"QA GATE FAILED ({len(errors)} issue(s)):")
        for e in errors:
            print("  -", e)
        sys.exit(1)
    else:
        print(f"QA GATE PASSED: {len(actors)} actor position(s) + {len(routes)} route(s) + prop ratios verified against {args.zones}.")

if __name__ == '__main__':
    main()
