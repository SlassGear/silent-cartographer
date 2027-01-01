---
name: silent-cartographer
description: Generate, restyle, edit, inpaint, pose-transfer, pixelize, and 4K-upscale local AI image assets using The Silent Cartographer (Krea 2 + MOSS-Image + Z-Image). Use when replacing GPT Image or Nano Banana for concept design, style-consistent character lineups, 4-view turnaround sheets, local mask inpainting, 32/64/128 pixel art sprites, game UI (screens, nine-slice kits, pixel icon sets), 4K/6K renders, or local NSFW artwork.
---

# The Silent Cartographer — Agent Skill

Use `silent-cartographer` (or `PYTHONPATH=src python3.12 -m silent_cartographer`) to compile, execute, and objectively QA-verify local Krea 2 + MOSS-Image + Z-Image workflows without cloud APIs.

## Quick Reference

- All modes and pipelines, model combinations, and 12GB VRAM rules: [references/pipelines.md](references/pipelines.md)
- Full CLI commands, `--lora` format, and JSON schema: [references/cli-schema.md](references/cli-schema.md)

## Workflow

### Step 1 — Check Local Engine & Shared Model Readiness

Run:
```bash
silent-cartographer doctor --json
```
Inspect:
- `backend_effective`: `"comfyui"` when a ComfyUI server is reachable (`--comfy-url`, default `http://127.0.0.1:8188`) or the runtime is installed (`runtime_ready`; install it with `runtime install`), or `"fixture"` for deterministic zero-GPU verification.
- `models.groups`: verify required model groups are `ready: true`. Existing weights in `~/Models/shared` (`flux2-vae.safetensors`, `qwen_3_4b.safetensors`, `toonout.pth`, `RealESRGAN_x4plus.pth`) are reused automatically — never re-download weights already present.

### Step 2 — Choose Pipeline, Style Preset (397 Library), and LoRAs

Search styles and inspect installed local LoRAs:
```bash
silent-cartographer styles search --query "gothic" --limit 10 --json
silent-cartographer loras list --json
```

**Model selection rules (source-verified for 12GB RTX 4070 SUPER):**
- **Concept Design & Complex Poses (replaces GPT Image)**: use `gen --pipeline moss+krea2` with `--prompt-zh` (composition/layout for MOSS) + `--prompt` (English style/textures for Krea 2).
- **East-Asian Photorealistic Portraits + 4K**: use `gen --pipeline zimage+krea2` (Z-Image handles facial aesthetics in Pass 1; Krea 2 adds 4K micro-texture in 3 steps).
- **Style-Anchored Lineups (concept-design-allure-lab workflow)**: generate anchor `01` first, then generate `02..N` via `style-transfer --pipeline krea2_style_ref --source <anchor.png>`.
- **Character Turnaround Sheet (for SG-01 Rift Frame)**: use `character-sheet --pipeline krea2_quadview --source <portrait.png> --grounding-px 0` (auto-slices `portrait/front/side/back`).
- **Editing & Local Inpainting**:
  - Apache-2.0 commercial editing: `edit --pipeline moss_edit --source <img.png>`
  - High-likeness single/dual-image restaging or outfit swap (personal/non-commercial): `edit --pipeline krea2_edit_v2 --source <char.png> --source-b <outfit.png> --ref-boost 4.0 --ref-boost-a 1.0`
  - Mask-based local repaint: `inpaint --source <img.png> --mask <mask.png>`
- **Game Pixel Art (for pixel-asset-studio)**: use `pixel --pixel-grid 64 --max-colors 32` (runs Krea 2 pixel LoRA + deterministic cutout + sampling on the drawn pixel grid + hard binary alpha + `<=32` color quantization).
- **Game UI**: use `ui --make screen|kit|icons`.
  - Describe style, material and colours in Chinese with `--prompt-zh`. For a screen, also give the layout and put every word to be shown in quotes; a kit never carries text.
  - `--look painted` for high-resolution UI, `--look pixel` for retro UI (needs the LoRA `civ_3024672_moss_pixelart`; the error says how to install it).
  - `--source <screen.png>` carries over colours, material and frames of a reference.
  - `--export-dir` writes the PNG files with `ui_kit.json` (`margins`, `stretch`, `states`). If files of an earlier export there were changed, the new ones go to the next free `<folder>-2`: read `exported_to`. Scale pixel-look files by whole numbers with nearest-neighbour only.
  - Not happy with one part: `ui --from-kit <artifact id or folder> --parts button` redraws it and keeps the others.
  - Icons: one `--items` per icon; `--prompt` is the shared style. English names run on Krea 2 (its Community License applies); a list with a Chinese name runs on MOSS, at 64 or 128 px only. Screens and kits run on Apache-2.0 MOSS.
- **4K / 6K Super-Resolution**: use `upscale --pipeline sr4x_krea2_4k --source <img.png> --target-mp 12` (auto-enables 512/64 Tiled VAE + CPU MKL ColorMatch).
- **Local NSFW Assets**: pass `--nsfw` (requires opt-in `pack-nsfw-uncensored` group; routes Krea 2 to `qwen3-vl-4b-heretic_fp8_e4m3fn.safetensors` and injects `moss_xvstyle` on MOSS). For NSFW + East-Asian face quality, use `gen --pipeline krea2+zimage --nsfw`.

### Step 3 — Dry-Run Compile & Conflict Check

Always dry-run complex multi-LoRA or joint pipelines first:
```bash
silent-cartographer compile \
  --mode concept \
  --pipeline moss+krea2 \
  --style 067-mj-concept-mj-epic-concept-keyframe \
  --prompt "silver-haired swordswoman holding a longsword with both hands" \
  --prompt-zh "白髮女劍士雙手持長劍立於雪崖之上" \
  --aspect 16:9 \
  --json
```
Done when `compiled_prompt.has_errors` is `false` and `stages` / `vram_flush_barriers` match expectations.

### Step 4 — Generate & Export

```bash
silent-cartographer gen \
  --pipeline moss+krea2 \
  --style 067-mj-concept-mj-epic-concept-keyframe \
  --prompt "silver-haired swordswoman holding a longsword with both hands" \
  --prompt-zh "白髮女劍士雙手持長劍立於雪崖之上" \
  --aspect 16:9 --seed 202601 \
  -o outputs/swordswoman.png \
  --json
```

### Step 5 — Objective 100-Point QA Gate

Inspect `qa` in the generation JSON or run standalone QA:
```bash
silent-cartographer qa outputs/swordswoman.png --mode concept --json
```
Done when `passed: true` (`total_score >= 85.0`). For pixel sprites (`--mode pixel`), verify `semi_transparent_pixels == 0` and `unique_colors <= max_colors`. For UI, read `qa.issues` in the generation output: a part that keeps a fixed size is named there, and redoing that part usually helps. If QA fails, adjust `--seed`, tighten `--style` / `--lora` strengths (`0.6–0.85`), or refine the region via `inpaint`.
