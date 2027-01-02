const { app, BrowserWindow, dialog, ipcMain, protocol, shell } = require('electron');
const { spawn } = require('node:child_process');
const { createReadStream, existsSync, readlinkSync, renameSync, statSync } = require('node:fs');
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
  'project.rename',
  'project.delete',
  'project.setStyleLock',
  'mask.load',
  'mask.save',
  'styles.search',
  'presets.list',
  'presets.resolve',
  'presets.saveCustom',
  'presets.deleteCustom',
  'blocks.list',
  'reverse.analyze',
  'reverse.compile',
  'recipe.compile',
  'job.run',
  'job.runBatch',
  'job.vary',
  'job.cancel',
  'runtime.verifyNodes',
  'runtime.setEndpoint',
  'qa.evaluate',
  'qa.lint',
  'qa.applyFix',
  'qa.checkStatic',
  'qa.checkReverse',
  'qa.checkPresets',
  'pipeline.chain',
  'pipeline.clearSource',
  'artifact.export',
  'artifact.exportFolder',
  'artifact.star',
  'artifact.delete',
  'models.inspect',
  'kit.release',
  'data.get',
  'data.move',
  'loras.list',
  'loras.registry',
  'loras.resolveUrl',
  'loras.installFromRegistry',
  'loras.installFromUrl',
  'loras.updateMeta',
  'loras.uninstall',
  'loras.quickTest',
  'loras.strengthSweep',
  'loras.budget',
  'loras.setCivitaiToken',
  'loras.civitaiTokenStatus',
  'loras.candidates',
  'loras.promote',
  'loras.import',
  'loras.exportTrainingKit',
  'comfy.setMode',
]);

// What the environment page may ask of kakunouko, through the worker.
const KIT_OPS = new Set([
  'status',
  'install',
  'repair',
  'model.choose',
  'locations.get',
  'locations.check',
  'locations.set',
  'locations.move',
  'mirrors.get',
  'mirrors.set',
  'bundle.inspect',
  'bundle.import',
  'bundle.create',
  'usage',
  'clean',
  'checkup',
  'diagnostics',
]);

protocol.registerSchemesAsPrivileged([
  {
    scheme: 'studio-asset',
    privileges: { standard: true, secure: true, stream: true, supportFetchAPI: true },
  },
]);

const APP_NAME = 'The Silent Cartographer';
const slassgearOrigin = 'https://slassgear.com';
app.setName(APP_NAME);
moveOldProfile();

// The Electron profile of Krea Image Studio holds only Chromium caches (the studio data lives in
// ~/.local/share and is moved by the Python side). Rename it once so no orphan folder stays behind;
// leave it when the old app still runs or the new profile already exists.
function moveOldProfile() {
  if (process.argv.some(arg => arg.startsWith('--user-data-dir'))) return;
  const appData = app.getPath('appData');
  const oldDir = path.join(appData, 'Krea Image Studio');
  const newDir = path.join(appData, APP_NAME);
  if (!existsSync(oldDir) || existsSync(newDir)) return;
  try {
    readlinkSync(path.join(oldDir, 'SingletonLock'));
    return; // Krea Image Studio is open (Linux and macOS); Windows makes the rename fail instead.
  } catch {
    // No lock: the old app is closed.
  }
  try {
    renameSync(oldDir, newDir);
  } catch (err) {
    console.error('Could not move the old Krea Image Studio profile:', err.message);
  }
}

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
  // Installers carry their own Python; a stray interpreter on PATH must not replace it.
  if (app.isPackaged) {
    return path.join(process.resourcesPath, 'studio', 'python', process.platform === 'win32' ? 'python.exe' : 'bin/python3');
  }
  // An explicit interpreter is used as given, so a wrong path shows up as a failed start.
  if (process.env.SILENT_CARTOGRAPHER_PYTHON) return process.env.SILENT_CARTOGRAPHER_PYTHON;
  const venvPy = path.join(repo, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  if (existsSync(venvPy)) return venvPy;
  return process.platform === 'win32' ? 'python' : 'python3.12';
}

