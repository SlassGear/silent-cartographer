// Projects moving to another folder from Settings, and other programs that use them meanwhile.
import { test, expect, _electron as electron } from '@playwright/test';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { existsSync, mkdirSync, mkdtempSync, realpathSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { interpreter, isolated, launchOptions } from './app.mjs';

let folder, app, page;
const byId = id => page.getByTestId(id);

async function start() {
  app = await electron.launch(launchOptions(folder, {
    SILENT_CARTOGRAPHER_TEST_BACKEND: 'fixture', SILENT_CARTOGRAPHER_DATA_DIR: '', SILENT_CARTOGRAPHER_MODELS_DIR: '',
    SILENT_CARTOGRAPHER_LORA_REGISTRY_URL: 'http://127.0.0.1:9/unreachable.json',
  }));
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1440, height: 900 });
}

/** Stands in for a command in a terminal; it goes on until the returned function is called. */
async function command(...code) {
  const lines = ['import sys', 'from silent_cartographer.service import StudioService', 'service = StudioService(backend="fixture")', ...code];
  const child = spawn(interpreter, ['-c', lines.join('\n')], {
    env: { ...process.env, ...isolated(folder), SILENT_CARTOGRAPHER_DATA_DIR: '', PYTHONPATH: path.resolve('..', 'src') }, stdio: ['pipe', 'pipe', 'inherit'],
  });
  await once(child.stdout, 'data');
  return async () => {
    child.stdin.end();
    await once(child, 'exit');
  };
}

test.beforeEach(async () => {
  folder = realpathSync(mkdtempSync(path.join(tmpdir(), 'silent-cartographer-move-')));
  await start();
});
test.afterEach(async () => {
  await app.close();
  rmSync(folder, { recursive: true, force: true, maxRetries: 5 });
});

test('moving the projects and other programs keep out of each other', async () => {
  test.skip(!interpreter, 'needs the checkout');
  await expect(byId('start-screen')).toBeVisible({ timeout: 20000 });
  const made = await page.evaluate(() => window.studio.call('project.sample', { sample_id: 'concept-dual' }));
  const target = path.join(folder, 'big disk');
  mkdirSync(target);
  await app.evaluate(({ dialog }, answer) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [answer] });
  }, target);
  if ((await page.evaluate(() => document.documentElement.lang)) !== 'zh-CN') await byId('lang-toggle').click();
  await byId('tab-loras').click();
  await byId('lora-subtab-models').click();

  const using = await command('print("up", flush=True)', 'sys.stdin.readline()');
  await byId('data-folder-change').click();
  await byId('data-folder-apply').click();
  await expect(byId('data-folder').getByRole('alert')).toContainText('有命令正在运行');
  await using();
  await byId('data-folder-apply').click();
  await expect(byId('data-folder')).toContainText(target);
  await expect(byId('data-folder-change')).toBeVisible();
  await expect(byId('data-folder').getByRole('alert')).toBeHidden();
  const [picture] = (await page.evaluate(id => window.studio.call('state', { project_id: id }), made.project.id)).artifacts;
  expect(picture.image_path.startsWith(target)).toBe(true);
  expect(existsSync(picture.image_path)).toBe(true);

  await app.close();
  const moving = await command('with service.data_lock.alone():', '  print("up", flush=True)', '  sys.stdin.readline()');
  await start();
  await expect(byId('cartridge-loading')).toContainText(/正在搬移项目|projects are being moved/);
  await moving();
});

test('models on a disk that is not connected are not offered for download', async () => {
  await expect(byId('start-screen')).toBeVisible({ timeout: 20000 });
  const other = path.join(folder, 'other disk');
  await page.evaluate(target => window.studio.kit(9001, 'locations.set', { kind: 'models', path: target }), other);
  await app.close();
  renameSync(other, path.join(folder, 'unplugged'));

  await start();
  await byId('tab-loras').click();
  await byId('lora-subtab-models').click();
  const panel = byId('lora-models-panel');
  await expect(panel.getByText(/^(磁盘未连接|Disk not connected)$/).first()).toBeVisible();
  await expect(panel.getByRole('button', { name: /^(安装|继续下载|Install|Continue)$/ })).toHaveCount(1); // the engine, which lies elsewhere
  expect(existsSync(other)).toBe(false);
});

test('what a cut-off move left is named', async () => {
  await expect(byId('start-screen')).toBeVisible({ timeout: 20000 });
  await app.close();
  const usual = path.join(folder, '.local', 'share', 'silent-cartographer');
  const make = name => {
    mkdirSync(path.join(usual, name));
    writeFileSync(path.join(usual, name, 'about-this-folder.json'), '{}');
    return path.join(usual, name);
  };
  const left = make('silent-cartographer-old-projects');
  writeFileSync(path.join(usual, 'data-folder.json'), JSON.stringify({ path: usual, left }));
  await start();
  await byId('tab-loras').click();
  await byId('lora-subtab-models').click();
  await expect(byId('data-folder')).toContainText(left);
  await app.close();

  // The originals cannot go back, because something else has their place.
  const aside = make('silent-cartographer-projects-being-moved');
  mkdirSync(path.join(aside, 'projects'));
  writeFileSync(path.join(usual, 'projects', 'mine.txt'), '');
  await start();
  await expect(byId('cartridge-loading')).toContainText(/上次搬移项目中断|move of the projects was cut off/);
  await expect(byId('cartridge-loading')).toContainText(aside);
});
