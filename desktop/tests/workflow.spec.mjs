import { test, expect, _electron as electron } from '@playwright/test';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { launchOptions } from './app.mjs';
import { dragFiles } from './drop.mjs';

const capDir = process.env.SILENT_CARTOGRAPHER_CAPTURE_DIR;
const picture = path.resolve('branding/icons/512x512.png');

let folder;
let app;
let page;

test.beforeEach(async () => {
  folder = mkdtempSync(path.join(tmpdir(), 'silent-cartographer-flow-'));
  const config = path.join(folder, 'config');
  mkdirSync(config);
  app = await electron.launch(
    launchOptions(config, {
      SILENT_CARTOGRAPHER_TEST_BACKEND: 'fixture',
      SILENT_CARTOGRAPHER_DATA_DIR: path.join(folder, 'data'),
      SILENT_CARTOGRAPHER_MODELS_DIR: path.join(folder, 'models'),
      SILENT_CARTOGRAPHER_LORA_REGISTRY_URL: 'http://127.0.0.1:9/unreachable.json',
    }),
  );
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(byId('start-screen')).toBeVisible({ timeout: 20000 });
});

test.afterEach(async () => {
  await app.close();
  rmSync(folder, { recursive: true, force: true });
});

const byId = id => page.getByTestId(id);
const cards = () => page.locator('[data-testid^="artifact-card-"]');
const state = () =>
  page.evaluate(() => {
    const id = document.querySelector('[data-testid="project-select"]').value;
    return window.studio.call('state', id ? { project_id: id } : {});
  });
const lastRecipe = async () => (await state()).active_project.config.last_recipe;
const snap = async name => {
  if (!capDir) return;
  await page.waitForTimeout(250); // colour transitions
  await page.screenshot({ path: path.join(capDir, `${name}.png`) });
};
const inLanguage = async lang => {
  if ((await page.evaluate(() => document.documentElement.lang)) !== lang) await byId('lang-toggle').click();
  await expect(page.locator('html')).toHaveAttribute('lang', lang);
};
/** Copies the app icon under another name, so that a test can tell two pictures apart. */
const imageNamed = name => {
  const file = path.join(folder, name);
  copyFileSync(picture, file);
  return file;
};
const generate = async count => {
  await byId('generate-btn').click();
  await expect(cards()).toHaveCount(count, { timeout: 20000 });
  await expect(byId('run-progress')).toHaveCount(0);
};
const brush = async (from = 0.4, to = 0.6) => {
  const box = await byId('mask-canvas').boundingBox();
  await page.mouse.move(box.x + box.width * from, box.y + box.height * from);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * to, box.y + box.height * to, { steps: 4 });
  await page.mouse.up();
};
const pick = async (query, id) => {
  await page.keyboard.press('Control+k');
  await byId('finder-input').fill(query);
  await byId(`finder-result-${id}`).click();
};
const loraFile = (name, layer) => {
  const header = Buffer.from(
    JSON.stringify({
      [`diffusion_model.blocks.${layer}.attn.qkv.lora_A.weight`]: { dtype: 'F16', shape: [16, 32], data_offsets: [0, 1024] },
      [`diffusion_model.blocks.${layer}.attn.qkv.lora_B.weight`]: { dtype: 'F16', shape: [32, 16], data_offsets: [1024, 2048] },
    }),
  );
  const length = Buffer.alloc(8);
  length.writeBigUInt64LE(BigInt(header.length));
  const file = path.join(folder, name);
  writeFileSync(file, Buffer.concat([length, header, Buffer.alloc(2048)]));
  return file;
};

test('newcomer: one sentence is enough for a first picture; Advanced stays shut', async () => {
  await expect(byId('generate-btn')).toBeDisabled();
  await expect(byId('action-blocked')).toBeVisible();
  await byId('prompt-input').fill('A lighthouse in the fog');
  await expect(byId('action-blocked')).toHaveCount(0);
  await generate(1);
  await expect(byId('stage-preview-img')).toBeVisible();
  await expect(byId('advanced-settings')).toHaveAttribute('data-state', 'closed');
  const now = await state();
  expect(now.active_project.name).toBe('A lighthouse in the fog');
  // Untouched settings run with the backend's own defaults.
  expect(now.active_project.config.last_recipe).toMatchObject({ prompt: 'A lighthouse in the fog', seed: 42, scale_by: 2, loras: [] });

  await byId('vary-btn').click();
  await expect(cards()).toHaveCount(2, { timeout: 20000 });
  expect((await lastRecipe()).seed).not.toBe(42);

  // A fresh project starts clean; coming back brings the words back, also after a restart of the window.
  const first = now.active_project.id;
  await byId('new-project-btn').click();
  await expect(byId('start-screen')).toBeVisible();
  await expect(byId('prompt-input')).toHaveValue('');
  await byId('project-select').selectOption(first);
  await expect(byId('prompt-input')).toHaveValue('A lighthouse in the fog');
  await page.reload();
  await byId('project-select').selectOption(first);
  await expect(byId('prompt-input')).toHaveValue('A lighthouse in the fog');
});

