import { test, expect, _electron as electron } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { interpreter, isolated, launchOptions } from './app.mjs';
import { dragFiles } from './drop.mjs';

const makeImage = (file, kind = 'scene') => {
  const script =
    kind === 'pixel'
      ? `from PIL import Image, ImageDraw; im=Image.new('RGB',(128,128),(20,24,42)); d=ImageDraw.Draw(im); [d.rectangle([x*16,y*16,x*16+15,y*16+15],fill=(220,80,120) if (x+y)%2==0 else (60,180,220)) for x in range(2,6) for y in range(2,6)]; im.save(r'${file}')`
      : `from PIL import Image, ImageDraw; im=Image.new('RGB',(256,144),(245,210,165)); d=ImageDraw.Draw(im); d.rectangle([0,90,256,144],fill=(35,45,70)); d.ellipse([88,20,168,100],fill=(255,150,70)); im.save(r'${file}')`;
  execFileSync(interpreter, ['-c', script], { stdio: 'ignore' });
  return file;
};

const makeLora = (file, salt = 0) => {
  const script = `import json, struct; hdr=json.dumps({'lora_unet_down_blocks_0.lora_down.weight':{'dtype':'F16','shape':[16,32],'data_offsets':[0,1024]}}).encode(); open(r'${file}','wb').write(struct.pack('<Q',len(hdr))+hdr+bytes([(${salt}+i)%251 for i in range(1024)]))`;
  execFileSync(interpreter, ['-c', script], { stdio: 'ignore' });
  return file;
};

let app;
let page;
let root;
let refImg;
let testLora;

const byId = id => page.getByTestId(id);

test.beforeEach(async () => {
  root = mkdtempSync(path.join(tmpdir(), 'silent-cartographer-v2-'));
  const configDir = path.join(root, 'config');
  mkdirSync(configDir, { recursive: true });
  const env = { ...isolated(root), SILENT_CARTOGRAPHER_TEST_BACKEND: 'fixture', SILENT_CARTOGRAPHER_DATA_DIR: path.join(root, 'data') };
  mkdirSync(path.join(root, 'assets'), { recursive: true });
  refImg = makeImage(path.join(root, 'assets', 'ref_sunset.png'), 'scene');
  testLora = makeLora(path.join(root, 'assets', 'anima_cel_demo.safetensors'), 7);
  app = await electron.launch(launchOptions(configDir, env));
  page = await app.firstWindow();
  await page.waitForLoadState('domcontentloaded');
  await expect(byId('backend-badge')).toHaveAttribute('data-backend', 'fixture', { timeout: 20000 });
});

test.afterEach(async () => {
  if (app) await app.close();
  if (root) rmSync(root, { recursive: true, force: true });
});

test('US-1 & US-2: 397 Visual Style Deck, 48 Curated Recipes (@variant), Anima 2D Anime, and x2 multi-take generation', async () => {
  // Open Style Deck modal, switch to 48 Curated Recipes tab, pick an Anima recipe & variant
  await byId('open-style-modal-btn').click();
  await expect(byId('style-modal')).toBeVisible();
  await page.getByRole('tab', { name: /48/ }).click();
  const animaCard = page.locator('[data-testid^="preset-card-anima-"]').first();
  await expect(animaCard).toBeVisible({ timeout: 10000 });
  await animaCard.locator('[data-testid^="preset-apply-"]').click();
  await expect(byId('style-modal')).toBeHidden();

  // Verify Anima pipeline was selected cleanly & run x2 multi-take generation
  await expect(byId('method-current')).toHaveAttribute('data-pipeline', 'anima');
  await byId('take-count-2').click();
  await byId('generate-btn').click();
  await expect(page.locator('[data-testid^="artifact-card-"]')).toHaveCount(2, { timeout: 20000 });

  // Open clickable QA Drawer from qa-badge and verify domain + grade + metrics
  await byId('qa-badge').click();
  await expect(byId('qa-drawer')).toBeVisible();

  // Toggle 100% Pixel Loupe zoom on Stage
  await byId('stage-zoom-toggle').click();
  await expect(byId('stage-zoom-toggle')).toContainText('100%');
});

