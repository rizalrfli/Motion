/**
 * Deterministic Headless Chrome CDP Frame Renderer v2.0 (Zero-Dependency Node 24+)
 * Config-driven renderer for Unified V1 + V2/V3 Editorial & Investigative Motion Engine.
 * Supports 16:9 widescreen & 9:16 vertical, RGBA transparency (`omitBackground: true`),
 * automatic font/reference-pack asset serving, parallel browser workers, and instant scene previews.
 */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawn } from 'node:child_process';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TOOLS_ROOT = path.resolve(__dirname, '..');
const DEFAULT_FONTS_DIR = path.join(TOOLS_ROOT, 'assets', 'fonts');
const DEFAULT_PACK_DIR = path.join(TOOLS_ROOT, 'assets', 'reference_pack');
const DEFAULT_ENGINE_HTML = path.join(__dirname, 'motion_engine.html');
const CHROME_PATH = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';

function parseArgs() {
  const args = {};
  for (let i = 2; i < process.argv.length; i++) {
    const a = process.argv[i];
    if (a.startsWith('--')) {
      const k = a.slice(2);
      const next = process.argv[i + 1];
      if (!next || next.startsWith('--')) args[k] = true;
      else { args[k] = next; i++; }
    }
  }
  return args;
}

function startStaticServer(engineHtml, extraAssetsDir) {
  const MIME = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'application/javascript',
    '.woff2': 'font/woff2',
    '.ttf': 'font/ttf',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.svg': 'image/svg+xml',
    '.webp': 'image/webp',
  };
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const cleanUrl = decodeURIComponent((req.url || '/').split('?')[0]);
      let fp = null;

      if (cleanUrl === '/' || cleanUrl === '/motion_engine.html') {
        fp = engineHtml;
      } else if (cleanUrl.startsWith('/fonts/')) {
        const name = cleanUrl.slice('/fonts/'.length);
        fp = path.join(DEFAULT_FONTS_DIR, name);
      } else if (cleanUrl.startsWith('/assets/')) {
        const name = cleanUrl.slice('/assets/'.length);
        const candidates = [];
        if (extraAssetsDir) candidates.push(path.join(extraAssetsDir, name));
        candidates.push(path.join(DEFAULT_PACK_DIR, name));
        fp = candidates.find(c => fs.existsSync(c) && !fs.statSync(c).isDirectory()) || null;
      } else if (extraAssetsDir) {
        const candidate = path.join(extraAssetsDir, cleanUrl.replace(/^\/+/, ''));
        if (fs.existsSync(candidate) && !fs.statSync(candidate).isDirectory()) fp = candidate;
      }

      if (!fp || !fs.existsSync(fp)) {
        res.writeHead(404); res.end(`Not found: ${cleanUrl}`); return;
      }
      const ext = path.extname(fp).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(fp).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => {
      resolve({ server, port: server.address().port });
    });
  });
}

class CDPClient {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.id = 0;
    this.pending = new Map();
  }
  connect() {
    return new Promise((resolve, reject) => {
      this.ws = new WebSocket(this.wsUrl);
      this.ws.onopen = () => resolve();
      this.ws.onerror = (e) => reject(e);
      this.ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.id && this.pending.has(msg.id)) {
          const { resolve: res, reject: rej } = this.pending.get(msg.id);
          this.pending.delete(msg.id);
          if (msg.error) rej(new Error(msg.error.message));
          else res(msg.result);
        }
      };
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    try { this.ws.close(); } catch {}
  }
}

async function waitForChrome(debugPort, timeoutMs = 15000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    try {
      const r = await fetch(`http://127.0.0.1:${debugPort}/json/version`);
      if (r.ok) return await r.json();
    } catch {}
    await new Promise(r => setTimeout(r, 200));
  }
  throw new Error('Timed out waiting for Chrome DevTools');
}

async function setupWorkerTab(debugPort, pageUrl, cfg, width, height) {
  const res = await fetch(`http://127.0.0.1:${debugPort}/json/new?${encodeURIComponent(pageUrl)}`, { method: 'PUT' });
  const target = await res.json();
  const cdp = new CDPClient(target.webSocketDebuggerUrl);
  await cdp.connect();
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width, height, deviceScaleFactor: 1, mobile: false
  });
  await cdp.send('Emulation.setDefaultBackgroundColorOverride', {
    color: { r: 0, g: 0, b: 0, a: 0 }
  });

  // Wait for base page & fonts ready
  for (let i = 0; i < 60; i++) {
    const chk = await cdp.send('Runtime.evaluate', {
      expression: `(async () => {
        if (document.readyState !== 'complete') return false;
        await document.fonts.ready;
        return typeof window.loadConfig === 'function';
      })()`,
      awaitPromise: true,
      returnByValue: true
    });
    if (chk.result && chk.result.value === true) break;
    await new Promise(r => setTimeout(r, 120));
  }

  // Inject project config & wait for all mounted images
  await cdp.send('Runtime.evaluate', {
    expression: `(async () => {
      window.loadConfig(${JSON.stringify(cfg)});
      await document.fonts.ready;
      const imgs = Array.from(document.images);
      await Promise.all(imgs.map(im => im.complete ? Promise.resolve() : new Promise(r => { im.onload = r; im.onerror = r; })));
      return true;
    })()`,
    awaitPromise: true,
    returnByValue: true
  });
  return cdp;
}

