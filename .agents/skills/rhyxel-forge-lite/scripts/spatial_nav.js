/**
 * spatial_nav.js — v3 Runtime Spatial Navigation, Depth Sorting, Occlusion,
 * Pre-Baked Living Background Engine & Anime Action FX Engine.
 * Part of rhyxel-forge-lite production system (1080x1920 canonical coordinates).
 */

export const RACE_SCALE = {
  human: 1.00,
  elf: 1.04,
  dwarf: 0.72,
  child: 0.68,
  goblin: 0.65,
  golem: 1.18,
  dragon: 2.35,
};

export const RIM_COLORS = {
  gold:   { inner: 'rgba(255,220,105,0.62)', mid: 'rgba(255,175,45,0.28)', outer: 'rgba(255,140,10,0)' },
  cyan:   { inner: 'rgba(115,240,255,0.62)', mid: 'rgba(40,185,255,0.28)', outer: 'rgba(20,110,255,0)' },
  purple: { inner: 'rgba(205,130,255,0.62)', mid: 'rgba(140,65,255,0.28)', outer: 'rgba(90,20,220,0)' },
  white:  { inner: 'rgba(255,255,255,0.68)', mid: 'rgba(220,238,255,0.30)', outer: 'rgba(180,215,255,0)' },
};

// --- Fase 1.1: Pre-Baked Offscreen Glow Sprite Cache ---
const _glowCache = new Map();

function _createOffscreenCanvas(size) {
  if (typeof OffscreenCanvas !== 'undefined') return new OffscreenCanvas(size, size);
  if (typeof document !== 'undefined') {
    const c = document.createElement('canvas');
    c.width = size;
    c.height = size;
    return c;
  }
  return null;
}

export function getGlowSprite(key, inner, mid, outer, size = 256) {
  const cacheKey = `${key}_${size}`;
  if (_glowCache.has(cacheKey)) return _glowCache.get(cacheKey);
  const canvas = _createOffscreenCanvas(size);
  if (!canvas) return null;
  const gctx = canvas.getContext('2d');
  const half = size / 2;
  const grad = gctx.createRadialGradient(half, half, 2, half, half, half);
  grad.addColorStop(0, inner);
  grad.addColorStop(0.45, mid);
  grad.addColorStop(1, outer);
  gctx.fillStyle = grad;
  gctx.fillRect(0, 0, size, size);
  _glowCache.set(cacheKey, canvas);
  return canvas;
}

/**
 * Call once during scene loadAll() to pre-bake all radial glow sprites.
 * Eliminates per-frame ctx.createRadialGradient() overhead in Chromium renders.
 */
export function initGlowCache() {
  getGlowSprite('lantern', 'rgba(255,224,130,0.50)', 'rgba(255,150,50,0.22)', 'rgba(255,120,20,0)', 256);
  getGlowSprite('fireplace', 'rgba(255,195,90,0.52)', 'rgba(255,105,30,0.24)', 'rgba(255,60,0,0)', 320);
  getGlowSprite('rune_circle', 'rgba(110,220,255,0.28)', 'rgba(80,170,255,0.12)', 'rgba(80,170,255,0)', 256);
  getGlowSprite('crystal_glow', 'rgba(120,240,255,0.48)', 'rgba(60,140,255,0.18)', 'rgba(60,140,255,0)', 256);
  for (const [name, c] of Object.entries(RIM_COLORS)) {
    getGlowSprite(`rim_${name}`, c.inner, c.mid, c.outer, 256);
  }
}

export function pointInPoly(x, y, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1];
    const xj = poly[j][0], yj = poly[j][1];
    const intersect = ((yi > y) !== (yj > y)) &&
      (x < (xj - xi) * (y - yi) / ((yj - yi) || 1e-9) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

function closestPointOnSegment(px, py, ax, ay, bx, by) {
  const dx = bx - ax, dy = by - ay;
  const lenSq = dx * dx + dy * dy;
  if (lenSq < 1e-9) return [ax, ay];
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lenSq));
  return [ax + t * dx, ay + t * dy];
}

