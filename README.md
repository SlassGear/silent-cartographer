<div align="center">
  <p>
    <img src="docs/assets/sg-05-cart-256.png" alt="SG-05 The Silent Cartographer cartridge" width="128" height="128" />
    &nbsp;&nbsp;&nbsp;&nbsp;
    <img src="docs/assets/sg-05-unit-256.png" alt="SG-05 The Silent Cartographer unit" width="128" height="128" />
  </p>

  <h1>SG-05 The Silent Cartographer</h1>

  <p>
    <strong>Local image and style workshop for games and concept art</strong> · Krea 2, MOSS-Image and Z-Image in one desktop app, CLI and agent Skill<br />
    <sub>SG-05 安静制图机 · Part of <a href="https://slassgear.com">SlassGear</a> · Formerly <em>Krea Image Studio</em></sub>
  </p>

  <p>
    <a href="https://slassgear.com/en/tools/silent-cartographer/"><img src="https://img.shields.io/badge/installers-under%20review-D97706" alt="Installers are under review" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-FSL--1.1--MIT-3B82F6.svg" alt="License: FSL-1.1-MIT" /></a>
    <img src="https://img.shields.io/badge/platform-Windows%20x64%20%7C%20Linux%20x64-252A34.svg" alt="Windows x64 and Linux x64" />
    <img src="https://img.shields.io/badge/VRAM-12%20GB-252A34.svg" alt="Built for 12 GB VRAM" />
    <img src="https://img.shields.io/badge/runs-100%25%20local-252A34.svg" alt="Runs locally" />
  </p>
</div>

<p align="center">
  <img src="docs/screenshots/01-workspace-slassgear.png" alt="Brushing the part to change, SlassGear dark theme" width="49%" />
  <img src="docs/screenshots/02-workbench-light.png" alt="Pixel art result with its history, light theme" width="49%" />
</p>
<p align="center">
  <img src="docs/screenshots/03-about-nameplate.png" alt="SG-05 The Silent Cartographer unit nameplate" width="49%" />
  <img src="docs/screenshots/04-cartridge-loading.png" alt="Cartridge loading: insert, power on, survey sweep" width="49%" />
</p>

**English** — The Silent Cartographer is a desktop app and CLI for making game and concept art with local image models. Write a prompt or bring a reference, then generate concepts, transfer a style, turn a character into a four-view sheet, edit and inpaint, transfer a pose, forge pixel sprites, design game UI, or upscale to 4K/6K, and route any result straight into the next mode. It runs **Krea 2 (Raw/Turbo)**, **MOSS-Image (Base/SFT)** and **Z-Image (Base/Turbo)** through ComfyUI on your own GPU, tuned for 12 GB of VRAM; nothing is uploaded. A zero-GPU fixture backend lets you try every mode before downloading any weights.

**简体中文** — The Silent Cartographer（SG-05 安静制图机）是用本地图像模型做游戏美术和概念设计的桌面应用和命令行工具。写提示词或导入参考图后，可以出概念图、迁移风格、把角色做成四视图、编辑和局部重绘、迁移姿势、锻造像素精灵、设计游戏界面，或放大到 4K/6K，并把任何结果一键送进下一个模式。底层通过 ComfyUI 在本机 GPU 上运行 **Krea 2（Raw/Turbo）**、**MOSS-Image（Base/SFT）** 和 **Z-Image（Base/Turbo）**，按 12 GB 显存调优，图片不上传。内置零 GPU 示例后端，下载权重前就能把每个模式走一遍。

## Finding your way

The app shows what a job needs first: a picture or a description, then **Generate**. Everything else sits in **Advanced**, closed until you want it.

- **Create** and **Refine** group the eight functions; **LoRA & models** is on the right. Start by writing a sentence, or drop a picture on the function that should use it.
- **Drag anywhere it lights up**: picture files and pictures from the history go into picture boxes or onto a function, `.safetensors` files go into the LoRA library, and loaded LoRAs can be reordered. Every drag also has a button.
- **`Ctrl+K`** finds any setting by name, effect or CLI parameter, such as `ref_boost`, and takes you to it. Each setting says what it affects, and can go back to its default.
- The line above **Generate** says what will run, or what is still missing and where to fix it.

## The nine modes

Domain boundaries and vocabulary live in [CONTEXT.md](CONTEXT.md).

