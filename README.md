# Krea Image Studio

Unified local AI Image Studio fusing **Krea 2 (Raw/Turbo)**, **MOSS-Image (Base/SFT)**, and **Z-Image (Base/Turbo)** into a single **Desktop App + CLI + Agent Skill**, engineered for **RTX 4070 SUPER (12GB VRAM)** and seamlessly sharing `~/Models/shared` with `h3-character-studio`, `h3-video-studio`, and `pixel-asset-studio`.

## Capabilities (8 Modular Workbench Tabs)

1. **Concept & T2I (`concept`)**: Single-pass (`krea2`, `moss`, `zimage`) and Joint Dual-Pass (`moss+krea2` composition lock + stylization, `zimage+krea2` East-Asian portrait + 4K texture, `krea2+zimage` NSFW/strong-style + face refinement), **397 curated bilingual style presets**, 5-slot LoRA stacking, and opt-in NSFW mode (`Qwen3-VL-4b-Heretic-fp8` + `MOSS-NSFW`).
2. **Style Transfer (`style`)**: Official zero-shot `krea2_style_reference.safetensors` style transfer or MOSS+Krea2 LoRA transfer for style-consistent character lineups.
3. **Character Sheet (`sheet`)**: Single reference → `2000×1200` 4-view turnaround (`QuadView_krea2_v1` / `Krea2 Identity Edit V2`, `grounding_px=0`) with automatic 4-panel slicing (`portrait`, `front`, `side`, `back`) ready for `h3-character-studio`.
4. **Edit & Inpaint (`edit`)**: Single-image & dual-image instruction editing (`Krea2 Edit V2` personal/non-commercial OR `MOSS-Image-Edit` Apache-2.0 commercial), interactive HTML5 Canvas mask brush editor, and dedicated mask inpainting (`krea2-inpaint-edit`).
5. **Pose Transfer (`pose`)**: Reference pose/skeleton control (`Z-Image-Turbo-Fun-Controlnet-Union-2.1` or `MOSS-Image Color/Depth Control`) with optional Krea 2 stylization pass.
6. **Pixel Art Forge (`pixel`)**: `Krea 2 + k2-pixel32/64/128` (MIT) + deterministic border cutout, alpha-weighted `BOX` downsampling, `<=32`-color median-cut or explicit palette quantization, hard binary alpha, and `pixel-asset-studio` export.
7. **4K / 6K Super-Resolution (`upscale`)**: `4x SR + Tiled VAE (512/64) + Krea 2 3-step`, `Krea 2 Dual-Pass bislerp 1.5x`, and `Ultimate SD Upscale` (`denoise=0.12`), all protected by pure-CPU **MKL ColorMatch** and interactive **A/B split-slider comparison**.
8. **LoRA & Model Lab (`loras`)**: 7 modular model groups with strict `.safetensors` validation, automatic `~/Models/shared` deduplication (never re-downloads existing weights), license badges, Studio/Native ComfyUI bridge toggle, offline bundles (`SHA256SUMS.txt`), and `ai-toolkit` training dataset + YAML config exporter.

## Quickstart

```bash
# 1. Run Python unit & CLI integration tests (zero GPU required)
make test

# 2. Build & launch Desktop App in Zero-GPU Fixture mode
make desktop-build
KREA_STUDIO_TEST_BACKEND=fixture npm --prefix desktop start

# 3. Run Headless Electron Playwright E2E test suite
make desktop-test

# 4. Install Agent Skill into ~/.agents/skills/krea-image-studio
make install-skill
```

## CLI Examples (`krea-studio`)

```bash
# Inspect hardware, shared models (~Models/shared reuse), and ComfyUI readiness
PYTHONPATH=src python3.12 -m krea_image_studio doctor --json

# Search the 397 bilingual style catalog
PYTHONPATH=src python3.12 -m krea_image_studio styles search --query "gothic" --json

# Dry-run compile a MOSS + Krea 2 dual-pass graph (verifies cross-VAE handoff & VRAM barriers)
PYTHONPATH=src python3.12 -m krea_image_studio compile --mode concept --pipeline moss+krea2 --prompt "two-handed sword" --json

# Generate a 64x64 quantized pixel sprite (use --backend fixture without GPU, or auto with ComfyUI)
PYTHONPATH=src python3.12 -m krea_image_studio --backend fixture pixel --prompt "chibi demon queen" --pixel-grid 64 --max-colors 32 -o out/queen64.png --json

# Run 100-point objective QA check
PYTHONPATH=src python3.12 -m krea_image_studio qa out/queen64.png --mode pixel --json
```
