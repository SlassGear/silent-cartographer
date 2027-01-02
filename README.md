<div align="center">
  <p>
    <img src="docs/assets/sg-05-cart-256.png" alt="SG-05 The Silent Cartographer cartridge" width="128" height="128" />
    &nbsp;&nbsp;&nbsp;&nbsp;
    <img src="docs/assets/sg-05-unit-256.png" alt="SG-05 The Silent Cartographer unit" width="128" height="128" />
  </p>

  <h1>SG-05 The Silent Cartographer</h1>

  <p>
    <strong>Local 4-engine image &amp; style workshop for games, anime and concept art</strong> · Krea 2, MOSS-Image, Z-Image &amp; Anima in one Calm-UI desktop app, CLI and Agent Skill<br />
    <sub>SG-05 安静制图机 V2.1 · Part of <a href="https://slassgear.com">SlassGear</a> · Formerly <em>Krea Image Studio</em></sub>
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

**English** — The Silent Cartographer (V2.1) is a local-first desktop app, CLI, and Agent Skill for making game, anime, and concept art with local open weights. Write a prompt, pick from **48 curated presets (+ 112 `@variant`s)** or **397 upgraded bilingual styles**, reverse-engineer the visual DNA of any reference image, then generate concepts, anime illustrations, style-locked lineups, four-view turnaround sheets, edits and inpaints, pose transfers, pixel sprites, game UI kits, or 4K/6K renders — chaining any result straight into the next mode. Under the hood it orchestrates four local engines through ComfyUI — **Krea 2 (Turbo/Raw)**, **MOSS-Image (SFT)**, **Z-Image (Base/Turbo)**, and **Anima (2D Anime)** (explicitly no FLUX.2) — tuned for **12 GB VRAM** with zero cloud uploads and a zero-GPU fixture backend to explore every workflow before downloading weights.

**简体中文** — The Silent Cartographer V2.1（SG-05 安静制图机）是用本地开源图像模型做游戏美术、二次元插画与概念设计的桌面应用、命令行工具和 Agent Skill。输入提示词、挑选 **48 个精选配方（含 112 个 `@variant` 变体）** 或 **397 套升级双语画风**，或直接用 **GPU 画风逆向** 解析参考图视觉基因，即可出概念图、二次元插画、风格一致角色队列、四视图设定稿、编辑与局部重绘、姿势迁移、像素精灵、游戏 UI 套件或 4K/6K 超分大图，任何产出都能一键送入下一个模式。底层通过 ComfyUI 调度四套本地引擎——**Krea 2（Turbo/Raw）**、**MOSS-Image（SFT）**、**Z-Image（Base/Turbo）** 与 **Anima（二次元专用）**（明确不含 FLUX.2），按 **12 GB 显存** 调优，全程零云端上传，内置零 GPU 示例后端便于下载权重前完整体验。

## The 4-Engine Local Lineup (No FLUX.2)

| Engine | Role in V2.1 | Key Pipelines | License Note |
| :--- | :--- | :--- | :--- |
| **Krea 2 (Turbo / Raw)** | Fast stylization, 2.5D/concept polish, style transfer, pixel sprites, 4K/6K refine | `krea2`, `krea2_style_ref`, `krea2_identity_sheet`, `krea2_edit_v2`, `krea2_inpaint`, `krea2_pixel`, `sr4x_krea2_4k` | Krea 2 Community License (`krea2-identity-edit` is Non-Commercial) |
| **MOSS-Image (SFT)** | Complex compositions, strict Chinese/English layout & text, commercial editing, Game UI | `moss`, `moss+krea2`, `moss_edit`, `moss_depth`, `ui_screen`, `ui_kit` | **Apache-2.0** (fully commercial-friendly) |
| **Z-Image (Base / Turbo)** | East-Asian photorealism, natural texture polish (`--full-image-polish`), fast pose control | `zimage`, `zimage+krea2`, `krea2+zimage`, `zimage_pose`, `zimage_pose+krea2` | **Apache-2.0** (fully commercial-friendly) |
| **Anima (Aesthetic v1.1 + Turbo + LLLite)** | Native 2D anime, cel shading, Danbooru-tag art, pose/lineart/depth/inpaint (`qwen_image_vae` reused) | `anima`, `anima_pose`, `anima_inpaint` | CircleStone NC v1.2 (**generated outputs 100% commercial-OK**; weights non-commercial) |

