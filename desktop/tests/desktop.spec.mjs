import { test, expect, _electron as electron } from '@playwright/test';
import { mkdtempSync, rmSync } from 'node:fs';
import http from 'node:http';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { launchOptions } from './app.mjs';

function makeSyntheticSafetensorsBuffer() {
  const headerObj = {
    __metadata__: { trigger_word: 'demo_pixel_style' },
    'diffusion_model.blocks.0.attn.qkv.lora_A.weight': {
      dtype: 'F16',
      shape: [16, 32],
      data_offsets: [0, 1024],
    },
    'diffusion_model.blocks.0.attn.qkv.lora_B.weight': {
      dtype: 'F16',
      shape: [32, 16],
      data_offsets: [1024, 2048],
    },
  };
  const headerBytes = Buffer.from(JSON.stringify(headerObj), 'utf-8');
  const lenBuf = Buffer.alloc(8);
  lenBuf.writeBigUInt64LE(BigInt(headerBytes.length), 0);
  const tensorBuf = Buffer.alloc(2048, 0);
  return Buffer.concat([lenBuf, headerBytes, tensorBuf]);
}

test('unified desktop workbench: zero-GPU sample, 397 style picker, cross-mode chaining, mask inpaint, pixel art, 4K compare, and LoRA Hub', async () => {
  const dataDir = mkdtempSync(path.join(tmpdir(), 'silent-cartographer-e2e-'));
  const modelsDir = mkdtempSync(path.join(tmpdir(), 'silent-cartographer-models-e2e-'));
  // Keep Electron's profile (and the one-time Krea Image Studio profile move) away from the real ~/.config.
  const configDir = mkdtempSync(path.join(tmpdir(), 'silent-cartographer-config-e2e-'));

  const sfBytes = makeSyntheticSafetensorsBuffer();
  const server = http.createServer((req, res) => {
    if (req.url && req.url.endsWith('.safetensors')) {
      res.writeHead(200, { 'Content-Type': 'application/octet-stream', 'Content-Length': sfBytes.length });
      res.end(sfBytes);
      return;
    }
    res.writeHead(404);
    res.end('Not found');
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();

  const app = await electron.launch(
    launchOptions(configDir, {
      SILENT_CARTOGRAPHER_TEST_BACKEND: 'fixture',
      SILENT_CARTOGRAPHER_DATA_DIR: dataDir,
      SILENT_CARTOGRAPHER_MODELS_DIR: modelsDir,
      SILENT_CARTOGRAPHER_LORA_REGISTRY_URL: `http://127.0.0.1:${port}/offline-fallback-trigger.json`,
    }),
  );

  try {
    const page = await app.firstWindow();
    await page.waitForLoadState('domcontentloaded');

    // 1. Verify Zero-GPU Fixture badge and onboarding sample launch
    await expect(page.getByTestId('backend-badge')).toHaveAttribute('data-backend', 'fixture', { timeout: 20000 });
    await page.getByTestId('sample-concept-dual').click();
    await expect(page.getByTestId('stage-preview-img')).toBeVisible({ timeout: 15000 });
    await expect(page.getByTestId('qa-badge')).toContainText('QA');

    // 2. Open 397 Style Browser, search and select a style
    await page.getByTestId('open-style-modal-btn').click();
    await expect(page.getByTestId('style-modal')).toBeVisible();
    await page.getByTestId('style-search-input').fill('GPT');
    const firstStyle = page.locator('[data-testid^="style-item-"]').first();
    await expect(firstStyle).toBeVisible();
    await firstStyle.click();
    await expect(page.getByTestId('style-modal')).toBeHidden();

    // 3. Dry-run graph compile inspection, kept under Advanced
    await page.getByTestId('advanced-toggle').click();
    await page.getByTestId('dry-compile-btn').click();
    await expect(page.getByTestId('compiled-graph-json')).toContainText('moss+krea2');

    // 4. Chain Concept -> Character Sheet (4-view) and verify sliced panels
    await page.getByTestId('chain-to-sheet').click();
    await page.getByTestId('generate-btn').click();
    await expect(page.getByTestId('view-panels')).toBeVisible({ timeout: 15000 });
    await page.getByTestId('view-panels').click();
    await expect(page.getByTestId('sheet-panels-grid')).toBeVisible();

    // 5. Chain -> Edit & Inpaint, paint on interactive MaskCanvas (saved on release), run edit, and inspect A/B compare
    await page.getByTestId('chain-to-edit').click();
    await expect(page.getByTestId('mask-canvas')).toBeVisible();
    const box = await page.getByTestId('mask-canvas').boundingBox();
    expect(box).not.toBeNull();
    await page.mouse.move(box.x + box.width * 0.4, box.y + box.height * 0.4);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6);
    await page.mouse.up();
    await expect(page.getByTestId('mask-canvas')).toHaveAttribute('data-painted', 'true');
    await page.getByTestId('prompt-input').fill('Make the cape red');
    await page.getByTestId('generate-btn').click();
    // The character sheet already offers a compare tab, and a finished run goes back to the preview: wait for the run.
    await expect(page.getByTestId('generate-btn')).toBeEnabled({ timeout: 15000 });
    await expect(page.getByTestId('view-compare')).toBeVisible({ timeout: 15000 });
    await page.getByTestId('view-compare').click();
    await expect(page.getByTestId('compare-slider')).toBeVisible();

    // 6. Chain -> Pixel Art (64x64) and generate crisp quantized sprite
    await page.getByTestId('chain-to-pixel').click();
    await page.getByTestId('pixel-grid-64').click();
    await page.getByTestId('generate-btn').click();
    await expect(page.getByTestId('stage-preview-img')).toBeVisible({ timeout: 15000 });

    // 7. Inspect 4-Subtab LoRA Hub: slassgear.com Store, URL Installer (+ security check), My Library (⭐ + Quick A/B), Base Models
    await page.getByTestId('tab-loras').click();
    await expect(page.getByTestId('lora-model-lab')).toBeVisible();

    const capDir = process.env.SILENT_CARTOGRAPHER_CAPTURE_DIR;
    const snap = async name => {
      if (capDir) await page.screenshot({ path: path.join(capDir, `${name}.png`), fullPage: false });
    };

    // 7a. slassgear.com Store (graceful seed fallback with 60 entries, opt-in NSFW off by default)
    await page.getByTestId('lora-subtab-store').click();
    await expect(page.getByTestId('lora-store-panel')).toBeVisible();
    const firstStoreCard = page.locator('[data-testid^="store-card-"]').first();
    await expect(firstStoreCard).toBeVisible({ timeout: 10000 });
    await snap('01_lora_store');
    await page.getByTestId('store-search-input').fill('Pixel');
    await expect(page.locator('[data-testid^="store-card-"]').first()).toBeVisible();

    // 7b. URL Direct Installer: block unsafe .ckpt first, then resolve & install safe .safetensors
    await page.getByTestId('lora-subtab-url').click();
    await expect(page.getByTestId('lora-url-panel')).toBeVisible();
    await page.getByTestId('lora-url-input').fill('https://example.com/bad_pickle.ckpt');
    await page.getByTestId('resolve-url-btn').click();
    await expect(page.getByTestId('lora-model-lab')).toContainText('safetensors');

    const safeUrl = `http://127.0.0.1:${port}/demo_krea2_pixel_comfy.safetensors`;
    await page.getByTestId('lora-url-input').fill(safeUrl);
    await page.getByTestId('resolve-url-btn').click();
    await expect(page.getByTestId('resolved-url-card')).toBeVisible({ timeout: 10000 });
    await page.getByTestId('install-url-btn').click();
    await expect(page.getByTestId('url-installed-card')).toBeVisible({ timeout: 10000 });
    await snap('02_lora_url_installer');

    // 7c. My Library: verify installed LoRA, run 1-click Quick A/B Test, and load into Workbench
    await page.getByTestId('lora-subtab-library').click();
    const installedCard = page.locator('[data-testid^="installed-lora-"]').first();
    await expect(installedCard).toBeVisible();
    await page.locator('[data-testid^="quick-test-"]').first().click();
    await expect(page.getByTestId('quick-test-result-card')).toBeVisible({ timeout: 15000 });
    await expect(page.getByTestId('quick-test-result-card')).toContainText(/\d%/);
    await snap('03_lora_library_quick_ab');

    // Load LoRA straight into Workbench Concept tab and confirm Smart LoRA Stack (1/5)
    await page.locator('[data-testid^="use-lora-"]').first().click();
    await expect(page.getByTestId('lora-stack-section')).toContainText(/1\/5|1 of 5/);
    await snap('04_workbench_smart_stack');

    // 7d. Base Models tab + System-locale-aware Language toggle (zh-CN <-> en)
    await page.getByTestId('tab-loras').click();
    await page.getByTestId('lora-subtab-models').click();
    await expect(page.getByTestId('lora-models-panel')).toBeVisible();
    const beforeLangText = (await page.getByTestId('tab-concept').textContent())?.trim() || '';
    const startedInZh = beforeLangText.includes('概念图');
    expect(startedInZh || beforeLangText.includes('Concept')).toBeTruthy();
    await page.getByTestId('lang-toggle').click();
    await expect(page.getByTestId('tab-concept')).toContainText(startedInZh ? 'Concept' : '概念图');
    await page.getByTestId('lang-toggle').click();
    await expect(page.getByTestId('tab-concept')).toContainText(startedInZh ? '概念图' : 'Concept');
  } finally {
    await app.close();
    server.close();
    rmSync(dataDir, { recursive: true, force: true });
    rmSync(modelsDir, { recursive: true, force: true });
    rmSync(configDir, { recursive: true, force: true });
  }
});
