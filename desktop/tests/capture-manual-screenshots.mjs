#!/usr/bin/env node
/**
 * Captures 6 authentic Chinese V2.1 Desktop UI screenshots for docs/USER_MANUAL.md
 * into docs/screenshots/.
 *
 * Runs the real Electron app in an isolated temp directory against the fixture backend
 * (never touches the user's real home or data folders).
 *
 * Usage (from repository root or desktop/):
 *   SILENT_CARTOGRAPHER_TEST_BACKEND=fixture node desktop/tests/capture-manual-screenshots.mjs
 */

import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, statSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const desktopDir = path.resolve(__dirname, '..');
const repoRoot = path.resolve(desktopDir, '..');
const outDir = path.join(repoRoot, 'docs', 'screenshots');

// Auto-wrap with xvfb-run on Linux when headless (matching desktop/tests/headless.mjs)
if (process.platform === 'linux' && !process.env.SILENT_CARTOGRAPHER_CAPTURE_XVFB) {
  if (spawnSync('xvfb-run', ['--help'], { stdio: 'ignore' }).error) {
    console.error('Install xvfb-run (xorg-x11-server-Xvfb) to capture headless screenshots.');
    process.exit(2);
  }
  const env = {
    ...process.env,
    SILENT_CARTOGRAPHER_CAPTURE_XVFB: '1',
    SILENT_CARTOGRAPHER_TEST_BACKEND: process.env.SILENT_CARTOGRAPHER_TEST_BACKEND || 'fixture',
  };
  delete env.WAYLAND_DISPLAY;
  const res = spawnSync(
    'xvfb-run',
    ['-a', '-s', '-screen 0 1920x1080x24', process.execPath, __filename, ...process.argv.slice(2)],
    { stdio: 'inherit', env, cwd: desktopDir },
  );
  process.exit(res.status ?? 1);
}

// Resolve Playwright from desktop/node_modules regardless of current working directory
const requireFromDesktop = createRequire(path.join(desktopDir, 'package.json'));
const { _electron: electron } = requireFromDesktop('@playwright/test');

process.chdir(desktopDir);
const { interpreter, isolated, launchOptions } = await import('./app.mjs');
const { dragFiles } = await import('./drop.mjs');

const VIEWPORT = { width: 1360, height: 860 };

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

function makeSyntheticImage(file) {
  const script = `
from PIL import Image, ImageDraw
im = Image.new('RGB', (512, 320), (242, 186, 128))
d = ImageDraw.Draw(im)
for y in range(190):
    r = int(242 - y * 0.45)
    g = int(186 - y * 0.42)
    b = int(128 + y * 0.28)
    d.line([(0, y), (512, y)], fill=(r, g, b))
d.ellipse([206, 56, 306, 156], fill=(255, 224, 152))
d.polygon([(0, 210), (140, 145), (260, 200), (410, 132), (512, 195), (512, 320), (0, 320)], fill=(42, 54, 82))
d.rectangle([0, 232, 512, 320], fill=(28, 38, 62))
d.rectangle([226, 232, 286, 320], fill=(246, 178, 92))
im.save(r'${file}')
`;
  execFileSync(interpreter, ['-c', script], { stdio: 'ignore' });
  return file;
}

function makeSyntheticLora(file, salt, family = 'anima') {
  const key =
    family === 'anima'
      ? 'lora_unet_blocks_0_self_attn_q.lora_down.weight'
      : 'lora_unet_down_blocks_0.lora_down.weight';
  const script = `
import json, struct
hdr = json.dumps({'${key}': {'dtype': 'F16', 'shape': [16, 32], 'data_offsets': [0, 1024]}}).encode()
open(r'${file}', 'wb').write(struct.pack('<Q', len(hdr)) + hdr + bytes([(${salt} + i) % 251 for i in range(1024)]))
`;
  execFileSync(interpreter, ['-c', script], { stdio: 'ignore' });
  return file;
}

async function ensureChinese(page) {
  const currentLang = await page.evaluate(() => document.documentElement.lang);
  if (currentLang !== 'zh-CN') {
    await page.getByTestId('lang-toggle').click();
    await page.waitForFunction(() => document.documentElement.lang === 'zh-CN', { timeout: 5000 });
  }
}

async function snap(page, filename) {
  await wait(350);
  const fullPath = path.join(outDir, filename);
  await page.screenshot({ path: fullPath, type: 'png' });
  const size = statSync(fullPath).size;
  console.log(`[captured] ${filename} (${size} bytes)`);
  if (size <= 0) throw new Error(`Screenshot ${filename} is empty`);
}

