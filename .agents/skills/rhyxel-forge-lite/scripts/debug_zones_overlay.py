#!/usr/bin/env python3
"""
debug_zones_overlay.py — Visual QA overlay generator for rhyxel-forge-lite backgrounds.
Draws walkable polygons (green), solid colliders (red), behind-counter occluded zones (cyan),
occluder foreground masks (amber dashed), living props (gold), and sample character height bars.
"""
import argparse, json
from PIL import Image, ImageDraw

RACE_SCALE = {
    'human': 1.00,
    'elf': 1.04,
    'dwarf': 0.72,
    'child': 0.68,
    'golem': 1.18,
    'dragon': 2.35,
}


def _point_in_poly(x, y, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bg', required=True, help='Path to background image')
    ap.add_argument('--zones', required=True, help='Path to bg_zones_*.json')
    ap.add_argument('--out', required=True, help='Output debug JPEG path')
    ap.add_argument('--tests', default='', help='Optional JSON list of {name,race,x,y,behindZoneId?}')
    ap.add_argument('--routes', default='', help='Optional JSON file of [{id,points}] routes to overlay')
    args = ap.parse_args()

    cfg = json.load(open(args.zones))
    im = Image.open(args.bg).convert('RGBA').resize((1080, 1920), Image.Resampling.LANCZOS)
    ov = Image.new('RGBA', (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # Walkable polygon (green)
    wp = [tuple(p) for p in cfg.get('walkable_poly', [])]
    if len(wp) >= 3:
        d.polygon(wp, fill=(40, 220, 100, 62), outline=(80, 255, 130, 230), width=4)
        d.text((wp[0][0] + 10, wp[0][1] + 10), 'WALKABLE FLOOR', fill=(120, 255, 160, 255))

    # Solid colliders (red)
    for c in cfg.get('colliders', []):
        cp = [tuple(p) for p in c.get('poly', [])]
        if len(cp) >= 3:
            d.polygon(cp, fill=(255, 50, 50, 72), outline=(255, 90, 90, 240), width=3)
            cx = sum(p[0] for p in cp) / len(cp)
            cy = sum(p[1] for p in cp) / len(cp)
            d.text((cx - 45, cy - 8), f"BLOCK: {c.get('id', '?')}", fill=(255, 220, 220, 255))

    # Special behind-counter zones (cyan) + occluder mask (amber)
    for zid, z in cfg.get('special_zones', {}).items():
        zp = [tuple(p) for p in z.get('poly', [])]
        if len(zp) >= 3:
            d.polygon(zp, fill=(40, 200, 255, 70), outline=(100, 230, 255, 240), width=3)
            cx = sum(p[0] for p in zp) / len(zp)
            cy = sum(p[1] for p in zp) / len(zp)
            d.text((cx - 50, cy - 10), f"ZONE: {zid}", fill=(180, 245, 255, 255))
        op = [tuple(p) for p in z.get('occluder_poly', [])]
        if len(op) >= 3:
            d.polygon(op, fill=(255, 190, 40, 55), outline=(255, 210, 60, 255), width=4)
            cx = sum(p[0] for p in op) / len(op)
            cy = sum(p[1] for p in op) / len(op)
            d.text((cx - 60, cy + 12), f"OCCLUDER: {zid}", fill=(255, 240, 160, 255))


    # Foreground furniture occluders (amber polygon + horizontal baseY guide)
    for occ in cfg.get('foreground_occluders', []):
        op = [tuple(p) for p in occ.get('occluder_poly', [])]
        if len(op) >= 3:
            d.polygon(op, fill=(255, 175, 40, 62), outline=(255, 200, 50, 255), width=4)
            by = occ.get('baseY')
            if isinstance(by, (int, float)):
                xs = [p[0] for p in op]
                d.line([(min(xs) - 20, by), (max(xs) + 20, by)], fill=(255, 230, 80, 255), width=3)
            cx = sum(p[0] for p in op) / len(op)
            cy = sum(p[1] for p in op) / len(op)
            d.text((cx - 58, cy - 8), f"FG_OCC: {occ.get('id', '?')} y<{by}", fill=(255, 245, 180, 255))

    # Walking routes (cyan polyline + red X markers on colliding/out-of-bounds samples)
    routes = list(cfg.get('routes', []))
    if args.routes:
        routes.extend(json.load(open(args.routes)))
    wp_raw = cfg.get('walkable_poly', [])
    cols_raw = cfg.get('colliders', [])
    for r in routes:
        pts = r.get('points', [])
        if len(pts) < 2:
            continue
        pt_t = [tuple(p) for p in pts]
        d.line(pt_t, fill=(0, 240, 255, 240), width=5)
        for i in range(len(pts) - 1):
            x0, y0 = float(pts[i][0]), float(pts[i][1])
            x1, y1 = float(pts[i+1][0]), float(pts[i+1][1])
            dist = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
            n = max(1, int(dist / 16.0) + 1)
            for k in range(n + 1):
                u = k / n
                sx, sy = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u
                bad = False
                if wp_raw and not r.get('allowZoneId') and not _point_in_poly(sx, sy, wp_raw):
                    bad = True
                if not r.get('allowZoneId'):
                    for c in cols_raw:
                        if c.get('poly') and _point_in_poly(sx, sy, c['poly']):
                            bad = True
                            break
                if bad:
                    d.line([(sx - 9, sy - 9), (sx + 9, sy + 9)], fill=(255, 0, 40, 255), width=4)
                    d.line([(sx - 9, sy + 9), (sx + 9, sy - 9)], fill=(255, 0, 40, 255), width=4)
        d.ellipse([pt_t[0][0] - 8, pt_t[0][1] - 8, pt_t[0][0] + 8, pt_t[0][1] + 8], fill=(0, 255, 160, 255), outline=(0, 0, 0, 255), width=2)
        d.text((pt_t[0][0] + 10, pt_t[0][1] - 12), f"START:{r.get('id','?')}", fill=(0, 255, 200, 255))

    # Living props (gold markers)
    for p in cfg.get('living_props', []):
        if 'x' in p and 'y' in p:
            x, y = p['x'], p['y']
            d.ellipse([x - 12, y - 12, x + 12, y + 12], fill=(255, 220, 60, 220), outline=(0, 0, 0, 220), width=2)
            d.text((x + 16, y - 8), p.get('type', 'prop'), fill=(255, 240, 150, 255))

    # Test character markers with race-scaled height bars
    base_h = cfg.get('base_human_height_px', 235)
    tests = json.loads(args.tests) if args.tests else cfg.get('sample_actors', [])
    for a in tests:
        x, y = a['x'], a['y']
        h = int(base_h * RACE_SCALE.get(a.get('race', 'human'), 1.0))
        d.line([(x, y), (x, y - h)], fill=(255, 255, 255, 255), width=4)
        d.ellipse([x - 10, y - 10, x + 10, y + 10], fill=(255, 255, 0, 255), outline=(0, 0, 0, 255), width=3)
        d.rectangle([x - 62, y - h - 26, x + 62, y - h - 4], fill=(0, 0, 0, 210))
        d.text((x - 56, y - h - 22), f"{a['name']} ({a.get('race','human')})", fill=(255, 255, 180, 255))

    out = Image.alpha_composite(im, ov).convert('RGB')
    out.save(args.out, quality=92)
    print(f'SAVED DEBUG OVERLAY: {args.out}')

if __name__ == '__main__':
    main()
