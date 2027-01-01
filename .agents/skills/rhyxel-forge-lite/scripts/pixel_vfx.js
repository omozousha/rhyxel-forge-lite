// pixel_vfx.js — Zero-Dither Modular Pixel VFX, Directional Rim-Light & Logical Pixel Buffer
// Non-module UMD helper for HTML5 Canvas scenes (rhyxel-forge-lite Stage 2).
// All effects are deterministic functions of time `t` for frame-exact Chromium capture.
(function (root, factory) {
  const api = factory();
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (root) root.PixelVFX = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }

  function seededRand(seed) {
    let s = (seed >>> 0) || 1;
    return () => {
      s = (s * 1664525 + 1013904223) >>> 0;
      return s / 4294967296;
    };
  }

  function makeCanvas(w, h) {
    if (typeof document !== 'undefined' && document.createElement) {
      const c = document.createElement('canvas');
      c.width = w;
      c.height = h;
      return c;
    }
    return null;
  }

  // Create a low-resolution logical pixel buffer (e.g. 360x640 or 540x960)
  // and blit it crisp nearest-neighbor onto the 1080x1920 output canvas.
  function createPixelBuffer(width, height) {
    const canvas = makeCanvas(width, height);
    if (!canvas) throw new Error('createPixelBuffer requires a browser canvas environment');
    const ctx = canvas.getContext('2d');
    ctx.imageSmoothingEnabled = false;
    return {
      canvas,
      ctx,
      width,
      height,
      clear() { ctx.clearRect(0, 0, width, height); },
      present(dstCtx, dstW, dstH) {
        dstCtx.save();
        dstCtx.imageSmoothingEnabled = false;
        dstCtx.drawImage(canvas, 0, 0, width, height, 0, 0, dstW, dstH);
        dstCtx.restore();
      }
    };
  }

  // Subtle foot-anchored landing squash-and-stretch factor [sx, sy].
  function getLandingSquash(tSinceLand, duration = 0.22, intensity = 0.10) {
    if (tSinceLand < 0 || tSinceLand >= duration || duration <= 0) return [1, 1];
    const p = tSinceLand / duration;
    const damp = Math.pow(1 - p, 2);
    const wave = Math.sin(p * Math.PI * 1.5);
    const sy = 1 - intensity * damp * wave;
    const sx = 1 / Math.max(0.7, sy);
    return [sx, sy];
  }

  // Subtle foot-anchored idle breathing squash/stretch [sx, sy].
  function getBreathingSquash(t, hz = 0.65, amplitude = 0.025) {
    const sy = 1 + Math.sin(t * Math.PI * 2 * hz) * amplitude;
    const sx = 1 / Math.max(0.85, sy);
    return [sx, sy];
  }

  // Lightweight deterministic multi-segment pixel cape/scarf trailing velocity `vx`.
  function drawCapeSway(ctx, x, y, vx, t, opts = {}) {
    const segments = Math.max(3, opts.segments || 6);
    const segH = Math.max(2, opts.segHeight || 6);
    const baseW = Math.max(4, opts.width || 16);
    const color = opts.color || '#7c3aed';
    const edgeColor = opts.edgeColor || '#3b0764';
    const drag = clamp(-vx * (opts.dragFactor || 0.08), -28, 28);
    const flutter = opts.flutter !== undefined ? opts.flutter : 2.5;

    ctx.save();
    for (let i = 0; i < segments; i++) {
      const u = i / Math.max(1, segments - 1);
      const wave = Math.sin(t * 7.5 - i * 0.9) * flutter * u;
      const sx = Math.round(x + drag * u * u + wave);
      const sy = Math.round(y + i * segH);
      const sw = Math.max(2, Math.round(baseW * (1 + u * 0.35)));
      ctx.fillStyle = edgeColor;
      ctx.fillRect(sx - (sw >> 1) - 1, sy, sw + 2, segH + 1);
      ctx.fillStyle = color;
      ctx.fillRect(sx - (sw >> 1), sy, sw, segH);
    }
    ctx.restore();
  }

  // Reusable scratch buffer cache for crisp pixel silhouette rim-light & hit-flash.
  let _scratchA = null;
  let _scratchB = null;
  function ensureScratch(w, h) {
    if (!_scratchA || _scratchA.width < w || _scratchA.height < h) {
      _scratchA = makeCanvas(Math.max(w, 64), Math.max(h, 64));
      _scratchB = makeCanvas(Math.max(w, 64), Math.max(h, 64));
    }
    const ca = _scratchA.getContext('2d');
    const cb = _scratchB.getContext('2d');
    ca.clearRect(0, 0, _scratchA.width, _scratchA.height);
    cb.clearRect(0, 0, _scratchB.width, _scratchB.height);
    return [_scratchA, ca, _scratchB, cb];
  }

  // Draw a sprite with crisp directional pixel rim-light (no shadowBlur) and optional hit-flash.
  function drawSpriteFX(ctx, img, row, col, x, y, targetH, opts = {}) {
    if (!img) return;
    const cols = opts.cols || 4;
    const rows = opts.rows || 4;
    const cw = img.width / cols;
    const ch = img.height / rows;
    const meta = opts.meta || null;
    const refH = meta && meta.refH ? meta.refH : (ch * 0.84);
    const footRatio = meta && meta.bottoms && meta.bottoms[row] !== undefined
      ? (meta.bottoms[row] / ch)
      : 0.90;
    const scale = targetH / refH;
    const dw = Math.max(1, Math.round(cw * scale));
    const dh = Math.max(1, Math.round(ch * scale));
    const sx = opts.squash ? opts.squash[0] : 1;
    const sy = opts.squash ? opts.squash[1] : 1;

    ctx.save();
    ctx.translate(Math.round(x), Math.round(y));
    if (opts.alpha !== undefined) ctx.globalAlpha = opts.alpha;
    if (opts.flip) ctx.scale(-1, 1);
    ctx.scale(sx, sy);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(img, col * cw, row * ch, cw, ch, -dw * 0.5, -dh * footRatio, dw, dh);

    const hasRim = opts.rimColor && (opts.rimAlpha === undefined || opts.rimAlpha > 0.01);
    const hasFlash = opts.flashAlpha && opts.flashAlpha > 0.01;
    if ((hasRim || hasFlash) && typeof document !== 'undefined') {
      const pad = 4;
      const bw = Math.ceil(cw) + pad * 2;
      const bh = Math.ceil(ch) + pad * 2;
      const [sa, ca, sb, cb] = ensureScratch(bw, bh);
      ca.imageSmoothingEnabled = false;
      cb.imageSmoothingEnabled = false;

      if (hasRim) {
        const dir = opts.rimDir || [-1, -1];
        const thick = Math.max(1, Math.round(opts.rimThickness || 1));
        const ox = Math.sign(dir[0]) * thick;
        const oy = Math.sign(dir[1]) * thick;

        ca.drawImage(img, col * cw, row * ch, cw, ch, pad, pad, cw, ch);
        ca.globalCompositeOperation = 'source-in';
        ca.fillStyle = opts.rimColor;
        ca.fillRect(0, 0, bw, bh);
        ca.globalCompositeOperation = 'destination-out';
        // Subtract sprite shifted opposite to the light direction -> leaves crisp lit edge only.
        ca.drawImage(img, col * cw, row * ch, cw, ch, pad - ox, pad - oy, cw, ch);
        ca.globalCompositeOperation = 'source-over';

        ctx.save();
        ctx.globalAlpha *= (opts.rimAlpha !== undefined ? opts.rimAlpha : 0.9);
        ctx.globalCompositeOperation = opts.rimBlend || 'lighter';
        ctx.drawImage(sa, 0, 0, bw, bh, -dw * 0.5 - pad * scale, -dh * footRatio - pad * scale, bw * scale, bh * scale);
        ctx.restore();
      }

      if (hasFlash) {
        cb.drawImage(img, col * cw, row * ch, cw, ch, pad, pad, cw, ch);
        cb.globalCompositeOperation = 'source-in';
        cb.fillStyle = opts.flashColor || '#ffffff';
        cb.fillRect(0, 0, bw, bh);
        cb.globalCompositeOperation = 'source-over';

        ctx.save();
        ctx.globalAlpha *= clamp(opts.flashAlpha, 0, 1);
        ctx.drawImage(sb, 0, 0, bw, bh, -dw * 0.5 - pad * scale, -dh * footRatio - pad * scale, bw * scale, bh * scale);
        ctx.restore();
      }
    }
    ctx.restore();
  }

  // Draw a vertically flipped, pixel-rippled floor reflection beneath the foot baseline.
  function drawFloorReflection(ctx, img, row, col, x, y, targetH, opts = {}) {
    if (!img) return;
    const cols = opts.cols || 4;
    const rows = opts.rows || 4;
    const cw = img.width / cols;
    const ch = img.height / rows;
    const meta = opts.meta || null;
    const refH = meta && meta.refH ? meta.refH : (ch * 0.84);
    const footRatio = meta && meta.bottoms && meta.bottoms[row] !== undefined
      ? (meta.bottoms[row] / ch)
      : 0.90;
    const scale = targetH / refH;
    const dw = Math.max(1, Math.round(cw * scale));
    const dh = Math.max(1, Math.round(ch * scale));
    const sliceH = Math.max(2, Math.round(opts.sliceH || 4));
    const amp = opts.waveAmp !== undefined ? opts.waveAmp : 2.5;
    const freq = opts.waveFreq !== undefined ? opts.waveFreq : 0.22;
    const time = opts.t || 0;
    const maxDrop = Math.round(dh * (opts.heightRatio || 0.72));

    ctx.save();
    ctx.globalAlpha = opts.alpha !== undefined ? opts.alpha : 0.24;
    ctx.imageSmoothingEnabled = false;
    for (let dy = 0; dy < maxDrop; dy += sliceH) {
      const srcY = Math.max(0, (dh * footRatio - dy) / scale - sliceH / scale);
      const srcH = sliceH / scale;
      const wave = Math.round(Math.sin(dy * freq + time * 4.2) * amp * (dy / Math.max(1, maxDrop)));
      const drawX = Math.round(x - dw * 0.5 + wave);
      const drawY = Math.round(y + dy);
      ctx.save();
      if (opts.flip) {
        ctx.translate(Math.round(x), drawY);
        ctx.scale(-1, 1);
        ctx.drawImage(img, col * cw, row * ch + srcY, cw, srcH, -dw * 0.5 + wave, 0, dw, sliceH);
      } else {
        ctx.drawImage(img, col * cw, row * ch + srcY, cw, srcH, drawX, drawY, dw, sliceH);
      }
      ctx.restore();
    }
    ctx.restore();
  }

  // Draw fading tinted afterimages for dashes, leaps, and rapid combo swings.
  function drawAfterimages(ctx, img, trail, targetH, opts = {}) {
    if (!img || !trail || !trail.length) return;
    const tint = opts.color || '#38d8ff';
    for (let i = 0; i < trail.length; i++) {
      const ghost = trail[i];
      if (!ghost || (ghost.alpha !== undefined && ghost.alpha <= 0.01)) continue;
      drawSpriteFX(ctx, img, ghost.row || 0, ghost.col || 0, ghost.x, ghost.y, targetH, {
        cols: opts.cols || 4,
        rows: opts.rows || 4,
        meta: opts.meta || null,
        flip: !!ghost.flip,
        alpha: ghost.alpha !== undefined ? ghost.alpha : 0.35,
        flashColor: tint,
        flashAlpha: opts.tintStrength !== undefined ? opts.tintStrength : 0.85
      });
    }
  }

  // Zero-dither hard-stepped slash arc bound to a weapon/hand socket.
  function drawSlashArc(ctx, x, y, opts = {}) {
    const progress = clamp(opts.progress !== undefined ? opts.progress : 0.5, 0, 1);
    const radius = opts.radius || 84;
    const start = opts.angleStart !== undefined ? opts.angleStart : -Math.PI * 0.7;
    const sweep = opts.angleSweep !== undefined ? opts.angleSweep : Math.PI * 0.95;
    const thickness = opts.thickness || 18;
    const palette = opts.palette || ['#0f172a', '#0ea5e9', '#bae6fd', '#ffffff'];
    const steps = Math.max(8, opts.steps || 18);
    const head = start + sweep * progress;
    const tail = start + sweep * Math.max(0, progress - 0.55);

    ctx.save();
    for (let layer = 0; layer < palette.length; layer++) {
      const frac = 1 - layer / palette.length;
      const w = Math.max(2, Math.round(thickness * frac));
      ctx.fillStyle = palette[layer];
      for (let i = 0; i <= steps; i++) {
        const u = i / steps;
        const a = tail + (head - tail) * u;
        const taper = Math.sin(u * Math.PI);
        const sz = Math.max(2, Math.round(w * taper));
        const px = Math.round(x + Math.cos(a) * radius);
        const py = Math.round(y + Math.sin(a) * radius);
        ctx.fillRect(px - (sz >> 1), py - (sz >> 1), sz, sz);
      }
    }
    ctx.restore();
  }

  // Expanding hard-stepped pixel shockwave ellipse on the ground plane.
  function drawShockRing(ctx, x, y, progress, opts = {}) {
    const p = clamp(progress, 0, 1);
    if (p <= 0 || p >= 1) return;
    const rx = (opts.maxRx || 120) * p;
    const ry = (opts.maxRy || 38) * p;
    const color = opts.color || '#fde68a';
    const pxSize = Math.max(2, Math.round(opts.pixelSize || 4));
    const count = Math.max(12, opts.segments || 28);

    ctx.save();
    ctx.globalAlpha = (opts.alpha !== undefined ? opts.alpha : 0.9) * (1 - p);
    ctx.fillStyle = color;
    for (let i = 0; i < count; i++) {
      const a = (i / count) * Math.PI * 2;
      const px = Math.round(x + Math.cos(a) * rx);
      const py = Math.round(y + Math.sin(a) * ry);
      ctx.fillRect(px, py, pxSize, pxSize);
    }
    ctx.restore();
  }

  // Deterministic burst of pixel debris, sparks, or dust puffs with gravity & optional bounce.
  function generateBurstParticles(opts = {}) {
    const count = opts.count || 16;
    const rand = seededRand(opts.seed || 42);
    const speedMin = opts.speedMin !== undefined ? opts.speedMin : 60;
    const speedMax = opts.speedMax !== undefined ? opts.speedMax : 220;
    const colors = opts.colors || ['#ffffff', '#fde68a', '#f97316'];
    const particles = [];
    for (let i = 0; i < count; i++) {
      const a = (opts.angleMin !== undefined ? opts.angleMin : 0)
        + rand() * ((opts.angleMax !== undefined ? opts.angleMax : Math.PI * 2) - (opts.angleMin !== undefined ? opts.angleMin : 0));
      const spd = speedMin + rand() * (speedMax - speedMin);
      particles.push({
        vx: Math.cos(a) * spd,
        vy: Math.sin(a) * spd - (opts.lift || 40),
        size: Math.max(2, Math.round((opts.minSize || 3) + rand() * ((opts.maxSize || 7) - (opts.minSize || 3)))),
        life: (opts.minLife || 0.25) + rand() * ((opts.maxLife || 0.65) - (opts.minLife || 0.25)),
        color: colors[i % colors.length]
      });
    }
    return particles;
  }

  function drawPixelParticles(ctx, x, y, particles, t, opts = {}) {
    if (t < 0 || !particles || !particles.length) return;
    const gravity = opts.gravity !== undefined ? opts.gravity : 480;
    const floorY = opts.floorY !== undefined ? opts.floorY : null;
    ctx.save();
    for (let i = 0; i < particles.length; i++) {
      const pt = particles[i];
      if (t > pt.life) continue;
      let px = x + pt.vx * t;
      let py = y + pt.vy * t + 0.5 * gravity * t * t;
      if (floorY !== null && py > floorY) {
        py = floorY - Math.abs(py - floorY) * 0.35;
      }
      ctx.globalAlpha = clamp(1 - t / pt.life, 0, 1);
      ctx.fillStyle = pt.color;
      ctx.fillRect(Math.round(px), Math.round(py), pt.size, pt.size);
    }
    ctx.restore();
  }

  // Brief RGB chromatic split for major impact climax beats (additive pass).
  function drawChromaticPunch(ctx, srcCanvas, offsetPx, alpha = 0.28) {
    if (Math.abs(offsetPx) < 0.5 || alpha <= 0.01) return;
    ctx.save();
    ctx.globalAlpha = clamp(alpha, 0, 1);
    ctx.globalCompositeOperation = 'lighter';
    ctx.drawImage(srcCanvas, -Math.round(offsetPx), 0);
    ctx.drawImage(srcCanvas, Math.round(offsetPx), 0);
    ctx.restore();
  }

  const ISO_DIRS_8 = ['E', 'SE', 'S', 'SW', 'W', 'NW', 'N', 'NE'];
  const ISO_INDEX_CLOCKWISE = { S: 0, SW: 1, W: 2, NW: 3, N: 4, NE: 5, E: 6, SE: 7 };
  const ISO_INDEX_MIRROR_5 = { S: 0, SE: 1, E: 2, NE: 3, N: 4 };

  // Map a 2D movement vector (dx, dy) to an 8-direction isometric facing.
  // With { mode: '5mirror' }, west-facing angles reuse east-facing rows with flip=true.
  function getDirection8(dx, dy, opts = {}) {
    if (Math.hypot(dx, dy) < 1e-4) {
      const def = opts.defaultDir || 'S';
      return { dir: def, index: ISO_INDEX_CLOCKWISE[def] ?? 0, row: ISO_INDEX_CLOCKWISE[def] ?? 0, flip: false, mirrored: false };
    }
    const angle = Math.atan2(dy, dx); // 0=E, +PI/2=S, +-PI=W, -PI/2=N
    const sector = ((Math.round(angle / (Math.PI / 4)) % 8) + 8) % 8;
    const dir = ISO_DIRS_8[sector];
    if (opts.mode === '5mirror') {
      const mirrorMap = { SW: 'SE', W: 'E', NW: 'NE' };
      const mirrored = Object.prototype.hasOwnProperty.call(mirrorMap, dir);
      const baseDir = mirrored ? mirrorMap[dir] : dir;
      const idx = ISO_INDEX_MIRROR_5[baseDir];
      return { dir, baseDir, index: idx, row: idx, flip: mirrored, mirrored };
    }
    const idx = ISO_INDEX_CLOCKWISE[dir];
    return { dir, baseDir: dir, index: idx, row: idx, flip: false, mirrored: false };
  }

  return {
    createPixelBuffer,
    getDirection8,
    getLandingSquash,
    getBreathingSquash,
    drawCapeSway,
    drawSpriteFX,
    drawFloorReflection,
    drawAfterimages,
    drawSlashArc,
    drawShockRing,
    generateBurstParticles,
    drawPixelParticles,
    drawChromaticPunch
  };
});