async function main() {
  mkdirSync(outDir, { recursive: true });
  const root = mkdtempSync(path.join(tmpdir(), 'silent-cartographer-manual-'));
  const configDir = path.join(root, 'config');
  const assetsDir = path.join(root, 'assets');
  mkdirSync(configDir, { recursive: true });
  mkdirSync(assetsDir, { recursive: true });

  const refSunset = makeSyntheticImage(path.join(assetsDir, 'ref_coastal_sunset.png'));
  const loraCel = makeSyntheticLora(path.join(assetsDir, 'cel_lineart_v2.safetensors'), 11, 'krea2');
  const loraFilm = makeSyntheticLora(path.join(assetsDir, 'warm_film_glow.safetensors'), 29, 'krea2');

  const env = {
    ...isolated(root),
    SILENT_CARTOGRAPHER_TEST_BACKEND: 'fixture',
    SILENT_CARTOGRAPHER_DATA_DIR: path.join(root, 'data'),
    LANG: 'zh_CN.UTF-8',
    LC_ALL: 'zh_CN.UTF-8',
  };

  let app;
  try {
    app = await electron.launch(launchOptions(configDir, env));
    const page = await app.firstWindow();
    await page.waitForLoadState('domcontentloaded');

    // Lock window content size to crisp 1360x860 manual standard
    await app.evaluate(({ BrowserWindow }, { width, height }) => {
      const win = BrowserWindow.getAllWindows()[0];
      if (win) {
        win.setContentSize(width, height);
        win.center();
      }
    }, VIEWPORT);
    await page.setViewportSize(VIEWPORT);

    const byId = id => page.getByTestId(id);
    await byId('backend-badge').waitFor({ state: 'visible', timeout: 25000 });
    await page.waitForFunction(
      () => document.querySelector('[data-testid="backend-badge"]')?.getAttribute('data-backend') === 'fixture',
      { timeout: 20000 },
    );
    await ensureChinese(page);

    // ------------------------------------------------------------------
    // 1. 01-studio-calm-ui.png — 精简主画室（顶栏、模式标签、快速画风条、×2、生成后主舞台与状态栏）
    // ------------------------------------------------------------------
    await byId('tab-concept').click();
    await byId('prompt-input').fill(
      '银发少女制图师站在海边悬崖灯塔旁，手持黄铜星盘与海图卷轴，黄金日落逆光勾勒发丝轮廓，远方海面泛起暖金波光',
    );
    const firstQuickStyle = page.locator('[data-testid^="quick-style-"]').first();
    if (await firstQuickStyle.isVisible()) {
      await firstQuickStyle.click();
    }
    await byId('take-count-2').click();
    await byId('generate-btn').click();
    await page.waitForFunction(
      () => document.querySelectorAll('[data-testid^="artifact-card-"]').length >= 2,
      { timeout: 25000 },
    );
    await snap(page, '01-studio-calm-ui.png');

    // ------------------------------------------------------------------
    // 2. 02-style-deck-397.png — 48 精选配方 + 397 全部画风视觉浏览弹窗（含 @variant 胶囊、Anima/像素/UI）
    // ------------------------------------------------------------------
    await byId('open-style-modal-btn').click();
    await byId('style-modal').waitFor({ state: 'visible', timeout: 10000 });
    await byId('style-tab-presets').click();
    const animaCard = page.locator('[data-testid^="preset-card-anima-"]').first();
    await animaCard.waitFor({ state: 'visible', timeout: 10000 });
    const variantPill = animaCard.locator('[data-testid^="preset-variant-"]').nth(1);
    if (await variantPill.isVisible()) {
      await variantPill.click();
    }
    await snap(page, '02-style-deck-397.png');
    await page.keyboard.press('Escape');
    await byId('style-modal').waitFor({ state: 'hidden', timeout: 10000 });

    // ------------------------------------------------------------------
    // 3. 03-lora-pedalboard-hub.png — 零痛 LoRA 3 槽效果器踏板 + 预算条 + 4 格 Strength Strip 试纸
    // ------------------------------------------------------------------
    // First import 2 local LoRAs into the Library via real file drop
    await byId('tab-loras').click();
    await byId('lora-subtab-library').click();
    await dragFiles(page, byId('library-drop'), [loraCel]);
    await page.locator('[data-testid^="installed-lora-"]').first().waitFor({ state: 'visible', timeout: 15000 });
    await dragFiles(page, byId('library-drop'), [loraFilm]);
    await page.waitForFunction(
      () => document.querySelectorAll('[data-testid^="installed-lora-"]').length >= 2,
      { timeout: 15000 },
    );

    // Mount both LoRAs into the workspace pedalboard and switch to Studio (Pro) view
    const useButtons = page.locator('[data-testid^="use-lora-"]');
    await useButtons.nth(0).click();
    await byId('tab-loras').click();
    await byId('lora-subtab-library').click();
    await useButtons.nth(1).click();

    // Ensure Studio (Pro) view is active so VisualBlockBar + 3-slot LoraPedalboard are visible
    const focusText = await byId('focus-view-toggle').textContent();
    if (focusText && /简洁|Simple/.test(focusText)) {
      await byId('focus-view-toggle').click();
    }
    await byId('lora-pedalboard').waitFor({ state: 'visible', timeout: 10000 });
    // Scroll left recipe panel to clearly show the 3-slot Pedalboard & Budget Meter
    await byId('lora-pedalboard').scrollIntoViewIfNeeded();

    // Launch 4-tile Strength Strip right in the Stage beside the Pedalboard
    await byId('pedal-strength-strip').first().click();
    await byId('strength-strip-view').waitFor({ state: 'visible', timeout: 25000 });
    await page.waitForFunction(
      () => document.querySelectorAll('[data-testid="strength-strip-view"] img').length === 4,
      { timeout: 20000 },
    );
    await snap(page, '03-lora-pedalboard-hub.png');
    await byId('strength-strip-close').click();
    await byId('strength-strip-view').waitFor({ state: 'hidden', timeout: 5000 });

    // ------------------------------------------------------------------
    // 4. 04-gpu-style-reverse.png — GPU 画风逆向完整三步台（色板色块、画风 DNA、Keep 与 3 大出口）
    // ------------------------------------------------------------------
    await byId('tab-reverse').click();
    await byId('style-reverse-view').waitFor({ state: 'visible', timeout: 10000 });
    // Pick the synthetic sunset image via CPU-only fast path or project artifact
    await byId('reverse-vlm-cpu_only').click();
    await page.evaluate(async imgPath => {
      // Trigger direct image drop / import into reverse analysis via UI artifact pick
      const btn = document.querySelector('[data-testid^="reverse-pick-artifact-"]');
      if (btn) btn.click();
    }, refSunset);
    await byId('reverse-keep-palette').waitFor({ state: 'visible', timeout: 20000 });
    await byId('reverse-keep-subject').uncheck();
    await byId('reverse-strategy-fresh_twist').click();
    await byId('reverse-subject-input').fill('站在雨后海港灯塔下的黄铜发条猫头鹰，暖色钨丝提灯微光');
    await snap(page, '04-gpu-style-reverse.png');

    // ------------------------------------------------------------------
    // 5. 05-pixel-and-ui-kit.png — 精品场景：游戏 UI 九宫格切件套件实测（7 部件 + 4 态 + 拉伸滑块）
    // ------------------------------------------------------------------
    await byId('tab-ui').click();
    await byId('method-ui_kit').waitFor({ state: 'visible', timeout: 10000 });
    await byId('method-ui_kit').check();
    // Switch back to concise view & single take for crisp KitView capture
    const focusAfterUi = await byId('focus-view-toggle').textContent();
    if (focusAfterUi && /工坊|Studio/.test(focusAfterUi)) {
      await byId('focus-view-toggle').click();
    }
    const take1 = byId('take-count-1');
    if (await take1.isVisible()) {
      await take1.click();
    }
    await byId('prompt-input').fill('暗黑东方奇幻青铜仓库界面，做旧青铜铆钉边框，深蓝宝石底色，鎏金角花');
    await byId('generate-btn').click();
    await byId('view-kit').waitFor({ state: 'visible', timeout: 25000 });
    await byId('view-kit').click();
    await byId('kit-view').waitFor({ state: 'visible', timeout: 15000 });
    await page.waitForFunction(
      () => document.querySelectorAll('[data-testid="kit-view"] figure').length >= 7,
      { timeout: 20000 },
    );
    // Demonstrate live 9-slice horizontal stretch + Hover button state
    const wideSlider = page.locator('#kit-wide');
    if (await wideSlider.isVisible()) {
      await wideSlider.fill('1.6');
    }
    const hoverStateBtn = byId('kit-state-hover');
    if (await hoverStateBtn.isVisible()) {
      await hoverStateBtn.click();
    }
    await snap(page, '05-pixel-and-ui-kit.png');

    // ------------------------------------------------------------------
    // 6. 06-qa-drawer-compare.png — 舞台双图 A/B 对比 + 7 域 QA 质检抽屉（总分等级与一键修复建议）
    // ------------------------------------------------------------------
    await byId('tab-concept').click();
    // Select the first two concept artifacts to pin an A/B compare slider
    const cards = page.locator('[data-testid^="artifact-card-"]');
    const count = await cards.count();
    if (count >= 2) {
      // Select the latest concept card (non-ui)
      await cards.nth(1).click();
      await cards.nth(2 < count ? 2 : 0).locator('[data-testid^="compare-artifact-"]').click({ force: true });
      await byId('compare-slider').waitFor({ state: 'visible', timeout: 10000 });
    }
    await byId('qa-badge').click();
    await byId('qa-drawer').waitFor({ state: 'visible', timeout: 10000 });
    await snap(page, '06-qa-drawer-compare.png');

    console.log('\nAll 6 V2.1 manual screenshots captured successfully to:', outDir);
  } finally {
    if (app) await app.close();
    if (existsSync(root)) rmSync(root, { recursive: true, force: true });
  }
}

main().catch(err => {
  console.error('Screenshot capture failed:', err);
  process.exit(1);
});