test('game artist: concept, dragged to the character sheet, dragged to pixel art, exported', async () => {
  await byId('prompt-input').fill('A small demon queen');
  await generate(1);
  await cards().first().dragTo(byId('tab-sheet'));
  await expect(byId('tab-sheet')).toHaveAttribute('aria-current', 'page');
  await expect(byId('source-slot').locator('img')).toBeVisible();
  await generate(2);
  await byId('view-panels').click();
  await expect(byId('sheet-panels-grid').locator('img')).toHaveCount(4);

  await cards().last().dragTo(byId('tab-pixel'));
  await expect(byId('tab-pixel')).toHaveAttribute('aria-current', 'page');
  // Pixel art draws from words, so the words of the picture come along.
  await expect(byId('prompt-input')).toHaveValue('A small demon queen');
  await byId('pixel-grid-32').click();
  await generate(3);
  expect(await lastRecipe()).toMatchObject({ mode: 'pixel', pixel_grid: 32, remove_bg: true });
  await snap('flow-pixel');

  const out = path.join(folder, 'sprite.png');
  await app.evaluate(({ dialog }, filePath) => {
    dialog.showSaveDialog = async () => ({ canceled: false, filePath });
  }, out);
  await byId('export-btn').click();
  await expect(byId('notice')).toContainText('sprite.png');
  expect(readFileSync(out).subarray(1, 4).toString()).toBe('PNG');
});

test('retouch: drop a picture, brush, describe, generate, compare; the area stays with its picture', async () => {
  await dragFiles(page, byId('start-edit'), [imageNamed('portrait.png')], { release: false });
  await snap('flow-dropping');
  await dragFiles(page, byId('start-edit'), [imageNamed('portrait.png')]);
  await expect(byId('mask-canvas')).toBeVisible({ timeout: 15000 });
  await expect(byId('source-slot')).toContainText('portrait.png');
  await brush();
  await expect(byId('mask-canvas')).toHaveAttribute('data-painted', 'true');
  await byId('mask-undo').click();
  await expect(byId('mask-canvas')).not.toHaveAttribute('data-painted', 'true');
  await brush();
  await byId('prompt-input').fill('Make it red');
  await snap('flow-brush');
  await generate(2);
  const masked = await lastRecipe();
  expect(existsSync(masked.mask_image)).toBe(true);
  await byId('view-compare').click();
  const slider = byId('compare-slider');
  await slider.focus();
  await page.keyboard.press('ArrowRight');
  await expect(slider).toHaveValue('50.5');
  await snap('flow-compare');

  // The strokes are still there when the brush opens again
  await byId('view-mask').click();
  await expect(byId('mask-canvas')).toHaveAttribute('data-painted', 'true');
  // Another picture starts without them, and a run does not send the old area
  await dragFiles(page, byId('source-slot'), [imageNamed('other.png')]);
  await expect(byId('source-slot')).toContainText('other.png');
  await expect(byId('mask-canvas')).not.toHaveAttribute('data-painted', 'true');
  await generate(4);
  expect((await lastRecipe()).mask_image ?? null).toBeNull();

  // Removing the picture blocks the run and offers the way on
  await byId('source-slot-remove').click();
  await expect(byId('action-blocked')).toBeVisible();
  await expect(byId('generate-btn')).toBeDisabled();
});