function startWorker() {
  if (worker) return worker;
  const repo = path.resolve(__dirname, '..');
  const py = resolvePythonExecutable(repo);
  const env = { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' };
  if (app.isPackaged) env.SILENT_CARTOGRAPHER_APP = process.env.APPIMAGE || process.execPath;
  let args = ['-m', 'silent_cartographer.worker'];
  let cwd = repo;
  if (app.isPackaged) {
    // The bundled Python ignores user site-packages so a stray pip install cannot shadow its locked wheels.
    const bundle = path.join(process.resourcesPath, 'studio');
    env.PYTHONPATH = path.join(bundle, 'source');
    env.PYTHONNOUSERSITE = '1';
    delete env.PYTHONHOME;
    args = ['-s', '-B', ...args];
    cwd = bundle;
  } else {
    env.PYTHONPATH = [path.join(repo, 'src'), process.env.PYTHONPATH].filter(Boolean).join(path.delimiter);
  }
  worker = spawn(py, args, { cwd, env, stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
  // A missing Python reports here instead of as an exit; fail the pending calls so the window can show it.
  worker.on('error', err => {
    for (const entry of pending.values()) entry.reject(new Error(`Backend worker could not start: ${err.message}`));
    pending.clear();
    worker = null;
  });
  const rl = readline.createInterface({ input: worker.stdout });
  rl.on('line', line => {
    if (!line.trim()) return;
    try {
      const msg = JSON.parse(line);
      const entry = pending.get(msg.id);
      if (entry && msg.progress) {
        entry.progress?.(msg.progress);
      } else if (entry) {
        pending.delete(msg.id);
        if (msg.ok) entry.resolve(msg.result);
        else entry.reject(Object.assign(new Error(msg.error || 'Worker error'), { problem: msg.problem }));
      }
    } catch (err) {
      console.error('Worker parse error:', err, line);
    }
  });
  worker.stderr.on('data', chunk => {
    console.error('[worker]', chunk.toString());
  });
  worker.stdin.on('error', () => {}); // EPIPE after a failed start; the 'error' handler reports it.
  const proc = worker;
  worker.on('exit', () => {
    for (const entry of pending.values()) entry.reject(new Error('Backend worker exited'));
    pending.clear();
    if (worker === proc) worker = null;
  });
  return worker;
}

function rpcCall(method, params = {}) {
  if (!ALLOWED_OPS.has(method)) {
    return Promise.reject(new Error(`Disallowed RPC method: ${method}`));
  }
  return send(++reqSeq, method, params);
}

function send(id, method, params, progress) {
  const proc = startWorker();
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject, progress });
    proc.stdin.write(JSON.stringify({ id, method, params }) + '\n');
  });
}

// Calls of the environment page, by the number the page gave them. Electron drops the fields of errors, so a
// problem goes back as a plain object.
const kitCalls = new Map();
const streamCalls = new Map();

async function kitCall(sender, call, method, params) {
  if (!KIT_OPS.has(method)) return { problem: { key: 'app.failed', detail: `Disallowed: ${method}` } };
  const id = ++reqSeq;
  kitCalls.set(call, id);
  const progress = step => sender.isDestroyed() || sender.send('studio:kitProgress', call, step);
  try {
    return { result: await send(id, 'kit.call', { method, params }, progress) };
  } catch (err) {
    return { problem: err.problem ?? { key: 'app.failed', detail: err.message } };
  } finally {
    kitCalls.delete(call);
  }
}

async function streamCall(sender, call, method, params) {
  if (!ALLOWED_OPS.has(method)) throw new Error(`Disallowed RPC method: ${method}`);
  const id = ++reqSeq;
  streamCalls.set(call, id);
  const progress = step => sender.isDestroyed() || sender.send('studio:streamProgress', call, step);
  try {
    return await send(id, 'stream.call', { method, params }, progress);
  } finally {
    streamCalls.delete(call);
  }
}

