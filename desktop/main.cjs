const { app, BrowserWindow, dialog, ipcMain, protocol, shell } = require('electron');
const { spawn } = require('node:child_process');
const { createReadStream, existsSync, statSync } = require('node:fs');
const { Readable } = require('node:stream');
const path = require('node:path');
const readline = require('node:readline');

const ALLOWED_OPS = new Set([
  'state',
  'doctor',
  'project.new',
  'project.sample',
  'project.open',
  'project.setMode',
  'project.importImage',
  'mask.save',
  'styles.search',
  'recipe.compile',
  'job.run',
  'job.runBatch',
  'runtime.verifyNodes',
  'pipeline.chain',
  'pipeline.clearSource',
  'artifact.export',
  'models.inspect',
  'models.select',
  'models.downloadGroup',
  'loras.list',
  'loras.registry',
  'loras.resolveUrl',
  'loras.installFromRegistry',
  'loras.installFromUrl',
  'loras.updateMeta',
  'loras.uninstall',
  'loras.quickTest',
  'loras.candidates',
  'loras.promote',
  'loras.import',
  'loras.exportTrainingKit',
  'comfy.setMode',
  'bundle.create',
  'bundle.verify',
  'bundle.install',
]);

protocol.registerSchemesAsPrivileged([
  {
    scheme: 'studio-asset',
    privileges: { standard: true, secure: true, stream: true, supportFetchAPI: true },
  },
]);

app.setName('Krea Image Studio');

let win = null;
let worker = null;
let reqSeq = 0;
const pending = new Map();

function contentTypeFor(file) {
  const ext = path.extname(file).toLowerCase();
  if (ext === '.png') return 'image/png';
  if (ext === '.jpg' || ext === '.jpeg') return 'image/jpeg';
  if (ext === '.webp') return 'image/webp';
  if (ext === '.json') return 'application/json';
  return 'application/octet-stream';
}

function resolvePythonExecutable(repo) {
  const candidates = [
    process.env.KREA_STUDIO_PYTHON,
    path.join(repo, '.venv', 'bin', 'python'),
    path.join(repo, '.venv', 'Scripts', 'python.exe'),
    'python3.12',
    'python3',
  ].filter(Boolean);
  for (const c of candidates) {
    if (c.includes(path.sep) && existsSync(c)) return c;
    if (!c.includes(path.sep)) return c;
  }
  return 'python3';
}

function startWorker() {
  if (worker) return worker;
  const repo = path.resolve(__dirname, '..');
  const py = resolvePythonExecutable(repo);
  const env = {
    ...process.env,
    PYTHONPATH: [path.join(repo, 'src'), process.env.PYTHONPATH].filter(Boolean).join(path.delimiter),
  };
  worker = spawn(py, ['-m', 'krea_image_studio.worker'], { cwd: repo, env, stdio: ['pipe', 'pipe', 'pipe'] });
  const rl = readline.createInterface({ input: worker.stdout });
  rl.on('line', line => {
    if (!line.trim()) return;
    try {
      const msg = JSON.parse(line);
      const entry = pending.get(msg.id);
      if (entry) {
        pending.delete(msg.id);
        if (msg.ok) entry.resolve(msg.result);
        else entry.reject(new Error(msg.error || 'Worker error'));
      }
    } catch (err) {
      console.error('Worker parse error:', err, line);
    }
  });
  worker.stderr.on('data', chunk => {
    console.error('[worker]', chunk.toString());
  });
  worker.on('exit', () => {
    for (const entry of pending.values()) entry.reject(new Error('Backend worker exited'));
    pending.clear();
    worker = null;
  });
  return worker;
}

function rpcCall(method, params = {}) {
  if (!ALLOWED_OPS.has(method)) {
    return Promise.reject(new Error(`Disallowed RPC method: ${method}`));
  }
  const proc = startWorker();
  const id = ++reqSeq;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    proc.stdin.write(JSON.stringify({ id, method, params }) + '\n');
  });
}

function createWindow() {
  win = new BrowserWindow({
    width: 1520,
    height: 940,
    minWidth: 1120,
    minHeight: 720,
    backgroundColor: '#fafafa',
    title: 'Krea Image Studio',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  const devUrl = process.env.VITE_DEV_SERVER_URL;
  if (devUrl) {
    win.loadURL(devUrl);
  } else {
    win.loadFile(path.join(__dirname, 'dist', 'index.html'));
  }
}

app.whenReady().then(() => {
  protocol.handle('studio-asset', request => {
    const url = new URL(request.url);
    const filePath = decodeURIComponent(url.searchParams.get('path') || '');
    if (!filePath || !existsSync(filePath) || !statSync(filePath).isFile()) {
      return new Response('Not found', { status: 404 });
    }
    return new Response(Readable.toWeb(createReadStream(filePath)), {
      status: 200,
      headers: { 'Content-Type': contentTypeFor(filePath), 'Cache-Control': 'no-store' },
    });
  });

  ipcMain.handle('studio:call', (_evt, method, params) => rpcCall(method, params));

  ipcMain.handle('studio:choose', async (_evt, kind) => {
    const props = kind === 'directory' ? ['openDirectory'] : ['openFile'];
    const filters =
      kind === 'image'
        ? [{ name: 'Images', extensions: ['png', 'jpg', 'jpeg', 'webp'] }]
        : kind === 'lora'
          ? [{ name: 'Safetensors Weights', extensions: ['safetensors', 'gguf'] }]
          : undefined;
    const res = await dialog.showOpenDialog(win, { properties: props, filters });
    return res.canceled ? null : res.filePaths[0];
  });

  ipcMain.handle('studio:saveAs', async (_evt, options = {}) => {
    const res = await dialog.showSaveDialog(win, {
      defaultPath: options.defaultPath || 'output.png',
      filters: [{ name: 'PNG Image', extensions: ['png'] }],
    });
    return res.canceled ? null : res.filePath;
  });

  ipcMain.handle('studio:reveal', (_evt, target) => {
    if (target && existsSync(target)) shell.showItemInFolder(target);
  });

  ipcMain.handle('studio:openExternal', (_evt, url) => {
    if (typeof url === 'string' && /^https?:\/\//.test(url)) shell.openExternal(url);
  });

  createWindow();
});

app.on('window-all-closed', () => {
  if (worker) worker.kill();
  app.quit();
});
