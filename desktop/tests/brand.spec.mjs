import { test, expect, _electron as electron } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { interpreter, isolated, launchOptions, packagedExecutable } from './app.mjs';

const repo = path.resolve('..');
const capDir = process.env.SILENT_CARTOGRAPHER_CAPTURE_DIR;

// Every launch gets its own HOME and config folder, so neither the real ~/.config nor ~/.local/share is touched.
// On Windows, Path.home() follows USERPROFILE.
function sandbox() {
  const root = mkdtempSync(path.join(tmpdir(), 'silent-cartographer-brand-'));
  const home = path.join(root, 'home');
  const config = path.join(home, '.config');
  mkdirSync(config, { recursive: true });
  return { root, home, config };
}

async function launch(box, env = {}) {
  const app = await electron.launch(
    launchOptions(box.config, {
      HOME: box.home,
      USERPROFILE: box.home,
      SILENT_CARTOGRAPHER_TEST_BACKEND: 'fixture',
      SILENT_CARTOGRAPHER_MODELS_DIR: path.join(box.root, 'models'),
      SILENT_CARTOGRAPHER_LORA_REGISTRY_URL: 'http://127.0.0.1:9/unreachable.json',
      ...env,
    }),
  );
  const page = await app.firstWindow();
  await page.waitForLoadState('domcontentloaded');
  return { app, page };
}

// Screenshots are optional review material; a window that has not painted its first frame yet refuses them.
async function snap(page, name) {
  if (!capDir) return;
  for (let attempt = 0; ; attempt++) {
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    try {
      await page.screenshot({ path: path.join(capDir, `${name}.png`) });
      return;
    } catch (err) {
      if (attempt === 4) throw err;
      await page.waitForTimeout(300);
    }
  }
}

test('topbar lockup, About nameplate with seven units, and the SlassGear theme', async () => {
  // It runs first, so on a hosted Windows runner it also pays for the first start of a freshly installed app.
  if (packagedExecutable) test.setTimeout(120_000);
  const box = sandbox();
  const { app, page } = await launch(box, { SILENT_CARTOGRAPHER_DATA_DIR: path.join(box.root, 'data') });
  try {
    await expect(page.getByTestId('backend-badge')).toBeVisible({ timeout: 20000 });
    const lockup = page.getByTestId('brand-lockup');
    await expect(lockup.getByRole('img', { name: 'The Silent Cartographer' })).toBeVisible();
    await expect(page.getByTestId('sg-about-trigger')).toHaveText('[SG-05]');
    // Without a GPU the cartridge holds still, because painting it would keep the CPU busy.
    const still = await page.evaluate(() => document.documentElement.classList.contains('sg-still'));
    expect(await lockup.locator('.c05-ray').first().evaluate(el => getComputedStyle(el).animationName)).toBe(still ? 'none' : 'c05-ray');

    await page.getByTestId('sg-about-trigger').click();
    const about = page.getByTestId('about-dialog');
    await expect(about).toBeVisible();
    await expect(about).toContainText('SG-05 The Silent Cartographer');
    await expect(about.locator('.about-unit-chip')).toHaveCount(7);
    await expect(about.locator('.about-unit-chip.current')).toContainText('SG-05');
    // The machine draws itself once the nameplate has loaded.
    await expect(page.getByTestId('about-unit-plate').locator('.sg-mech path').first()).toBeAttached();
    await expect(about).toContainText('v0.4.0');
    await page.waitForTimeout(1500); // the nameplate's one-time entrance
    await snap(page, 'about-nameplate');
    await page.keyboard.press('Escape');
    await expect(about).toBeHidden();

    const toggle = page.getByTestId('theme-toggle');
    await expect(toggle).toHaveAttribute('data-theme-value', 'light');
    await toggle.click();
    await expect(toggle).toHaveAttribute('data-theme-value', 'dark');
    await toggle.click();
    await expect(toggle).toHaveAttribute('data-theme-value', 'slassgear');
    const root = await page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      dark: document.documentElement.classList.contains('dark'),
      background: getComputedStyle(document.body).backgroundColor,
    }));
    expect(root).toEqual({ theme: 'slassgear', dark: true, background: 'rgb(20, 23, 29)' });
    await page.getByTestId('sample-concept-dual').click();
    await expect(page.getByTestId('stage-preview-img')).toBeVisible({ timeout: 15000 });
    await snap(page, 'workspace-slassgear');

    // The theme survives a reload; reduced motion stops the cartridge animation.
    await page.reload();
    await expect(page.getByTestId('theme-toggle')).toHaveAttribute('data-theme-value', 'slassgear', { timeout: 20000 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    expect(await page.getByTestId('brand-lockup').locator('.c05-ray').first().evaluate(el => getComputedStyle(el).animationName)).toBe('none');
    await toggle.click();
    await expect(toggle).toHaveAttribute('data-theme-value', 'light');
  } finally {
    await app.close();
    rmSync(box.root, { recursive: true, force: true });
  }
});

