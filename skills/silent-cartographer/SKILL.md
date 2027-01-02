---
name: silent-cartographer
description: Generate, restyle, edit, inpaint, pose-transfer, pixelize, design game UI, reverse-engineer styles, and 4K/6K-upscale local AI image assets using The Silent Cartographer V2.1 (Krea 2 + MOSS-Image + Z-Image + Anima). Use for concept art, anime illustration, style-locked lineups, 4-view turnaround sheets, local mask inpainting, 32/64/128 pixel sprites, game UI screens/kits/icons, GPU style reverse, or local NSFW artwork on 12 GB VRAM.
---

# The Silent Cartographer V2.1 — Agent Skill

Use `silent-cartographer` (or `PYTHONPATH=src python3.12 -m silent_cartographer`) to compile, run, and objectively QA-verify local 4-engine ComfyUI workflows without cloud APIs.

- **4-engine lineup (explicitly no FLUX.2):** **Krea 2 (Turbo/Raw)**, **MOSS-Image (SFT)**, **Z-Image (Base/Turbo)**, **Anima (2D Anime — CircleStone NC v1.2: generated outputs 100% commercial-OK; weights non-commercial)**.
- **8 generation modes + Style Reverse:** `concept`, `style`, `sheet`, `pose`, `pixel`, `ui`, `edit`, `upscale` + `reverse`.
- **Full CLI schema (all 62 commands & `--lora` syntax):** [references/cli-schema.md](references/cli-schema.md)
- **Pipelines, Anima rules & 12 GB VRAM invariants:** [references/pipelines.md](references/pipelines.md)

## Step 1 — Check Readiness & Runtime Endpoint

```bash
silent-cartographer doctor --json
silent-cartographer models inspect --json
```
- `backend_effective`: `"comfyui"` (local `http://127.0.0.1:8188`, managed runtime via `runtime install`, or remote via `runtime set-remote <url>`) or `"fixture"` (zero-GPU verification).
- Inspect the 10 SHA-256-pinned model groups (`core-krea2`, `core-moss`, `core-zimage`, `core-anima`, `pack-anima-lllite`, `pack-style-reverse`, `pack-pixel-art`, `pack-krea2-edit`, `pack-nsfw-uncensored`, `pack-sr-upscalers`). Existing weights in `~/Models/shared` (including `qwen_image_vae.safetensors`, shared by Krea 2 and Anima) are reused automatically.

## Step 2 — Discover Presets, Styles, Blocks, LoRAs & Style Reverse

```bash
silent-cartographer presets list --query "anime" --json       # 48 curated presets + 112 @variants
silent-cartographer presets resolve "cel-anime@sunset" --json
silent-cartographer styles search --query "gothic" --limit 10 --json  # 397 upgraded bilingual styles
silent-cartographer blocks list --json                        # 5-rail, 36 visual director blocks
silent-cartographer reverse analyze ref.png --json            # GPU Qwen3-VL + WD-EVA02 (or CPU fallback)
silent-cartographer reverse compile ref.png --strategy fresh_twist --subject "armored mage" --json
```
**Painless LoRA management:**
```bash
silent-cartographer loras list --json
silent-cartographer loras install-url <url> --family anima --json
silent-cartographer loras strength-sweep <lora_id> --strengths 0.0,0.5,0.8,1.1 --json
silent-cartographer loras budget --lora "a.safetensors:0.8::krea2" --lora "b.safetensors:0.7::krea2" --json
silent-cartographer loras token --json                        # Civitai token status (stored 0600, never echoed)
```

## Step 3 — Pick Engine & Mode (12 GB RTX 4070 SUPER)