function createWindow() {
  win = new BrowserWindow({
    width: 1520,
    height: 940,
    minWidth: 960,
    minHeight: 680,
    backgroundColor: '#fafafa',
    title: APP_NAME,
    icon: path.join(__dirname, 'branding', 'icons', '512x512.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  // A file dropped outside a drop zone must not replace the app with that file.
  win.webContents.on('will-navigate', event => {
    if (event.url !== win.webContents.getURL()) event.preventDefault();
  });
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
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
    const filePath = url.searchParams.get('path') || '';
    if (!filePath || !existsSync(filePath) || !statSync(filePath).isFile()) {
      return new Response('Not found', { status: 404 });
    }
    return new Response(Readable.toWeb(createReadStream(filePath)), {
      status: 200,
      headers: { 'Content-Type': contentTypeFor(filePath), 'Cache-Control': 'no-store' },
    });
  });

  ipcMain.handle('studio:call', (_evt, method, params) => rpcCall(method, params));

  ipcMain.handle('studio:kit', (evt, call, method, params) => kitCall(evt.sender, call, method, params));

  ipcMain.on('studio:kitCancel', (_evt, call) => {
    // The cancelled call itself answers.
    if (kitCalls.has(call) && worker) worker.stdin.write(JSON.stringify({ id: 0, method: 'kit.cancel', params: { id: kitCalls.get(call) } }) + '\n');
  });

  ipcMain.handle('studio:stream', (evt, call, method, params) => streamCall(evt.sender, call, method, params));

  ipcMain.on('studio:streamCancel', (_evt, call) => {
    if (streamCalls.has(call) && worker) worker.stdin.write(JSON.stringify({ id: 0, method: 'stream.cancel', params: { id: streamCalls.get(call) } }) + '\n');
  });

  ipcMain.handle('studio:choose', async (_evt, kind) => {
    const props = kind === 'directory' ? ['openDirectory', 'createDirectory'] : ['openFile'];
    const filters =
      kind === 'image'
        ? [{ name: 'Images', extensions: ['png', 'jpg', 'jpeg', 'webp'] }]
        : kind === 'lora'
          ? [{ name: 'Safetensors Weights', extensions: ['safetensors'] }]
          : undefined;
    const res = await dialog.showOpenDialog(win, { properties: props, filters });
    return res.canceled ? null : res.filePaths[0];
  });

  ipcMain.handle('studio:saveAs', async (_evt, options = {}) => {
    const res = await dialog.showSaveDialog(win, {
      defaultPath: options.defaultPath || 'output.png',
      filters: options.defaultPath?.endsWith('.zip') ? [{ name: 'ZIP', extensions: ['zip'] }] : [{ name: 'PNG Image', extensions: ['png'] }],
    });
    return res.canceled ? null : res.filePath;
  });

  ipcMain.handle('studio:reveal', (_evt, target) => {
    if (target && existsSync(target)) shell.showItemInFolder(target);
  });

  ipcMain.handle('studio:openExternal', (_evt, url) => {
    if (typeof url === 'string' && /^https?:\/\//.test(url)) shell.openExternal(url);
  });

  // About nameplate links: only pages on slassgear.com.
  ipcMain.handle('studio:openSlassgear', (_evt, pathSuffix) => {
    if (typeof pathSuffix !== 'string' || !pathSuffix.startsWith('/') || pathSuffix.startsWith('//')) return;
    const url = new URL(pathSuffix, slassgearOrigin);
    if (url.origin === slassgearOrigin) shell.openExternal(url.href);
  });

  createWindow();
});

// With its input closed the worker stops ComfyUI and downloads, which go on next time, and ends.
app.on('window-all-closed', async () => {
  const proc = worker;
  if (proc) {
    const ended = new Promise(resolve => proc.once('exit', resolve));
    proc.stdin.end();
    const timer = setTimeout(() => proc.kill(), 10_000);
    await ended;
    clearTimeout(timer);
  }
  app.quit();
});