export function nearestPointOnPolyEdge(px, py, poly) {
  let best = [px, py], bestD = Infinity;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i];
    const b = poly[(i + 1) % poly.length];
    const q = closestPointOnSegment(px, py, a[0], a[1], b[0], b[1]);
    const d = Math.hypot(px - q[0], py - q[1]);
    if (d < bestD) { bestD = d; best = q; }
  }
  return best;
}

/**
 * Clamp foot (x, y) to stay inside walkable_poly and outside all solid colliders.
 * Use { allowZoneId: 'behind_counter' } for NPCs stationed behind a masked counter.
 */
export function enforceSpatialBounds(x, y, bgConfig, opts = {}) {
  const poly = opts.allowZoneId
    ? (bgConfig.special_zones?.[opts.allowZoneId]?.poly || bgConfig.walkable_poly)
    : bgConfig.walkable_poly;

  let fx = x, fy = y;
  if (poly && poly.length >= 3 && !pointInPoly(fx, fy, poly)) {
    [fx, fy] = nearestPointOnPolyEdge(fx, fy, poly);
  }
  if (!opts.allowZoneId && Array.isArray(bgConfig.colliders)) {
    for (const c of bgConfig.colliders) {
      if (c.poly && pointInPoly(fx, fy, c.poly)) {
        const [ex, ey] = nearestPointOnPolyEdge(fx, fy, c.poly);
        const vx = ex - fx, vy = ey - fy;
        const n = Math.hypot(vx, vy) || 1;
        fx = ex + (vx / n) * 4;
        fy = ey + (vy / n) * 4;
      }
    }
  }
  return [fx, fy];
}

/**
 * Arc-length interpolated route follower for stairs, doors, bridges, and halls.
 */
export function followRoute(points, progress) {
  if (!points || points.length === 0) return [0, 0];
  if (points.length === 1) return points[0];
  const p = Math.max(0, Math.min(1, progress));
  const segs = [];
  let total = 0;
  for (let i = 0; i < points.length - 1; i++) {
    const len = Math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]);
    segs.push(len);
    total += len;
  }
  let target = p * total;
  for (let i = 0; i < segs.length; i++) {
    if (target <= segs[i] || i === segs.length - 1) {
      const u = segs[i] > 1e-6 ? target / segs[i] : 0;
      return [
        points[i][0] + (points[i + 1][0] - points[i][0]) * u,
        points[i][1] + (points[i + 1][1] - points[i][1]) * u,
      ];
    }
    target -= segs[i];
  }
  return points[points.length - 1];
}

/**
 * Render animated living environmental layers using pre-baked glow sprites.
 */
