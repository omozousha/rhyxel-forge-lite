#!/usr/bin/env node
/**
 * render_frames.mjs — Headless Chromium frame renderer for rhyxel-forge-lite.
 *
 * Uses raw Chrome DevTools Protocol over WebSocket (no npm deps, no playwright module).
 * Spawns a headless Chrome, opens the scene HTML, waits for window.__READY__, then for each
 * time t: calls window.__setTime(t) and captures a JPEG frame.
 *
 * Modes:
 *   full  (default)  -> <out>/frames/f_00000.jpg ... f_XXXXX.jpg  at --fps, --dur
 *   --snap --times   -> <out>/snaps/snap_0001.jpg ...             (used by render_pipeline --mode snap)
 *
 * Usage:
 *   node render_frames.mjs --html scene.html --out build --fps 30 --dur 60
 *   node render_frames.mjs --html scene.html --out build --snap --times 0.8,4,12,18,26,36,45,52,58
 *
 * Chrome resolution order: --chrome <path>  ->  env CHROME_PATH  ->  Playwright cache
 *   (ms-playwright/chromium-<rev>/chrome-win64/chrome.exe or chrome-headless-shell)
 *   ->  system chrome/chromium/msedge on PATH.
 */
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, readdirSync, writeFileSync, rmSync } from 'node:fs';
import { join, resolve, dirname, delimiter } from 'node:path';
import { homedir, platform } from 'node:os';
import { pathToFileURL } from 'node:url';

function parseArgs(argv) {
  const a = { html: '', out: '', fps: 30, dur: 60, snap: false, times: '', chrome: '', width: 1080, height: 1920, quality: 92, timeout: 60000 };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    const next = () => argv[++i];
    if (k === '--html') a.html = next();
    else if (k === '--out') a.out = next();
    else if (k === '--fps') a.fps = parseFloat(next());
    else if (k === '--dur') a.dur = parseFloat(next());
    else if (k === '--snap') a.snap = true;
    else if (k === '--times') a.times = next();
    else if (k === '--chrome') a.chrome = next();
    else if (k === '--width') a.width = parseInt(next(), 10);
    else if (k === '--height') a.height = parseInt(next(), 10);
    else if (k === '--quality') a.quality = parseInt(next(), 10);
    else if (k === '--timeout') a.timeout = parseInt(next(), 10);
  }
  return a;
}

function findChrome(explicit) {
  if (explicit && existsSync(explicit)) return explicit;
  if (process.env.CHROME_PATH && existsSync(process.env.CHROME_PATH)) return process.env.CHROME_PATH;

  // Playwright cache (chromium-XXXX/chrome-win64/chrome.exe preferred over headless-shell)
  const pwRoots = [
    process.env.PLAYWRIGHT_BROWSERS_PATH,
    join(process.env.LOCALAPPDATA || '', 'ms-playwright'),
    join(homedir(), '.cache', 'ms-playwright'),
    join(homedir(), 'Library', 'Caches', 'ms-playwright'),
  ].filter(Boolean);
  for (const root of pwRoots) {
    if (!existsSync(root)) continue;
    const dirs = readdirSync(root).filter(d => d.startsWith('chromium-')).sort().reverse();
    for (const d of dirs) {
      for (const rel of ['chrome-win64/chrome.exe', 'chrome-linux/chrome', 'chrome-mac/Chromium.app/Contents/MacOS/Chromium', 'chrome-mac-arm64/Chromium.app/Contents/MacOS/Chromium']) {
        const p = join(root, d, rel);
        if (existsSync(p)) return p;
      }
    }
    const shells = readdirSync(root).filter(d => d.startsWith('chromium_headless_shell-')).sort().reverse();
    for (const d of shells) {
      for (const rel of ['chrome-headless-shell-win64/chrome-headless-shell.exe', 'chrome-linux/headless_shell', 'chrome-mac/headless_shell']) {
        const p = join(root, d, rel);
        if (existsSync(p)) return p;
      }
    }
  }

  // PATH fallbacks
  const names = platform() === 'win32'
    ? ['chrome.exe', 'chromium.exe', 'msedge.exe']
    : ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'msedge'];
  for (const dir of (process.env.PATH || '').split(delimiter)) {
    for (const n of names) {
      const p = join(dir, n);
      if (existsSync(p)) return p;
    }
  }
  // Common fixed paths
  const fixed = platform() === 'win32'
    ? ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe']
    : ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/usr/bin/google-chrome', '/usr/bin/chromium'];
  for (const p of fixed) if (existsSync(p)) return p;
  return '';
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