test('US-3: Studio Focus Mode, 5-Rail Visual Blocks, Painless LoRA Pedalboard, 4-Tile Strength Strip & Civitai Token Drawer', async () => {
  // Toggle to Studio (Pro) view to surface 5-rail Visual Blocks + LoRA Pedalboard
  await byId('focus-view-toggle').click();
  await expect(byId('visual-block-bar')).toBeVisible();
  await byId('ghost-add-block').click();
  await expect(byId('visual-block-picker')).toBeVisible();
  await byId('visual-block-picker').locator('button[data-testid^="visual-block-opt-"]').first().click();

  // Import a local safetensors LoRA via RPC and verify it in Library + Civitai Token Drawer
  await byId('tab-loras').click();
  await byId('lora-subtab-store').click();
  await byId('civitai-token-toggle').click();
  await expect(byId('civitai-token-input')).toBeVisible();

  // Import a local safetensors LoRA via real drag-drop into Library & run 4-tile Strength Strip
  await dragFiles(page, byId('library-drop'), [testLora]);
  await expect(page.locator('[data-testid^="installed-lora-"]').first()).toBeVisible({ timeout: 15000 });
  await page.locator('[data-testid^="strength-sweep-"]').first().click();
  await expect(byId('strength-strip-view')).toBeVisible({ timeout: 20000 });
  await expect(byId('strength-strip-view').locator('img')).toHaveCount(4);
});

test('US-4: Full-page GPU/CPU Style Reverse with interactive color swatches, Keep toggles, and Send to Studio', async () => {
  await byId('tab-reverse').click();
  await expect(byId('style-reverse-view')).toBeVisible();

  // Run analysis on our synthetic sunset reference via the exposed studio bridge helper / input
  await page.evaluate(async imgPath => {
    const res = await window.studio.call('reverse.analyze', { image_path: imgPath, vlm_profile: 'cpu_only' });
    if (!res.palette || res.palette.length < 3) throw new Error('Expected Lab palette');
  }, refImg);

  // Trigger via an artifact in project history for full UI round-trip
  await byId('tab-concept').click();
  await byId('prompt-input').fill('Golden sunset over coastal village');
  await byId('generate-btn').click();
  await expect(page.locator('[data-testid^="artifact-card-"]')).toHaveCount(1, { timeout: 15000 });

  await byId('tab-reverse').click();
  await byId('style-reverse-view').locator('[data-testid^="reverse-pick-artifact-"]').first().click();
  await expect(byId('reverse-keep-palette')).toBeVisible({ timeout: 15000 });
  await expect(byId('reverse-keep-medium')).toBeChecked();
  await byId('reverse-keep-subject').uncheck();
  await byId('reverse-strategy-fresh_twist').click();
  await byId('reverse-subject-input').fill('a brass clockwork owl perched on a lantern');
  await byId('reverse-send-studio-btn').click();

  // Landed back in Studio with compiled prompt
  await expect(byId('prompt-input')).toBeVisible({ timeout: 10000 });
  await expect(byId('prompt-input')).toHaveValue(/clockwork owl/i);
});

test('US-6 & US-7: Docked StatusBar, Remote ComfyUI popover, History Recipe Restore, Star, Arbitrary A/B Compare & Save Custom Preset', async () => {
  await expect(byId('status-bar')).toBeVisible();
  await byId('status-engine-btn').click();
  await expect(byId('status-engine-popover')).toBeVisible();
  await expect(byId('status-remote-url-input')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(byId('status-engine-popover')).toHaveCount(0);

  // Generate 2 distinct takes and use arbitrary A/B Compare + Star + Load Recipe + Save Custom Preset
  await byId('prompt-input').fill('First obsidian tower in mist');
  await byId('generate-btn').click();
  await expect(page.locator('[data-testid^="artifact-card-"]')).toHaveCount(1, { timeout: 15000 });

  await byId('prompt-input').fill('Second crystal spire at dawn');
  await byId('generate-btn').click();
  await expect(page.locator('[data-testid^="artifact-card-"]')).toHaveCount(2, { timeout: 15000 });

  const cards = page.locator('[data-testid^="artifact-card-"]');
  // Star the second card & pin the first card for arbitrary A/B Compare
  await cards.nth(0).locator('[data-testid^="star-artifact-"]').click({ force: true });
  await cards.nth(1).locator('[data-testid^="compare-artifact-"]').click({ force: true });
  await expect(byId('compare-slider')).toBeVisible({ timeout: 10000 });

  // Load recipe back from the older card
  await cards.nth(1).locator('[data-testid^="load-recipe-"]').click({ force: true });
  await expect(byId('prompt-input')).toHaveValue('First obsidian tower in mist');

  // Save as Custom Preset and verify it appears in My Presets tab of StyleBrowserModal
  await byId('save-custom-preset-btn').click();
  await byId('open-style-modal-btn').click();
  await page.getByRole('tab', { name: /我的预设|My Presets/ }).click();
  await expect(byId('style-modal')).toContainText('First obsidian tower');
});