test('the cartridge pops up and blinks red when the background service cannot start', async () => {
  test.skip(!!packagedExecutable, 'installers always use their bundled Python');
  const box = sandbox();
  const { app, page } = await launch(box, {
    SILENT_CARTOGRAPHER_DATA_DIR: path.join(box.root, 'data'),
    SILENT_CARTOGRAPHER_PYTHON: path.join(box.root, 'missing-python'),
  });
  try {
    const loading = page.getByTestId('cartridge-loading');
    await expect(loading).toHaveAttribute('data-state', 'failed', { timeout: 15000 });
    await expect(loading).toContainText(/could not start|没有启动/);
    await expect(page.getByTestId('boot-retry')).toBeVisible();
    const cart = loading.locator('.sg-l-cart');
    await expect.poll(() => cart.evaluate(el => getComputedStyle(el).transform)).toBe('matrix(1, 0, 0, 1, 0, -14)');
    await snap(page, 'cartridge-failed');
  } finally {
    await app.close();
    rmSync(box.root, { recursive: true, force: true });
  }
});

test('the cartridge loads while the service starts, then the workspace appears', async () => {
  test.skip(!!packagedExecutable || process.platform === 'win32', 'needs a shell-script Python wrapper in a checkout');
  const box = sandbox();
  const slow = path.join(box.root, 'slow-python');
  writeFileSync(slow, `#!/bin/sh\nsleep 3\nexec "${interpreter}" "$@"\n`);
  chmodSync(slow, 0o755);
  const { app, page } = await launch(box, {
    SILENT_CARTOGRAPHER_DATA_DIR: path.join(box.root, 'data'),
    SILENT_CARTOGRAPHER_PYTHON: slow,
  });
  try {
    const loading = page.getByTestId('cartridge-loading');
    await expect(loading).toHaveAttribute('data-state', 'loading');
    await page.waitForTimeout(2400);
    await snap(page, 'cartridge-loading');
    await expect(page.getByTestId('backend-badge')).toBeVisible({ timeout: 20000 });
    await expect(loading).toHaveCount(0);
  } finally {
    await app.close();
    rmSync(box.root, { recursive: true, force: true });
  }
});

test('first start moves Krea Image Studio data and profile and opens the old project', async () => {
  const box = sandbox();
  const oldData = path.join(box.home, '.local', 'share', 'krea-image-studio');
  const oldProfile = path.join(box.config, 'Krea Image Studio');
  mkdirSync(oldProfile, { recursive: true });
  writeFileSync(path.join(oldProfile, 'marker.txt'), 'old profile');
  const made = execFileSync(
    // A packaged app brings its own Python; the one here only makes the old data.
    interpreter || (process.platform === 'win32' ? 'python' : 'python3'),
    [
      '-c',
      'import json, sys; from silent_cartographer.service import StudioService; '
        + 's = StudioService(data_dir=sys.argv[1], models_dir=sys.argv[2], backend="fixture"); '
        + 'print(json.dumps(s.create_sample_project("concept-dual")["project"]))',
      oldData,
      path.join(box.root, 'models'),
    ],
    { env: { ...process.env, ...isolated(box.home), PYTHONPATH: path.join(repo, 'src') }, encoding: 'utf8' },
  );
  const project = JSON.parse(made);
  const { app, page } = await launch(box);
  try {
    await expect(page.getByTestId('backend-badge')).toBeVisible({ timeout: 20000 });
    const newData = path.join(box.home, '.local', 'share', 'silent-cartographer');
    expect(existsSync(oldData)).toBe(false);
    expect(existsSync(path.join(newData, 'studio.sqlite'))).toBe(true);
    expect(readFileSync(path.join(newData, 'data-move.log'), 'utf8')).toContain('Moved');
    if (process.platform !== 'win32') {
      // Windows tests pin the profile with --user-data-dir, which leaves the old one alone.
      expect(existsSync(oldProfile)).toBe(false);
      expect(readFileSync(path.join(box.config, 'The Silent Cartographer', 'marker.txt'), 'utf8')).toBe('old profile');
    }

    await page.getByTestId('project-select').selectOption(project.id);
    await expect(page.getByTestId('stage-preview-img')).toBeVisible({ timeout: 15000 });
    const src = await page.getByTestId('stage-preview-img').getAttribute('src');
    // The app stores resolved paths: long names on Windows, where the temp folder may be an 8.3 short name.
    expect(decodeURIComponent(src)).toContain(realpathSync.native(newData));
  } finally {
    await app.close();
    rmSync(box.root, { recursive: true, force: true });
  }
});