test('expert: Ctrl+K reaches ref_boost, shows its effect, and resets it', async () => {
  await dragFiles(page, byId('start-edit'), [picture]);
  await expect(byId('mask-canvas')).toBeVisible({ timeout: 15000 });
  await byId('tab-concept').click();
  await pick('ref_boost', 'edit.ref_boost');
  await expect(byId('tab-edit')).toHaveAttribute('aria-current', 'page');
  await expect(byId('advanced-settings')).toHaveAttribute('data-state', 'open');
  const row = page.locator('[data-setting-id="edit.ref_boost"]');
  await expect(row).toBeInViewport();
  await expect(row).toContainText('ref_boost');
  const range = row.locator('input[type=range]');
  await expect(range).toHaveValue('4');
  await range.focus();
  await page.keyboard.press('ArrowLeft');
  await expect(range).toHaveValue('3.9');
  await expect(row).toHaveAttribute('data-changed', /.*/);
  await snap('flow-advanced');
  await byId('prompt-input').fill('Make it red');
  await generate(2);
  expect((await lastRecipe()).ref_boost).toBeCloseTo(3.9);
  await byId('reset-edit.ref_boost').click();
  await expect(range).toHaveValue('4');

  // A setting that the chosen method ignores leads to the method first
  await byId('tab-upscale').click();
  await page.keyboard.press('Control+k');
  await byId('finder-input').fill('scale_by');
  await snap('flow-finder');
  await byId('finder-result-upscale.scale_by').click();
  await expect(page.locator('[data-setting-id="upscale.pipeline"]')).toBeInViewport();
});

test('drops: wrong files are explained, nothing navigates away, the second picture leaves the first alone', async () => {
  const url = page.url();
  const text = path.join(folder, 'notes.txt');
  const unsafe = path.join(folder, 'style.ckpt');
  writeFileSync(text, 'x');
  writeFileSync(unsafe, 'x');
  await dragFiles(page, byId('start-edit'), [text]);
  await expect(byId('notice')).toContainText('notes.txt');
  await dragFiles(page, byId('start-edit'), [unsafe]);
  await expect(byId('notice')).toContainText('.safetensors');
  await dragFiles(page, byId('topbar'), [picture]);
  await expect(byId('notice')).not.toContainText('style.ckpt');
  expect(page.url()).toBe(url);
  expect((await state()).artifacts).toHaveLength(0);
  // A broken picture is refused before a project is made for it
  const broken = path.join(folder, 'broken.png');
  writeFileSync(broken, 'x');
  await dragFiles(page, byId('start-edit'), [broken]);
  await expect(byId('notice')).toContainText('broken.png');
  expect((await state()).projects).toHaveLength(0);

  await dragFiles(page, byId('start-edit'), [imageNamed('first.png')]);
  await expect(byId('source-slot')).toContainText('first.png', { timeout: 15000 });
  await dragFiles(page, byId('source-b-slot'), [imageNamed('second.png')]);
  await expect(byId('source-b-slot')).toContainText('second.png');
  await expect(byId('source-slot')).toContainText('first.png');
  await byId('prompt-input').fill('Swap the outfit');
  await generate(3);
  const recipe = await lastRecipe();
  expect(recipe.source_image).toContain('first.png');
  expect(recipe.source_image_b).toContain('second.png');

  await dragFiles(page, byId('stage-drop'), [loraFile('ink.safetensors', 0)]);
  await expect(byId('lora-library-panel')).toContainText('ink', { timeout: 15000 });
});

test('LoRAs change places, and keep that order in the run', async () => {
  await byId('tab-loras').click();
  await dragFiles(page, byId('library-drop'), [loraFile('ink.safetensors', 0)]);
  await expect(page.locator('[data-testid^="installed-lora-"]')).toHaveCount(1, { timeout: 15000 });
  await dragFiles(page, byId('library-drop'), [loraFile('gouache.safetensors', 1)]);
  await expect(page.locator('[data-testid^="installed-lora-"]')).toHaveCount(2, { timeout: 15000 });
  for (const n of [0, 1]) {
    await byId('tab-loras').click();
    await page.locator('[data-testid^="use-lora-"]').nth(n).click();
    await expect(byId(`lora-item-${n}`)).toBeVisible();
  }
  await expect(byId('lora-stack-section')).toBeInViewport();
  await byId('prompt-input').fill('A quiet harbour');
  await generate(1);
  const before = (await lastRecipe()).loras.map(l => l.filename);
  await byId('lora-down-0').click();
  await generate(2);
  expect((await lastRecipe()).loras.map(l => l.filename)).toEqual([...before].reverse());
  await byId('lora-item-1').dragTo(byId('lora-item-0'));
  await generate(3);
  expect((await lastRecipe()).loras.map(l => l.filename)).toEqual(before);
});