1. **Concept & T2I (`concept`)** — single-pass (`krea2`, `moss`, `zimage`) and dual-pass (`moss+krea2` composition lock + stylization, `zimage+krea2` East-Asian portrait + 4K texture, `krea2+zimage` strong style + face refinement), **397 curated bilingual style presets**, 5-slot LoRA stacking, and an opt-in NSFW profile.
2. **Style Transfer (`style`)** — zero-shot `krea2_style_reference.safetensors` or MOSS + Krea 2 LoRA transfer for style-consistent character lineups.
3. **Character Sheet (`sheet`)** — one reference → `2000×1200` four-view turnaround (`QuadView_krea2_v1` / `Krea2 Identity Edit V2`) sliced into `portrait`, `front`, `side`, `back`, ready for SG-01 Rift Frame.
4. **Edit & Inpaint (`edit`)** — single- and dual-image instruction editing (`Krea2 Edit V2` non-commercial or Apache-2.0 `MOSS-Image-Edit`), a brush that saves the area as you paint, and mask inpainting.
5. **Pose Transfer (`pose`)** — reference pose control (`Z-Image-Turbo-Fun-Controlnet-Union-2.1` or MOSS-Image color/depth control) with an optional Krea 2 stylization pass.
6. **Pixel Art Forge (`pixel`)** — `Krea 2 + k2-pixel32/64/128` from a description, with sampling on the drawn pixel grid (alpha-weighted downsampling when there is none), border cutout, `<=32`-color palette quantization and hard binary alpha.
7. **Game UI (`ui`)** — from one description, with an optional reference screen: a whole screen at about 4 MP (2 MP when it follows a reference) with readable Chinese text, a **kit** of transparent parts (panel, title plate, button, tab, item slot, close button, bar) with nine-slice margins and four button states, or a set of 32/64/128 px **pixel icons**. Screens and kits come in a painted and a pixel look; kits are plain PNG files plus `ui_kit.json`.
8. **4K / 6K Super-Resolution (`upscale`)** — `4x SR + Tiled VAE + Krea 2 3-step`, Krea 2 dual-pass `bislerp 1.5x`, and `Ultimate SD Upscale`, with MKL ColorMatch and an A/B split slider.
9. **LoRA & Model Lab (`loras`)** — 7 model groups pinned by SHA-256, `~/Models/shared` reuse (existing weights are never downloaded again), licenses, offline bundles and an `ai-toolkit` dataset exporter.

## Quick start