async function waitForDevtoolsPort(port, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/version`);
      if (r.ok) return await r.json();
    } catch { /* not up yet */ }
    await sleep(120);
  }
  throw new Error(`Chrome devtools did not respond on port ${port} within ${timeoutMs}ms`);
}

async function openTarget(port) {
  // Create a new tab at about:blank via the HTTP endpoint (no extra WS needed)
  const r = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' });
  if (!r.ok) throw new Error(`Failed to create tab: ${r.status} ${r.statusText}`);
  return await r.json();
}

class CDP {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
    this.events = [];
    this.ready = new Promise((res, rej) => {
      this.ws.addEventListener('open', () => res());
      this.ws.addEventListener('error', (e) => rej(new Error(`WebSocket error: ${e.message || e.type}`)));
    });
    this.ws.addEventListener('message', (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(`${msg.error.message}${msg.error.data ? ' — ' + msg.error.data : ''}`));
        else resolve(msg.result);
      } else if (msg.method) {
        this.events.push(msg);
        if (msg.method === 'Runtime.exceptionThrown') {
          const d = msg.params.exceptionDetails || {};
          const txt = d.exception?.description || d.text || 'unknown';
          console.error(`[page exception] ${txt}`);
        }
        if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
          const args = (msg.params.args || []).map(a => a.value ?? a.description ?? '').join(' ');
          if (args) console.error(`[page console.error] ${args}`);
        }
      }
    });
  }
  async send(method, params = {}) {
    await this.ready;
    const id = ++this.id;
    return await new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async eval(expression) {
    const r = await this.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) {
      const d = r.exceptionDetails;
      throw new Error(d.exception?.description || d.text || 'Runtime.evaluate failed');
    }
    return r.result?.value;
  }
  close() { try { this.ws.close(); } catch {} }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (!args.html || !args.out) {
    console.error('ERROR: --html and --out are required');
    process.exit(1);
  }
  const htmlPath = resolve(args.html);
  if (!existsSync(htmlPath)) {
    console.error(`ERROR: HTML not found: ${htmlPath}`);
    process.exit(1);
  }
  const outDir = resolve(args.out);
  mkdirSync(outDir, { recursive: true });

  const chromePath = findChrome(args.chrome);
  if (!chromePath) {
    console.error('ERROR: No Chrome/Chromium/Edge binary found. Pass --chrome <path> or set CHROME_PATH.');
    process.exit(1);
  }

  // Pick a free-ish debugging port
  const port = 9000 + Math.floor(Math.random() * 500);
  const userDataDir = join(outDir, '.chrome_profile');
  try { rmSync(userDataDir, { recursive: true, force: true }); } catch {}
  mkdirSync(userDataDir, { recursive: true });

  const chromeArgs = [
    '--headless=new',
    '--disable-gpu',
    '--hide-scrollbars',
    '--mute-audio',
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-background-timer-throttling',
    '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows',
    '--allow-file-access-from-files',
    '--disable-web-security',
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${userDataDir}`,
    `--window-size=${args.width},${args.height}`,
    'about:blank',
  ];
  const child = spawn(chromePath, chromeArgs, { stdio: ['ignore', 'ignore', 'pipe'] });
  let chromeStderr = '';
  child.stderr.on('data', (d) => { chromeStderr += d.toString(); });

  let cdp;
  try {
    await waitForDevtoolsPort(port, 15000);
    const target = await openTarget(port);
    if (!target.webSocketDebuggerUrl) throw new Error('DevTools target has no webSocketDebuggerUrl');
    cdp = new CDP(target.webSocketDebuggerUrl);

    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: args.width, height: args.height, deviceScaleFactor: 1, mobile: false,
    });

    await cdp.send('Page.navigate', { url: pathToFileURL(htmlPath).href });

    // Wait for window.__READY__ === true
    const deadline = Date.now() + args.timeout;
    let ready = false;
    while (Date.now() < deadline) {
      try {
        ready = await cdp.eval('window.__READY__ === true');
        if (ready) break;
      } catch { /* page still loading */ }
      await sleep(120);
    }
    if (!ready) throw new Error(`Scene did not become ready (window.__READY__ !== true) within ${args.timeout}ms`);
    console.log(`Scene ready: ${htmlPath}`);

    const hasSetTime = await cdp.eval('typeof window.__setTime === "function"');
    if (!hasSetTime) throw new Error('window.__setTime is not a function — scene must expose window.__setTime(t)');

    const shots = [];
    if (args.snap) {
      const snapDir = join(outDir, 'snaps');
      try { rmSync(snapDir, { recursive: true, force: true }); } catch {}
      mkdirSync(snapDir, { recursive: true });
      const times = (args.times || '0.8,4,12,18,26,36,45,52,58').split(',').map(s => parseFloat(s.trim())).filter(n => !Number.isNaN(n));
      for (let i = 0; i < times.length; i++) {
        const t = times[i];
        await cdp.eval(`window.__setTime(${t});`);
        await sleep(40);
        const shot = await cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: args.quality, captureBeyondViewport: false });
        const name = `snap_${String(i + 1).padStart(4, '0')}.jpg`;
        writeFileSync(join(snapDir, name), Buffer.from(shot.data, 'base64'));
        shots.push({ name, t });
      }
      console.log(`SNAP COMPLETE: ${shots.length} frame(s) -> ${snapDir}`);
    } else {
      const framesDir = join(outDir, 'frames');
      try { rmSync(framesDir, { recursive: true, force: true }); } catch {}
      mkdirSync(framesDir, { recursive: true });
      const total = Math.round(args.fps * args.dur);
      for (let i = 0; i < total; i++) {
        const t = i / args.fps;
        await cdp.eval(`window.__setTime(${t});`);
        const shot = await cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: args.quality, captureBeyondViewport: false });
        writeFileSync(join(framesDir, `f_${String(i).padStart(5, '0')}.jpg`), Buffer.from(shot.data, 'base64'));
        if (i % 30 === 0) process.stdout.write(`\r  frame ${i + 1}/${total} (t=${t.toFixed(2)}s)`);
      }
      process.stdout.write('\n');
      console.log(`FRAMES COMPLETE: ${total} frame(s) @ ${args.fps}fps -> ${framesDir}`);
    }
  } catch (e) {
    console.error(`RENDER FAILED: ${e.message}`);
    if (chromeStderr) console.error(`Chrome stderr tail:\n${chromeStderr.slice(-1200)}`);
    process.exitCode = 1;
  } finally {
    if (cdp) cdp.close();
    try { child.kill(); } catch {}
    // Give the process a moment to release its port/profile lock, then force-clean the profile
    await sleep(250);
    try { rmSync(userDataDir, { recursive: true, force: true }); } catch {}
  }
}

main();