export function drawLivingProps(ctx, bgConfig, t) {
  const props = bgConfig.living_props || [];
  ctx.save();
  for (const p of props) {
    if (p.type === 'lantern' || p.type === 'torch') {
      const flick = 0.85 + 0.15 * Math.sin(t * 7.3 + (p.phase || 0)) * Math.cos(t * 11.1 + (p.phase || 0) * 0.7);
      const r = (p.radius || 95) * flick;
      const sprite = getGlowSprite('lantern', 'rgba(255,224,130,0.50)', 'rgba(255,150,50,0.22)', 'rgba(255,120,20,0)', 256);
      ctx.globalCompositeOperation = 'screen';
      ctx.globalAlpha = 0.84 * flick;
      if (sprite) ctx.drawImage(sprite, p.x - r, p.y - r, r * 2, r * 2);
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = 'source-over';
      const fh = 6 + 4 * flick;
      ctx.fillStyle = 'rgba(255, 240, 170, 0.9)';
      ctx.beginPath();
      ctx.ellipse(p.x + Math.sin(t * 14 + (p.phase || 0)) * 1.4, p.y, 3.2, fh * 0.55, 0, 0, Math.PI * 2);
      ctx.fill();
    } else if (p.type === 'fireplace') {
      const flick = 0.88 + 0.12 * Math.sin(t * 9.2 + (p.phase || 0));
      const r = (p.radius || 170) * flick;
      const sprite = getGlowSprite('fireplace', 'rgba(255,195,90,0.52)', 'rgba(255,105,30,0.24)', 'rgba(255,60,0,0)', 320);
      ctx.globalCompositeOperation = 'screen';
      ctx.globalAlpha = 0.88 * flick;
      if (sprite) ctx.drawImage(sprite, p.x - r, p.y - r, r * 2, r * 2);
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = 'source-over';
      for (let i = 0; i < (p.embers || 8); i++) {
        const life = ((t * 0.55 + i * 0.19) % 1);
        const ex = p.x + Math.sin(life * 8 + i * 2.1) * 18;
        const ey = p.y - life * 72;
        ctx.fillStyle = `rgba(255, ${180 + Math.floor((1 - life) * 70)}, 70, ${(1 - life) * 0.85})`;
        ctx.fillRect(ex - 2, ey - 2, 4, 4);
      }
    } else if (p.type === 'rune_circle') {
      const pulse = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 2.1 + (p.phase || 0)));
      const rx = p.rx || 110, ry = p.ry || 55;
      const sprite = getGlowSprite('rune_circle', 'rgba(110,220,255,0.28)', 'rgba(80,170,255,0.12)', 'rgba(80,170,255,0)', 256);
      ctx.globalCompositeOperation = 'screen';
      ctx.globalAlpha = 0.78 * pulse;
      if (sprite) ctx.drawImage(sprite, p.x - rx, p.y - ry, rx * 2, ry * 2);
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = 'source-over';
    } else if (p.type === 'crystal_glow') {
      const pulse = 0.6 + 0.4 * Math.sin(t * 3.0 + (p.phase || 0));
      const r = (p.radius || 80) * (0.9 + 0.1 * pulse);
      const sprite = getGlowSprite('crystal_glow', 'rgba(120,240,255,0.48)', 'rgba(60,140,255,0.18)', 'rgba(60,140,255,0)', 256);
      ctx.globalCompositeOperation = 'screen';
      ctx.globalAlpha = 0.86 * pulse;
      if (sprite) ctx.drawImage(sprite, p.x - r, p.y - r, r * 2, r * 2);
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = 'source-over';
    } else if (p.type === 'dust_motes') {
      const count = p.count || 26;
      const [minX, minY, maxX, maxY] = p.bounds || [60, 200, 1020, 1500];
      for (let i = 0; i < count; i++) {
        const seed = i * 97.31;
        const dx = minX + ((seed * 13.7 + t * (6 + (i % 5) * 2)) % (maxX - minX));
        const dy = minY + ((seed * 7.1 + Math.sin(t * 0.7 + i) * 28 + (maxY - minY) * 0.5) % (maxY - minY));
        const a = 0.18 + 0.35 * (0.5 + 0.5 * Math.sin(t * 2.3 + seed));
        ctx.fillStyle = `rgba(${p.color || '255,232,175'}, ${a})`;
        const sz = (i % 3 === 0) ? 4 : 3;
        ctx.fillRect(dx, dy, sz, sz);
      }
    }
  }
  ctx.restore();
}

/**
 * Draw a character standing behind an isometric counter/railing by clipping the sprite
 * below a polygon mask (even-odd rule).
 */
export function drawOccludedBehindCounter(ctx, drawFn, occluderPoly) {
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, 1080, 1920);
  if (occluderPoly && occluderPoly.length >= 3) {
    ctx.moveTo(occluderPoly[0][0], occluderPoly[0][1]);
    for (let i = 1; i < occluderPoly.length; i++) {
      ctx.lineTo(occluderPoly[i][0], occluderPoly[i][1]);
    }
    ctx.closePath();
  }
  ctx.clip('evenodd');
  drawFn();
  ctx.restore();
}

/**
 * Depth-sort actors strictly by footY (ascending = further back drawn first).
 */