## Calm-UI V2.1 & Core Highlights

- **Calm-UI progressive disclosure** — shows only what the current job needs (prompt, preset/style, reference, **Generate**), keeping low-level sampler dials tucked inside **Advanced** until opened. Press **`Ctrl+K`** to jump to any setting by name, effect, or CLI flag, or drag images and `.safetensors` LoRAs straight onto slots.
- **48 Curated Presets (+ 112 `@variant`s) & 5-Rail Visual Director** — compose lighting, medium, camera, palette, and finish across **36 visual building blocks** without memorizing prompt incantations.
- **Preserved Crown Jewels**:
  - **397 Upgraded Bilingual Styles (`styles`)** — searchable English/Chinese style presets with upgraded prompt metadata.
  - **Pixel Art Forge (`pixel`)** — `Krea 2 + k2-pixel32/64/128` (MIT) with grid-aligned sampling, automatic border cutout, hard binary alpha, and `<=32`-color quantization ready for `pixel-asset-studio` / SG-01 Rift Frame.
  - **Game UI Workbench (`ui`)** — painted or pixel-art **whole screens** with readable Chinese/English text, **nine-slice kits** (panel, title, button, tab, slot, close, bar + 4 button states + `ui_kit.json`), and **32/64/128 px icon sets**, with single-part redraw (`--from-kit`).