test('separate Chinese text is announced, and left out of a batch', async () => {
  await byId('prompt-input').fill('A harbour');
  await pick('prompt_zh', 'concept.prompt_zh');
  await byId('prompt-zh-input').fill('港口');
  await expect(byId('chinese-in-use')).toBeVisible();
  await generate(1);
  expect((await lastRecipe()).prompt_zh).toBe('港口');
  await byId('batch-mode-toggle').check();
  await byId('batch-prompts-input').fill('A mill\n\nA tower');
  await generate(3);
  expect((await state()).artifacts.slice(0, 2).map(a => a.recipe.prompt_zh || '')).toEqual(['', '']);
  expect((await state()).artifacts.slice(0, 2).map(a => a.recipe.prompt).sort()).toEqual(['A mill', 'A tower']);
  await page.reload();
  await expect(byId('batch-prompts-input')).toHaveValue('A mill\nA tower', { timeout: 15000 });
});

/** Makes every run take a while, as on a real GPU. */
const slowRuns = ms =>
  app.evaluate(({ ipcMain }, delay) => {
    const call = ipcMain._invokeHandlers.get('studio:call');
    ipcMain.removeHandler('studio:call');
    ipcMain.handle('studio:call', async (event, method, params) => {
      if (method === 'job.run') await new Promise(resolve => setTimeout(resolve, delay));
      return call(event, method, params);
    });
  }, ms);

test('a finished run neither interrupts the brush nor moves someone who went on', async () => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await dragFiles(page, byId('start-edit'), [picture]);
  await expect(byId('mask-canvas')).toBeVisible({ timeout: 15000 });
  await byId('prompt-input').fill('Make it red');
  await slowRuns(1500);
  await byId('generate-btn').click();
  await expect(byId('project-select')).toBeDisabled();
  const box = await byId('mask-canvas').boundingBox();
  await page.mouse.move(box.x + 100, box.y + 100);
  await page.mouse.down();
  await expect(cards()).toHaveCount(2, { timeout: 15000 });
  await page.mouse.move(box.x + 200, box.y + 200, { steps: 3 });
  await page.mouse.up();
  await expect(byId('mask-canvas')).toHaveAttribute('data-painted', 'true');
  await expect(byId('notice')).toBeVisible();

  await byId('generate-btn').click();
  await byId('tab-concept').click();
  await expect(cards()).toHaveCount(3, { timeout: 15000 });
  await expect(byId('tab-concept')).toHaveAttribute('aria-current', 'page');
  await byId('tab-edit').click();
  await expect(byId('mask-canvas')).toHaveAttribute('data-painted', 'true');
  expect(existsSync((await lastRecipe()).mask_image)).toBe(true);
  expect(errors).toEqual([]);

  // After a restart the brushed area is back, so another version still changes only that part
  await page.reload();
  await expect(byId('mask-canvas').or(byId('stage-preview-img'))).toBeVisible({ timeout: 15000 });
  await byId('view-mask').click();
  await expect(byId('mask-canvas')).toHaveAttribute('data-painted', 'true');
  await byId('vary-btn').click();
  await expect(cards()).toHaveCount(4, { timeout: 15000 });
  expect((await lastRecipe()).mask_image).toBeTruthy();
});

test('an A/B test of a LoRA leaves the work alone, and using it goes back there', async () => {
  await dragFiles(page, byId('start-edit'), [picture]);
  await expect(byId('mask-canvas')).toBeVisible({ timeout: 15000 });
  await byId('prompt-input').fill('Make the hair red');
  await generate(2);
  await byId('tab-loras').click();
  await dragFiles(page, byId('library-drop'), [picture]);
  await expect(byId('notice')).toContainText('.safetensors');
  await expect(byId('tab-loras')).toHaveAttribute('aria-current', 'page');
  await byId('lora-subtab-store').click();
  await dragFiles(page, byId('library-drop'), [loraFile('ink.safetensors', 0), loraFile('gouache.safetensors', 1)]);
  const mine = page.locator('[data-testid^="installed-lora-"]').filter({ hasText: /ink|gouache/ });
  await expect(mine).toHaveCount(2, { timeout: 15000 });
  await mine.first().locator('[data-testid^="quick-test-"]').click();
  await expect(byId('quick-test-result-card')).toBeVisible({ timeout: 15000 });
  await mine.first().locator('[data-testid^="use-lora-"]').click();
  await expect(byId('tab-edit')).toHaveAttribute('aria-current', 'page');
  await expect(byId('prompt-input')).toHaveValue('Make the hair red');
  // Quick A/B runs in an isolated scratch project so it never pollutes the active project's picture history.
  await generate(3);
  expect((await lastRecipe()).loras).toHaveLength(1);
  await page.reload();
  await expect(byId('prompt-input')).toHaveValue('Make the hair red', { timeout: 15000 });
});