function _isPointWalkable(x, y, bgConfig, clearance = 0) {
  const wp = bgConfig.walkable_poly;
  if (wp && wp.length >= 3 && !pointInPoly(x, y, wp)) return false;
  const cols = bgConfig.colliders || [];
  for (const c of cols) {
    if (!c.poly || c.poly.length < 3) continue;
    if (pointInPoly(x, y, c.poly)) return false;
    if (clearance > 0) {
      const [ex, ey] = nearestPointOnPolyEdge(x, y, c.poly);
      if (Math.hypot(x - ex, y - ey) < clearance) return false;
    }
  }
  return true;
}

function _segmentClear(a, b, bgConfig, clearance = 0, step = 12) {
  const dist = Math.hypot(b[0] - a[0], b[1] - a[1]);
  const n = Math.max(1, Math.ceil(dist / step));
  for (let i = 0; i <= n; i++) {
    const u = i / n;
    const x = a[0] + (b[0] - a[0]) * u;
    const y = a[1] + (b[1] - a[1]) * u;
    if (!_isPointWalkable(x, y, bgConfig, clearance)) return false;
  }
  return true;
}

/**
 * Grid A* pathfinder that routes smoothly AROUND solid colliders (benches, tables, pillars)
 * inside walkable_poly. Returns an array of [x, y] waypoints ready for followRoute().
 * opts: { cellSize=24, clearance=10, width=1080, height=1920 }
 */
export function findPath(start, goal, bgConfig, opts = {}) {
  const cell = opts.cellSize || 24;
  const clearance = opts.clearance ?? 10;
  const W = opts.width || 1080;
  const H = opts.height || 1920;

  const s = enforceSpatialBounds(start[0], start[1], bgConfig);
  const g = enforceSpatialBounds(goal[0], goal[1], bgConfig);
  if (_segmentClear(s, g, bgConfig, clearance)) return [s, g];

  const cols = Math.ceil(W / cell);
  const rows = Math.ceil(H / cell);
  const toCell = ([x, y]) => [
    Math.max(0, Math.min(cols - 1, Math.floor(x / cell))),
    Math.max(0, Math.min(rows - 1, Math.floor(y / cell))),
  ];
  const toWorld = (cx, cy) => [cx * cell + cell / 2, cy * cell + cell / 2];

  const [sx, sy] = toCell(s);
  const [gx, gy] = toCell(g);
  const key = (cx, cy) => cy * cols + cx;

  const open = [{ cx: sx, cy: sy, g: 0, f: Math.hypot(gx - sx, gy - sy) }];
  const gScore = new Map([[key(sx, sy), 0]]);
  const cameFrom = new Map();
  const closed = new Set();
  const dirs = [
    [1, 0, 1], [-1, 0, 1], [0, 1, 1], [0, -1, 1],
    [1, 1, 1.414], [-1, 1, 1.414], [1, -1, 1.414], [-1, -1, 1.414],
  ];

  let found = null;
  let guard = 0;
  while (open.length > 0 && guard++ < 15000) {
    let bestIdx = 0;
    for (let i = 1; i < open.length; i++) {
      if (open[i].f < open[bestIdx].f) bestIdx = i;
    }
    const cur = open.splice(bestIdx, 1)[0];
    const ck = key(cur.cx, cur.cy);
    if (closed.has(ck)) continue;
    closed.add(ck);

    if (cur.cx === gx && cur.cy === gy) {
      found = cur;
      break;
    }
    for (const [dx, dy, cost] of dirs) {
      const nx = cur.cx + dx, ny = cur.cy + dy;
      if (nx < 0 || nx >= cols || ny < 0 || ny >= rows) continue;
      const nk = key(nx, ny);
      if (closed.has(nk)) continue;
      const [wx, wy] = toWorld(nx, ny);
      if (!((nx === gx && ny === gy) || _isPointWalkable(wx, wy, bgConfig, clearance))) continue;
      const ng = cur.g + cost;
      if (ng < (gScore.get(nk) ?? Infinity)) {
        gScore.set(nk, ng);
        cameFrom.set(nk, ck);
        open.push({ cx: nx, cy: ny, g: ng, f: ng + Math.hypot(gx - nx, gy - ny) });
      }
    }
  }

  if (!found) return [s, g];

  const raw = [];
  let curKey = key(found.cx, found.cy);
  const startKey = key(sx, sy);
  while (curKey !== undefined && curKey !== startKey) {
    const cy = Math.floor(curKey / cols);
    const cx = curKey % cols;
    raw.push(toWorld(cx, cy));
    curKey = cameFrom.get(curKey);
  }
  raw.reverse();
  const full = [s, ...raw, g];

  // String-pull smoothing so motion stays natural without zig-zags
  const smooth = [full[0]];
  let i = 0;
  while (i < full.length - 1) {
    let j = full.length - 1;
    while (j > i + 1 && !_segmentClear(full[i], full[j], bgConfig, clearance)) {
      j--;
    }
    smooth.push(full[j]);
    i = j;
  }
  return smooth;
}