async function main() {
  const args = parseArgs();
  if (!args.config) {
    console.error('Usage: node render_motion.mjs --config project.json --out-dir ./frames [--assets-dir ./assets] [--workers 6] [--preview-only]');
    process.exit(1);
  }

  const cfg = JSON.parse(fs.readFileSync(args.config, 'utf-8'));
  const width = parseInt(args.width || cfg.width || 1280, 10);
  const height = parseInt(args.height || cfg.height || 720, 10);
  const fps = parseInt(args.fps || cfg.fps || 30, 10);
  const duration = parseFloat(args.duration || cfg.duration || 10.0);
  cfg.width = width;
  cfg.height = height;
  cfg.fps = fps;
  cfg.duration = duration;

  const outDir = args['out-dir'];
  const assetsDir = args['assets-dir'] || (cfg.assets_dir ? path.resolve(path.dirname(args.config), cfg.assets_dir) : null);
  const engineHtml = args.engine || DEFAULT_ENGINE_HTML;
  const workers = parseInt(args.workers || '6', 10);
  const previewOnly = Boolean(args['preview-only']);

  fs.mkdirSync(outDir, { recursive: true });
  const { server, port } = await startStaticServer(engineHtml, assetsDir);
  const pageUrl = `http://127.0.0.1:${port}/motion_engine.html`;

  const debugPort = 19222 + Math.floor(Math.random() * 600);
  const userDataDir = path.join(outDir, '_chrome_profile');
  fs.mkdirSync(userDataDir, { recursive: true });

  const chrome = spawn(CHROME_PATH, [
    '--headless=new',
    `--remote-debugging-port=${debugPort}`,
    `--user-data-dir=${userDataDir}`,
    '--disable-gpu-sandbox',
    '--no-first-run',
    '--no-default-browser-check',
    '--hide-scrollbars',
    '--autoplay-policy=no-user-gesture-required',
    `--window-size=${width},${height}`,
    'about:blank'
  ], { stdio: 'ignore' });

  try {
    await waitForChrome(debugPort);

    if (previewOnly) {
      const cdp = await setupWorkerTab(debugPort, pageUrl, cfg, width, height);
      const samples = [];
      (cfg.scenes || []).forEach((sc, i) => {
        const sampleT = sc.preview_t ?? (sc.start + (sc.end - sc.start) * 0.72);
        samples.push({ name: `s${String(i + 1).padStart(2, '0')}_${sc.type}_${sampleT.toFixed(2)}s.png`, t: sampleT });
      });
      (cfg.transitions || []).forEach((tx, i) => {
        if (tx.type === 'fade_black') return;
        const sampleT = tx.start + (tx.end - tx.start) * (tx.peak ?? 0.45);
        samples.push({ name: `tx${String(i + 1).padStart(2, '0')}_${tx.type}_${sampleT.toFixed(2)}s.png`, t: sampleT });
      });

      for (const s of samples) {
        await cdp.send('Runtime.evaluate', { expression: `window.renderAt(${s.t.toFixed(5)}); void document.body.offsetHeight;` });
        const shot = await cdp.send('Page.captureScreenshot', { format: 'png', omitBackground: true });
        fs.writeFileSync(path.join(outDir, s.name), Buffer.from(shot.data, 'base64'));
        console.log('PREVIEW:', s.name);
      }
      cdp.close();
      return;
    }

    const totalFrames = Math.round(duration * fps);
    console.log(`Rendering ${totalFrames} frames (${width}x${height}, ${duration}s @ ${fps}fps) with ${workers} parallel Chrome workers...`);
    const t0 = Date.now();
    const tabs = [];
    for (let w = 0; w < workers; w++) {
      tabs.push(await setupWorkerTab(debugPort, pageUrl, cfg, width, height));
    }

    let nextFrame = 0;
    let doneCount = 0;
    const workerLoop = async (cdp) => {
      while (true) {
        const f = nextFrame++;
        if (f >= totalFrames) break;
        const t = f / fps;
        await cdp.send('Runtime.evaluate', { expression: `window.renderAt(${t.toFixed(5)});` });
        const shot = await cdp.send('Page.captureScreenshot', { format: 'png', omitBackground: true });
        fs.writeFileSync(path.join(outDir, `frame_${String(f).padStart(5, '0')}.png`), Buffer.from(shot.data, 'base64'));
        doneCount++;
        if (doneCount % 150 === 0 || doneCount === totalFrames) {
          const el = (Date.now() - t0) / 1000;
          console.log(`  Rendered ${doneCount}/${totalFrames} frames (${el.toFixed(1)}s, ${(doneCount / el).toFixed(1)} fps)`);
        }
      }
    };

    await Promise.all(tabs.map(workerLoop));
    tabs.forEach(c => c.close());
    console.log(`DONE! ${totalFrames} frames in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
  } finally {
    try { chrome.kill(); } catch {}
    server.close();
    try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {}
  }
}

main().catch(err => { console.error(err); process.exit(1); });