test('the words follow the picture, unless the person wrote their own', async () => {
  await byId('prompt-input').fill('A demon queen');
  await generate(1);
  await byId('prompt-input').fill('A silver knight');
  await generate(2);
  await cards().last().click();
  await byId('chain-to-pixel').click();
  await expect(byId('prompt-input')).toHaveValue('A demon queen');
  await cards().first().click();
  await byId('chain-to-pixel').click();
  await expect(byId('prompt-input')).toHaveValue('A silver knight');
  await byId('prompt-input').fill('My own words');
  await cards().last().click();
  await byId('chain-to-pixel').click();
  await expect(byId('prompt-input')).toHaveValue('My own words');
});

test('a reopened project keeps LoRAs, borrowed words and notes as they were', async () => {
  const library = page.locator('[data-testid^="installed-lora-"]');
  await byId('prompt-input').fill('A demon queen');
  await generate(1);
  await byId('prompt-input').fill('A silver knight');
  await generate(2);
  // A project of the earlier app: a LoRA whose family was not recognised, saved as "unknown"
  await byId('tab-loras').click();
  const good = loraFile('ink.safetensors', 0);
  const bad = path.join(folder, 'bad.safetensors');
  writeFileSync(bad, 'x');
  await dragFiles(page, byId('library-drop'), [bad, good]);
  await expect(library.filter({ hasText: 'ink' })).toHaveCount(1, { timeout: 15000 });
  await expect(byId('notice')).toContainText('bad.safetensors');
  await expect(byId('notice')).toContainText('ink.safetensors');
  const project = (await state()).active_project.id;
  await page.evaluate(
    id =>
      window.studio.call('job.run', {
        project_id: id,
        recipe: {
          mode: 'concept', pipeline: 'krea2', prompt: 'x', source_image: '',
          loras: [{ filename: 'ink.safetensors', strength: 0.7, family: 'unknown' }],
          lora_stack: [{ filename: 'ink.safetensors', strength: 0.7, family: 'unknown' }, { filename: 'other.safetensors', strength: 0.5, family: 'moss' }],
        },
      }),
    project,
  );
  await page.reload();
  await expect(cards()).toHaveCount(3, { timeout: 15000 });
  await generate(4);
  const again = await lastRecipe();
  expect(again.loras.map(l => l.filename)).toEqual(['ink.safetensors']);
  expect(again.lora_stack.map(l => l.filename)).toEqual(['ink.safetensors', 'other.safetensors']);

  // Words that came with a picture still give way to the next picture's after a restart
  await cards().last().click();
  await byId('chain-to-pixel').click();
  await expect(byId('prompt-input')).toHaveValue('A demon queen');
  await generate(5);
  await page.reload();
  await expect(byId('prompt-input')).toHaveValue('A demon queen', { timeout: 15000 });
  await cards().nth(3).click();
  await byId('chain-to-pixel').click();
  await expect(byId('prompt-input')).toHaveValue('A silver knight');

  // The sheet sample carries the whole instruction, which is not a note
  await byId('new-project-btn').click();
  await byId('sample-sheet-edit').click();
  await expect(byId('tab-sheet')).toHaveAttribute('aria-current', 'page');
  await expect(byId('prompt-input')).toHaveValue('');
});

test('a lost brush file is reported once and does not block the next run', async () => {
  await dragFiles(page, byId('start-edit'), [picture]);
  await expect(byId('mask-canvas')).toBeVisible({ timeout: 15000 });
  await brush();
  await byId('prompt-input').fill('Make it red');
  await generate(2);
  rmSync((await lastRecipe()).mask_image);
  await page.reload();
  await expect(byId('notice')).toBeVisible({ timeout: 15000 });
  await generate(3);
  expect((await lastRecipe()).mask_image ?? null).toBeNull();
});