- **Concept & complex poses (`concept`):** `gen --pipeline moss+krea2 --prompt-zh "..." --prompt "..."` (MOSS locks layout, Krea 2 stylizes). Pass `--preset <id@variant>`, `--style <id>`, `--blocks <id1,id2>`, or `--auto-route` to bridge loaded LoRAs.
- **2D Anime illustration (`concept` / `pose` / `edit`):** `gen --pipeline anima` (Base: 32 steps `er_sde/simple` `CFG<=5.0`; add `--fast-8step` for Turbo 10-step `CFG=1.0`), `pose --pipeline anima_pose`, `edit --pipeline anima_inpaint`. Uses `[512, 1536]` 16 px grid. Outputs are commercial-OK.
- **East-Asian photorealism & anti-plastic polish (`concept`):** `gen --pipeline zimage+krea2` (4K micro-texture) or `gen --pipeline krea2+zimage --full-image-polish` (low-denoise full-image Z-Image texture polish; omit flag for face-ROI refine).
- **Style-locked lineups (`style`):** generate anchor `01`, then `style-transfer --pipeline krea2_style_ref --source anchor.png`.
- **4-view turnaround sheets (`sheet`):** `character-sheet --pipeline krea2_identity_sheet --source portrait.png --grounding-px 0` (auto-slices `portrait/front/side/back`).
- **Editing & inpainting (`edit`):** Apache-2.0 commercial `edit --pipeline moss_edit --source img.png`; non-commercial high-likeness `edit --pipeline krea2_edit_v2 --source a.png --source-b b.png --ref-boost 4.0`; mask repaint `inpaint --source img.png --mask mask.png` (or `edit --pipeline anima_inpaint`).
- **Pose control (`pose`):** `pose --pipeline zimage_pose|zimage_pose+krea2|moss_depth|anima_pose --source pose.png`.
- **Pixel Art Forge (`pixel`):** `pixel --pixel-grid 32|64|128 --max-colors 32` (grid sampling + cutout + binary alpha).
- **Game UI (`ui`):** `ui --make screen|kit|icons --look painted|pixel --prompt-zh "..."` (`--export-dir DIR` writes PNGs + `ui_kit.json`; `--from-kit <id|dir> --parts button` redraws only chosen parts; icons take repeated `--items`).
- **4K/6K Super-Resolution (`upscale`):** `upscale --pipeline sr4x_krea2_4k|krea2_dual_15x|usdu_4k --source img.png --target-mp 12`.
- **Local NSFW (opt-in `pack-nsfw-uncensored`):** pass `--nsfw` (Heretic encoder on Krea 2 + `moss_xvstyle` on MOSS).

## Step 4 — Dry-Run Compile, Lint & Execute

```bash
silent-cartographer compile --mode concept --pipeline moss+krea2 --preset <id> --prompt "..." --prompt-zh "..." --json
silent-cartographer qa-gate lint --recipe-json recipe.json --json
silent-cartographer gen --pipeline moss+krea2 --style 067-mj-concept-mj-epic-concept-keyframe --prompt "..." --prompt-zh "..." --aspect 16:9 --seed 202601 -o outputs/hero.png --json
```
Verify `compiled_prompt.has_errors` is `false` and `vram_flush_barriers` matches multi-stage expectations before rendering. Use `batch --prompts-file list.txt` for multi-line queues.

## Step 5 — 7-Domain QA Gate & Machine-Executable Fix

```bash
silent-cartographer qa outputs/hero.png --mode concept --json
silent-cartographer qa-gate apply-fix --recipe-json recipe.json --fix-json '<fix_action>' --json
silent-cartographer qa-gate check-static --json
silent-cartographer qa-gate check-presets --json
silent-cartographer qa-gate check-reverse --json
silent-cartographer qa-gate report --json
```
Done when `passed: true` (`total_score >= 85.0`, no fatal severity). For pixel art verify `semi_transparent_pixels == 0` and `unique_colors <= max_colors`; for UI inspect `qa.issues` and redo flagged parts via `ui --from-kit`. If QA emits `fix_action`, apply it via `qa-gate apply-fix` and re-run.