export function drawDepthSorted(ctx, actors, bgConfig) {
  const sorted = [...actors].sort((a, b) => a.footY - b.footY);
  const fgOcc = Array.isArray(bgConfig.foreground_occluders) ? bgConfig.foreground_occluders : [];
  for (const actor of sorted) {
    const polys = [];
    if (actor.behindZoneId && bgConfig.special_zones?.[actor.behindZoneId]?.occluder_poly) {
      polys.push(bgConfig.special_zones[actor.behindZoneId].occluder_poly);
    }
    // Automatically mask actors walking BEHIND mid-room furniture (bench/table/railing)
    for (const occ of fgOcc) {
      if (typeof occ.baseY === 'number' && actor.footY < occ.baseY && Array.isArray(occ.occluder_poly) && occ.occluder_poly.length >= 3) {
        polys.push(occ.occluder_poly);
      }
    }
    if (polys.length > 0) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, 1080, 1920);
      for (const poly of polys) {
        ctx.moveTo(poly[0][0], poly[0][1]);
        for (let i = 1; i < poly.length; i++) ctx.lineTo(poly[i][0], poly[i][1]);
        ctx.closePath();
      }
      ctx.clip('evenodd');
      actor.draw();
      ctx.restore();
    } else {
      actor.draw();
    }
  }
}

// =====================================================================
// Fase 5: Anime Action Engine FX (adapted from 08-anime-action)
// =====================================================================

/**
 * Returns true if current timestamp t lies inside any registered
 * deliberate_impact_freezes interval [[start_s, end_s], ...].
 */
export function isImpactFreeze(t, freezeRanges = []) {
  for (const range of freezeRanges) {
    if (Array.isArray(range) && range.length >= 2 && t >= range[0] && t <= range[1]) {
      return true;
    }
  }
  return false;
}

/**
 * Compute damped camera shake offset [dx, dy] during heavy impacts.
 */
export function cameraShake(t, startT, duration = 0.28, intensity = 16) {
  const elapsed = t - startT;
  if (elapsed < 0 || elapsed > duration) return [0, 0];
  const decay = 1 - elapsed / duration;
  const amp = intensity * decay * decay;
  return [
    Math.sin(t * 97.3) * amp,
    Math.cos(t * 113.7) * amp,
  ];
}

/**
 * Draw perspective radial anime speed lines converging around (cx, cy).
 */
export function drawSpeedLines(ctx, cx, cy, intensity = 0.75, color = 'rgba(255,255,255,0.68)', t = 0, opts = {}) {
  const count = opts.count || 34;
  const innerR = opts.innerR || 220;
  const outerR = opts.outerR || 1280;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.globalAlpha = Math.max(0, Math.min(1, intensity));
  for (let i = 0; i < count; i++) {
    const jitter = Math.sin(t * 28 + i * 19.3) * 0.03;
    const angle = (i / count) * Math.PI * 2 + jitter;
    const lenFactor = 0.65 + 0.35 * ((Math.sin(t * 37 + i * 7.1) + 1) * 0.5);
    const r0 = innerR + (i % 4) * 38;
    const r1 = r0 + (outerR - r0) * lenFactor;
    ctx.lineWidth = (i % 5 === 0) ? 6 : (i % 3 === 0 ? 4 : 2.5);
    ctx.beginPath();
    ctx.moveTo(cx + Math.cos(angle) * r0, cy + Math.sin(angle) * r0);
    ctx.lineTo(cx + Math.cos(angle) * r1, cy + Math.sin(angle) * r1);
    ctx.stroke();
  }
  ctx.restore();
}