The installers for Windows x64 and Linux x64 are under review and not offered for download for now; [slassgear.com](https://slassgear.com/en/tools/silent-cartographer/) says when they are back. They bring their own Python and a `silent-cartographer` CLI under `resources/studio/bin`. **LoRA & models → Base Models** installs the drawing engine (ComfyUI with PyTorch, about 4 GB) and the model groups, checks and repairs them, and imports offline bundles. Models, runtime and projects can each go to another disk there. A ComfyUI that already runs at `http://127.0.0.1:8188` is used first, and `SILENT_CARTOGRAPHER_COMFY_URL` names the only one to use; without either and without the engine, the app runs the zero-GPU sample backend.

The engine and the models are kept by [kakunouko](https://github.com/SlassGear/kakunouko) and shared with other SG tools.

From source:

```bash
# Desktop app in zero-GPU fixture mode
npm --prefix desktop install
python3 desktop/package.py kit
npm --prefix desktop run build
SILENT_CARTOGRAPHER_TEST_BACKEND=fixture npm --prefix desktop start

# CLI: the same projects as the desktop app
python3.12 -m pip install -e .
silent-cartographer doctor --json
silent-cartographer --backend fixture pixel --prompt "chibi demon queen" --pixel-grid 64 --max-colors 32 -o out/queen64.png --json
silent-cartographer --backend fixture ui --make kit --look pixel --prompt "aged bronze frame" --export-dir out/kit --json
```

Click **[SG-05]** in the top bar for the unit nameplate. The theme button in the top bar cycles light → dark → **SlassGear Dark**; the default theme is unchanged.

### Coming from Krea Image Studio

The Silent Cartographer used to be Krea Image Studio. The first start of the desktop app or the CLI moves the old data once: `~/.local/share/krea-image-studio` becomes `~/.local/share/silent-cartographer`, and the paths stored in projects follow. The desktop profile moves the same way (`Krea Image Studio` → `The Silent Cartographer` under the app data folder). Close Krea Image Studio first; if it is still running, the move is refused and nothing changes. Model weights stay in `~/Models/shared` and are not downloaded again.

The old `krea-studio` command and the `KREA_STUDIO_*` variables are no longer recognised: use `silent-cartographer` and `SILENT_CARTOGRAPHER_*`.

## CLI (`silent-cartographer`) & Agent Skill

`silent-cartographer` exposes the desktop app's capabilities on the same project store (`--data-dir` or `SILENT_CARTOGRAPHER_DATA_DIR` picks the folder; stdout is one JSON document). `silent-cartographer kakunouko` moves folders, repairs, and shows disk usage.

```bash
silent-cartographer styles search --query "gothic" --json
silent-cartographer compile --mode concept --pipeline moss+krea2 --prompt "two-handed sword" --json
silent-cartographer qa out/queen64.png --mode pixel --json
```

For agent workflows see [skills/silent-cartographer/SKILL.md](skills/silent-cartographer/SKILL.md); `make install-skill` links it into `~/.agents/skills/silent-cartographer`.

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v   # Python tests, no GPU
npm --prefix desktop run build                            # typecheck + Vite bundle
npm --prefix desktop test                                 # headless Electron E2E (Xvfb on Linux)
python3 desktop/branding/build_icons.py                   # desktop icons from the SG-05 cartridge pixels
python3 desktop/package.py kit                            # the kakunouko program, needed by the tests and the app
python3 desktop/package.py desktop                        # stage the bundled Python, wheels and source
npm --prefix desktop run pack                             # installers in desktop/release
```

Pushing a `v*` tag builds and tests the Windows and Linux installers in CI and attaches them to a draft release.

## License

The Silent Cartographer is licensed under the **[Functional Source License, Version 1.1, MIT Future License (`FSL-1.1-MIT`)](LICENSE)**:

- **Free for personal & commercial use**: individuals, indie teams and studios may use it free of charge, and may pass on free copies that keep the copyright notice and the license.
- **No commercial competing use, paid reselling, or hosted substitutes**: for 2 years from each version's release, you may not sell it, repackage or rebrand it as a competing commercial product, or offer it as a paid hosted service.
- **Converts to MIT after 2 years**: each version becomes available under the MIT License on the second anniversary of its release.
- **Your outputs**: SlassGear claims no rights or royalties over what you create.
- **SlassGear visual identity**: the names, logos, animations and machine artwork are not covered by this license, nor by MIT later. They are under [LICENSE-VI.md](LICENSE-VI.md).
- **Third-party components and models** stay under their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).

**简体中文说明**：本软件采用 **[`FSL-1.1-MIT`](LICENSE)**（功能源许可，2 年后自动转 MIT），以英文许可正文为准。个人、独立团队和公司都可以免费使用，包括商用；保留版权和许可声明即可免费转发。每个版本发布后 2 年内，禁止收费倒卖、套壳竞品和收费托管；满 2 年后该版本自动转为 MIT。SlassGear 对你的产出不主张任何权利；SlassGear 的名称、标志、动画和机体图片（VI）不在本许可范围内，按 [LICENSE-VI.md](LICENSE-VI.md) 使用；第三方组件和 AI 模型各按 [THIRD_PARTY.md](THIRD_PARTY.md) 所列的原许可。

Models and LoRAs have their own licenses, and some are non-commercial; see [THIRD_PARTY.md](THIRD_PARTY.md).

## The unit

<p align="center"><img src="docs/assets/sg-05-3view.png" alt="SG-05 The Silent Cartographer orthographic views: front, side, back" width="88%" /></p>

## More from SlassGear

- **[SG-00 Magi Dock](https://github.com/SlassGear/magi-dock)** — 代理指挥台 · Multi-agent AI coding workbench (`#F59E0B`)
- **[SG-01 Rift Frame](https://github.com/SlassGear/rift-frame)** — 像素角色工坊 · Pixel character animation workshop (`#F43F5E`)
- **[SG-02 Null Matte](https://github.com/SlassGear/null-matte)** — 序列帧抠图工坊 · Browser-native sprite sheet chroma-key workbench (`#22D3EE`)
- **[SG-03 Tape Deck](https://github.com/SlassGear/tape-deck)** — 本地作曲工坊 · Offline local AI music studio (`#4ADE80`)
- **[SG-04 Shot Rail](https://slassgear.com/tools/shot-rail/)** — 视频导演台 · Local AI video director's desk (`#A855F7`)
- **SG-05 The Silent Cartographer** *(this repo)* — 安静制图机 · Local image and style workshop (`#3B82F6`)

<sub>Tool hangar & downloads: <a href="https://slassgear.com">slassgear.com</a> · Made by <b>winkidney</b></sub>
