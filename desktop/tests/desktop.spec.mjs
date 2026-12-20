import { test, expect, _electron as electron } from '@playwright/test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

test('unified desktop workbench: zero-GPU sample, 397 style picker, cross-mode chaining, mask inpaint, pixel art, 4K compare, and LoRA/Model Lab', async () => {
  const dataDir = mkdtempSync(path.join(tmpdir(), 'krea-studio-e2e-'));
  const app = await electron.launch({
    args: [path.resolve('main.cjs')],
    env: {
      ...process.env,
      KREA_STUDIO_TEST_BACKEND: 'fixture',
      KREA_STUDIO_DATA_DIR: dataDir,
    },
  });

  try {
    const page = await app.firstWindow();
    await page.waitForLoadState('domcontentloaded');

    // 1. Verify Zero-GPU Fixture badge and onboarding sample launch
    await expect(page.getByTestId('backend-badge')).toContainText('Fixture');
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

    // 3. Dry-run graph compile inspection
    await page.getByTestId('dry-compile-btn').click();
    await expect(page.getByTestId('compiled-graph-json')).toContainText('moss+krea2');

    // 4. Chain Concept -> Character Sheet (4-view) and verify sliced panels
    await page.getByTestId('chain-to-sheet').click();
    await page.getByTestId('generate-btn').click();
    await expect(page.getByTestId('view-panels')).toBeVisible({ timeout: 15000 });
    await page.getByTestId('view-panels').click();
    await expect(page.getByTestId('sheet-panels-grid')).toBeVisible();

    // 5. Chain -> Edit & Inpaint, paint on interactive MaskCanvas, apply mask, run edit, and inspect A/B compare
    await page.getByTestId('chain-to-edit').click();
    await expect(page.getByTestId('mask-canvas')).toBeVisible();
    const box = await page.getByTestId('mask-canvas').boundingBox();
    expect(box).not.toBeNull();
    await page.mouse.move(box.x + box.width * 0.4, box.y + box.height * 0.4);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.6);
    await page.mouse.up();
    await page.getByTestId('apply-mask-btn').click();
    await page.getByTestId('generate-btn').click();
    await expect(page.getByTestId('view-compare')).toBeVisible({ timeout: 15000 });
    await page.getByTestId('view-compare').click();
    await expect(page.getByTestId('compare-slider')).toBeVisible();

    // 6. Chain -> Pixel Art (64x64) and generate crisp quantized sprite
    await page.getByTestId('chain-to-pixel').click();
    await page.getByTestId('pixel-grid-64').click();
    await page.getByTestId('generate-btn').click();
    await expect(page.getByTestId('stage-preview-img')).toBeVisible({ timeout: 15000 });

    // 7. Inspect LoRA & Model Lab (7 model groups + hardware info) and toggle language + ComfyUI mode
    await page.getByTestId('tab-loras').click();
    await expect(page.getByTestId('lora-model-lab')).toBeVisible();
    await page.getByTestId('lang-toggle').click();
    await expect(page.getByTestId('tab-concept')).toContainText('Concept & T2I');
    await page.getByTestId('comfy-mode-toggle').click();
    await expect(page.getByTestId('comfy-mode-toggle')).toContainText('Native ComfyUI');
  } finally {
    await app.close();
    rmSync(dataDir, { recursive: true, force: true });
  }
});