- **Painless LoRA Lab (`loras`)** — browse the remote `slassgear.com` registry or install any HuggingFace/ModelScope/Civitai/direct URL with `safetensors` header audit, auto-route dual-pass bridges (`--auto-route`), run same-seed **A/B `quick-test`** or **4-tile `strength-sweep`**, check family stacking `budget`, manage Civitai API tokens (`0600`), and export `ai-toolkit` training kits (`krea2`, `moss`, `zimage`, `anima`).
- **GPU Style Reverse (`reverse`)** — extract palette, lighting, medium, camera, and Danbooru tags from any reference via local **Qwen3-VL-4B/8B GGUF + WD-EVA02-Large-Tagger-v3 ONNX** (zero `.pth` pickle weights, plus automatic CPU fallback), toggle **Keep** dimensions, and compile into `stay_close`, `fresh_twist`, or `mashup` recipes.
- **7-Domain Objective QA Gate (`qa` & `qa-gate`)** — 100-point automated scoring across 6 image domains (`concept_style`, `pixel_art`, `character_sheet`, `edit_inpaint`, `ui_kit`, `upscale`) + pre-render recipe linter, Two-Tier Severity, machine-executable `apply-fix`, and full catalog/reverse/preset release checks (`qa-gate report`).
- **10 SHA-256-Pinned Model Groups & Remote ComfyUI** — managed via [kakunouko](https://github.com/SlassGear/kakunouko) with automatic `~/Models/shared` weight reuse (Anima reuses Krea 2's `qwen_image_vae.safetensors`), offline bundles, and one-command remote ComfyUI switching (`runtime set-remote`).

## Modes at a Glance

Domain boundaries and vocabulary live in [CONTEXT.md](CONTEXT.md).

1. **Concept & T2I (`concept`)** — `moss+krea2`, `krea2`, `moss`, `zimage`, `zimage+krea2`, `krea2+zimage` (face-ROI or `--full-image-polish`), and `anima` (Base 32-step or Turbo 10-step).
2. **Style Transfer (`style`)** — zero-shot `krea2_style_ref` or `moss+krea2` for style-consistent character lineups.
3. **Character Sheet (`sheet`)** — `2000×1200` four-view turnaround (`krea2_identity_sheet` / `krea2_quadview`) auto-sliced into `portrait`, `front`, `side`, `back`.
4. **Edit & Inpaint (`edit`)** — commercial Apache-2.0 `moss_edit`, high-likeness single/dual-image `krea2_edit_v2` (non-commercial), `krea2_inpaint`, and `anima_inpaint`.
5. **Pose Transfer (`pose`)** — `zimage_pose`, `zimage_pose+krea2`, `moss_depth`, and `anima_pose` (LLLite pose/depth/lineart).
6. **Pixel Art Forge (`pixel`)** — `32/64/128` px crisp game sprites with binary alpha and palette quantization.
7. **Game UI (`ui`)** — `ui_screen`, `ui_kit` (nine-slice + 4 states), and `ui_icons`.
8. **4K / 6K Super-Resolution (`upscale`)** — `sr4x_krea2_4k`, `krea2_dual_15x`, and `usdu_4k` with MKL ColorMatch and A/B split view.
9. **GPU Style Reverse (`reverse`)** — `reverse analyze` & `reverse compile` turning reference art into editable multi-engine recipes.
10. **LoRA & Model Lab (`loras` / `models`)** — 10 SHA-256 model groups, Painless LoRA install/sweep/budget, offline bundles, and `ai-toolkit` export.

## Quick start

The installers for Windows x64 and Linux x64 are under review; [slassgear.com](https://slassgear.com/en/tools/silent-cartographer/) announces when downloads reopen. From source:

```bash
# Desktop app in zero-GPU fixture mode
npm --prefix desktop install
python3 desktop/package.py kit
npm --prefix desktop run build
SILENT_CARTOGRAPHER_TEST_BACKEND=fixture npm --prefix desktop start

# CLI (shares the same project store as the desktop app; 62 commands with --json)
python3.12 -m pip install -e .
silent-cartographer doctor --json
silent-cartographer presets list --query "anime" --json
silent-cartographer blocks list --json
silent-cartographer --backend fixture gen --pipeline anima --fast-8step --prompt "1girl, silver hair, moonlit shrine" -o out/shrine.png --json
silent-cartographer --backend fixture pixel --prompt "chibi demon queen" --pixel-grid 64 --max-colors 32 -o out/queen64.png --json
silent-cartographer --backend fixture ui --make kit --look pixel --prompt-zh "青铜边框奇幻界面" --export-dir out/kit --json
silent-cartographer reverse analyze out/shrine.png --vlm-profile cpu_only --json
silent-cartographer qa out/queen64.png --mode pixel --json
silent-cartographer qa-gate report --json
```

Click **[SG-05]** in the top bar for the unit nameplate, or toggle themes (light → dark → **SlassGear Dark**). Point CLI or desktop runs at a remote ComfyUI server anytime with `silent-cartographer runtime set-remote http://<host>:8188`.

### Coming from Krea Image Studio

First start migrates `~/.local/share/krea-image-studio` → `~/.local/share/silent-cartographer` (and the desktop profile folder) automatically once the old app is closed. Weights in `~/Models/shared` are reused without re-downloading. Use `silent-cartographer` and `SILENT_CARTOGRAPHER_*` instead of `krea-studio` / `KREA_STUDIO_*`.

## Documentation Index

| Document | Audience & Contents |
| :--- | :--- |
| [docs/USER_MANUAL.md](docs/USER_MANUAL.md) | End-user guide to Calm-UI V2.1, all modes, Style Reverse, Painless LoRA, and CLI usage |
| [docs/CARTOGRAPHER_HANDBOOK.md](docs/CARTOGRAPHER_HANDBOOK.md) | Prompt craft, 4-engine recipes, Anima/Krea 2/MOSS/Z-Image playbooks, and LoRA tuning |
| [docs/USER_STORIES.md](docs/USER_STORIES.md) | End-to-end production scenarios for indie game teams, anime illustrators, and AI agents |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | Local & remote ComfyUI operations, 12 GB VRAM troubleshooting, offline bundles, and recovery |
| [docs/MODEL_SURVEY_2027.md](docs/MODEL_SURVEY_2027.md) | Benchmark survey behind the V2.1 4-engine selection (and why FLUX.2 is excluded) |
| [docs/DESIGN_INFORMATION_ARCHITECTURE.md](docs/DESIGN_INFORMATION_ARCHITECTURE.md) | Calm-UI V2.1 information architecture, 48 presets, 5-rail visual blocks, and workflow design |
| [docs/QA_SPEC.md](docs/QA_SPEC.md) & [docs/QA_REPORT.md](docs/QA_REPORT.md) | 7-domain 100-point QA specification, Two-Tier Severity rules, and release gate report |
| [skills/silent-cartographer/SKILL.md](skills/silent-cartographer/SKILL.md) | Compact Agent Skill (`make install-skill` links into `~/.agents/skills/silent-cartographer`) |
| [THIRD_PARTY.md](THIRD_PARTY.md) | Complete model, LoRA, runtime, and package license inventory |

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v   # Python tests (no GPU required)
npm --prefix desktop run build                            # TypeScript check + Vite bundle
npm --prefix desktop test                                 # Headless Electron E2E (Xvfb on Linux)
python3 desktop/branding/build_icons.py                   # Rebuild desktop icons from SG-05 pixels
python3 desktop/package.py kit                            # Stage kakunouko binary
python3 desktop/package.py desktop                        # Stage bundled Python, wheels, and source
npm --prefix desktop run pack                             # Build installers in desktop/release
```

## License

The Silent Cartographer is licensed under the **[Functional Source License, Version 1.1, MIT Future License (`FSL-1.1-MIT`)](LICENSE)**:

- **Free for personal & commercial use**: individuals, indie teams and studios may use it free of charge, and may pass on free copies that keep the copyright notice and the license.
- **No commercial competing use, paid reselling, or hosted substitutes**: for 2 years from each version's release, you may not sell it, repackage or rebrand it as a competing commercial product, or offer it as a paid hosted service.
- **Converts to MIT after 2 years**: each version becomes available under the MIT License on the second anniversary of its release.
- **Your outputs**: SlassGear claims no rights or royalties over what you create.
- **SlassGear visual identity**: names, logos, animations and machine artwork are under [LICENSE-VI.md](LICENSE-VI.md).
- **Third-party components and models** stay under their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).

**简体中文说明**：本软件采用 **[`FSL-1.1-MIT`](LICENSE)**（功能源许可，2 年后自动转 MIT），以英文许可正文为准。个人、独立团队和公司均可免费用于个人及商业项目；保留版权与许可声明即可免费转发；每个版本发布后 2 年内禁止收费倒卖、套壳竞品与收费托管，满 2 年自动转为 MIT。SlassGear 对你的产出不主张任何权利；品牌 VI 按 [LICENSE-VI.md](LICENSE-VI.md) 使用；第三方组件与 AI 模型各按 [THIRD_PARTY.md](THIRD_PARTY.md) 所列原许可。

## The unit

<p align="center"><img src="docs/assets/sg-05-3view.png" alt="SG-05 The Silent Cartographer orthographic views: front, side, back" width="88%" /></p>

## More from SlassGear

- **[SG-00 Magi Dock](https://github.com/SlassGear/magi-dock)** — 代理指挥台 · Multi-agent AI coding workbench (`#F59E0B`)
- **[SG-01 Rift Frame](https://github.com/SlassGear/rift-frame)** — 像素角色工坊 · Pixel character animation workshop (`#F43F5E`)
- **[SG-02 Null Matte](https://github.com/SlassGear/null-matte)** — 序列帧抠图工坊 · Browser-native sprite sheet chroma-key workbench (`#22D3EE`)
- **[SG-03 Tape Deck](https://github.com/SlassGear/tape-deck)** — 本地作曲工坊 · Offline local AI music studio (`#4ADE80`)
- **[SG-04 Shot Rail](https://slassgear.com/tools/shot-rail/)** — 视频导演台 · Local AI video director's desk (`#A855F7`)
- **SG-05 The Silent Cartographer** *(this repo)* — 安静制图机 · Local image and style workshop (`#3B82F6`)

<sub>Tool hangar &amp; downloads: <a href="https://slassgear.com">slassgear.com</a> · Made by <b>winkidney</b></sub>