test('small things that used to go wrong without a word', async () => {
  // Text typed before there is a project survives New Project
  await byId('prompt-input').fill('A mill');
  await byId('new-project-btn').click();
  await expect(byId('project-select')).not.toHaveValue('');
  await expect(byId('prompt-input')).toHaveValue('A mill');
  // The workflow shows without any picture
  await pick('graph', 'shared.compile');
  await byId('dry-compile-btn').click();
  await expect(byId('compiled-graph-json')).toBeVisible();
  // Escape in the finder gives the focus back
  await byId('prompt-input').focus();
  await page.keyboard.press('Control+k');
  await expect(byId('finder-input')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(byId('prompt-input')).toBeFocused();
  // A percent sign in the name, and the second picture chosen without dragging
  await dragFiles(page, byId('tab-edit'), [imageNamed('50% off.png')]);
  await expect(byId('mask-canvas')).toBeVisible({ timeout: 15000 });
  await byId('source-b-slot-pick').selectOption({ index: 1 });
  await expect(byId('source-b-slot')).toContainText('50% off.png');
  // An enlargement without a picture needs words
  await byId('source-slot-remove').click();
  await byId('tab-upscale').click();
  await byId('method-change').click();
  await byId('method-krea2_dual_15x').check();
  await expect(byId('generate-btn')).toBeDisabled();
  await byId('prompt-input').fill('A knight');
  await expect(byId('generate-btn')).toBeEnabled();
});

test('game UI: a kit is stretched, corrected in one part and exported; icons and a screen follow', async () => {
  await byId('start-ui').click();
  await byId('method-ui_kit').check();
  await expect(byId('source-slot')).toBeVisible();
  await byId('prompt-input').fill('Aged bronze frame, navy faces');
  await generate(1);
  await byId('view-kit').click();
  await expect(byId('kit-view').locator('figure')).toHaveCount(7);

  // Stretching moves the size of the button, never the width of its corners; the close button stays as it is.
  const look = part =>
    byId(`kit-part-${part}`).locator('[role=img]').evaluate(el => ({ width: el.offsetWidth, corners: el.style.borderImageWidth, src: el.style.borderImageSource }));
  const [button, close] = [await look('button'), await look('close')];
  await page.locator('#kit-wide').fill('2');
  await byId('kit-state-hover').click();
  const wider = await look('button');
  expect(wider.width).toBeGreaterThan(button.width * 1.8);
  expect(wider.corners).toBe(button.corners);
  expect(wider.src).toContain('button_hover.png');
  expect((await look('close')).width).toBe(close.width);
  await snap('ui-kit');

  const first = (await state()).artifacts[0].extras.ui;
  await byId('kit-redo-tab').click();
  await expect(cards()).toHaveCount(2, { timeout: 20000 });
  await expect(byId('run-progress')).toHaveCount(0);
  await expect(byId('kit-view')).toBeVisible();
  const second = (await state()).artifacts[0];
  expect(second.extras.ui.drawn).toEqual(['tab']);
  const read = (ui, name) => readFileSync(path.join(ui.folder, name));
  expect(read(second.extras.ui, 'panel.png').equals(read(first, 'panel.png'))).toBe(true);

  mkdirSync(path.join(folder, 'export'));
  // Windows runners give a short temp path (RUNNER~1); the app reports the full one.
  const target = realpathSync.native(path.join(folder, 'export'));
  await app.evaluate(({ dialog }, dir) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
  }, target);
  await byId('export-btn').click();
  await expect(byId('notice')).toContainText(target);
  expect(existsSync(path.join(target, `ui_kit_${second.id.slice(-6)}`, 'ui_kit.json'))).toBe(true);

  await byId('method-ui_icons').check();
  await expect(byId('source-slot')).toHaveCount(0);
  await expect(byId('action-blocked')).toBeVisible();
  // The description of the screen would put its frame around every icon.
  await expect(byId('prompt-input')).toHaveValue('');
  await byId('ui-items-input').fill('iron sword\n\nred potion');
  await expect(byId('action-blocked')).toHaveCount(0);
  await generate(3);
  expect((await state()).artifacts[0].extras.ui.manifest.icons.map(i => i.item)).toEqual(['iron sword', 'red potion']);
  await snap('ui-icons');

  await byId('method-ui_screen').check();
  await expect(byId('prompt-input')).toHaveValue('Aged bronze frame, navy faces');
  await byId('ui-look-pixel').click();
  await generate(4);
  // Every drawn pixel covers the same whole number of screen pixels.
  const times = await byId('stage-preview-img').evaluate(el => (el.getBoundingClientRect().width * devicePixelRatio) / (el.naturalWidth / 8));
  expect(times).toBeGreaterThanOrEqual(1);
  expect(Math.abs(times - Math.round(times))).toBeLessThan(0.01);
  await snap('ui-screen');

  // Going on from a screen means building its parts, in the same style.
  await byId('chain-to-ui').click();
  await expect(byId('method-ui_kit')).toBeChecked();
  await expect(byId('source-slot').locator('img')).toBeVisible();

  // The project opens again as it was left.
  await page.reload();
  await expect(byId('tab-ui')).toHaveAttribute('aria-current', 'page');
  await expect(byId('method-ui_screen')).toBeChecked();
  await expect(byId('ui-look-pixel')).toHaveAttribute('aria-pressed', 'true');
});