/**
 * Draw crisp anime white or color flash cut (progress: 0 -> 1).
 */
export function drawImpactFlash(ctx, progress, color = '#FFFFFF') {
  if (progress <= 0 || progress >= 1) return;
  const alpha = progress < 0.25 ? progress / 0.25 : 1 - (progress - 0.25) / 0.75;
  ctx.save();
  ctx.globalAlpha = Math.max(0, Math.min(0.92, alpha * 0.92));
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, 1080, 1920);
  ctx.restore();
}

/**
 * Draw emotion-coded pre-baked rim glow behind an actor silhouette.
 * colorKey: 'gold' (heroic), 'cyan' (ominous/mystery), 'purple' (magic/royal), 'white' (holy).
 */
export function drawRimGlow(ctx, x, y, width, height, colorKey = 'gold', intensity = 0.75) {
  const c = RIM_COLORS[colorKey] || RIM_COLORS.gold;
  const sprite = getGlowSprite(`rim_${colorKey}`, c.inner, c.mid, c.outer, 256);
  if (!sprite) return;
  ctx.save();
  ctx.globalCompositeOperation = 'screen';
  ctx.globalAlpha = Math.max(0, Math.min(1, intensity));
  const rw = width * 0.95;
  const rh = height * 0.72;
  ctx.drawImage(sprite, x - rw, y - height * 0.55 - rh, rw * 2, rh * 2);
  ctx.restore();
}

/**
 * Draw a dramatic horizontal anime eye cut-in strip (power activation / shock beat).
 * progress: 0 -> 1 lifecycle (slides in, holds with highlight glint, slides out).
 */
export function drawEyeCutIn(ctx, img, progress, opts = {}) {
  if (!img || progress <= 0 || progress >= 1) return;
  const yCenter = opts.y || 760;
  const stripH = opts.height || 175;
  const accent = opts.accent || '#FFE173';
  const slide = progress < 0.16 ? progress / 0.16 : (progress > 0.84 ? (1 - progress) / 0.16 : 1);
  const w = 1080 * slide;

  ctx.save();
  ctx.fillStyle = 'rgba(8, 12, 22, 0.92)';
  ctx.fillRect(0, yCenter - stripH / 2 - 10, w, stripH + 20);
  ctx.fillStyle = accent;
  ctx.fillRect(0, yCenter - stripH / 2 - 10, w, 6);
  ctx.fillRect(0, yCenter + stripH / 2 + 4, w, 6);

  ctx.beginPath();
  ctx.rect(0, yCenter - stripH / 2, w, stripH);
  ctx.clip();
  const scale = (opts.zoom || 1.25);
  const dw = 1080 * scale;
  const dh = stripH * scale;
  ctx.drawImage(img, (1080 - dw) / 2, yCenter - dh / 2, dw, dh);

  // Subtle horizontal glint sweep
  const glintX = -200 + progress * 1500;
  ctx.fillStyle = 'rgba(255,255,255,0.28)';
  ctx.fillRect(glintX, yCenter - stripH / 2, 70, stripH);
  ctx.restore();
}

/**
 * Draw subtle manga/seinen diagonal screen-tone overlay for quiet/tense beats.
 */
export function drawScreenTone(ctx, alpha = 0.08, spacing = 18, color = '#0A1020') {
  if (alpha <= 0) return;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.globalAlpha = alpha;
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (let x = -1920; x < 1080 + 1920; x += spacing) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x + 1920, 1920);
  }
  ctx.stroke();
  ctx.restore();
}