test('nothing is cut off at common sizes, and Chinese screens are in Chinese', async () => {
  await inLanguage('zh-CN');
  await snap('home-zh');
  await dragFiles(page, byId('start-edit'), [picture]);
  await expect(byId('mask-canvas')).toBeVisible({ timeout: 15000 });
  await byId('advanced-toggle').click();
  for (const [width, height] of [[960, 680], [960, 700], [1280, 720], [1440, 900], [1920, 1080]]) {
    await page.setViewportSize({ width, height });
    for (const mode of ['concept', 'style', 'sheet', 'pose', 'pixel', 'ui', 'edit', 'upscale']) {
      await byId(`tab-${mode}`).click();
      await expect(byId(`tab-${mode}`)).toHaveAttribute('aria-current', 'page');
      const where = `${mode} at ${width}×${height}`;
      await expect(byId('generate-btn'), where).toBeInViewport({ ratio: 1 });
      const cut = await page.evaluate(() =>
        [document.documentElement, ...document.querySelectorAll('.topbar, .tabs, .recipe-panel, .action-bar, .stage, .stage-toolbar, .chain-bar, .history')]
          .filter(el => el.scrollWidth > el.clientWidth + 1)
          .map(el => el.className || el.tagName),
      );
      expect(cut, where).toEqual([]);
      if (width === 1440) {
        const english = await page.evaluate(() => {
          const known = /^(LoRA|LoRAs|NSFW|QA|EN|PNG|MOSS|Krea|Image|ComfyUI|SG|Apache-?|MOSS-Image|Z-Image|px|Ctrl|K|png|Turbo|Anima|GPU|CPU|Civitai|Qwen3-VL|Qwen|JoyCaption|Danbooru|CSD|WD-EVA02|WD-EVA|ONNX|VRAM|HDR)$/;
          const found = [];
          const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          while (walk.nextNode()) {
            const el = walk.currentNode.parentElement;
            if (el.closest('.setting-raw, .topbar, script, style, svg, .history-card, [data-testid=source-slot]') || !el.getClientRects().length) continue;
            for (const word of walk.currentNode.textContent.match(/[A-Za-z][A-Za-z.-]{2,}/g) ?? []) if (!known.test(word)) found.push(word);
          }
          return found;
        });
        expect(english, where).toEqual([]);
        await snap(`mode-${mode}-zh`);
      }
    }
    if (width === 960) await snap(`small-${height}`);
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await inLanguage('en');
  await byId('theme-toggle').click();
  await byId('tab-edit').click();
  await snap('edit-en-dark');
});

test('models page: installs state, a new model folder, and projects moving to another folder', async () => {
  await byId('tab-loras').click();
  await byId('lora-subtab-models').click();
  const panel = byId('lora-models-panel');
  await expect(panel.getByText(/绘图引擎|Drawing engine/)).toBeVisible();
  await expect(panel.getByText(/Krea 2 Turbo/).first()).toBeVisible();
  await expect(panel).toContainText(path.join(folder, 'models'));
  await snap('models-page');

  // The system's folder dialog answers with a folder of the test.
  const other = path.join(folder, 'other disk');
  mkdirSync(other);
  await app.evaluate(({ dialog }, answer) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [answer] });
  }, other);
  const place = panel.getByRole('group', { name: /^(模型|Models)/ });
  await place.getByRole('button', { name: /更改|Change/ }).click();
  await place.getByRole('button', { name: /^(应用|使用|确定|Apply|Use)/ }).click();
  await expect.poll(async () => (await state()).models.primary_dir).toBe(other);

  // This start was given its data folder, so it cannot be changed here.
  await expect(byId('data-folder')).toContainText(/启动参数|start option/);
});
