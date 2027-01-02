# Pipelines, Engines & 12 GB VRAM Engineering Reference (V2.1)

The Silent Cartographer V2.1 runs a **4-engine local lineup** — **Krea 2 (Turbo/Raw)**, **MOSS-Image (SFT)**, **Z-Image (Base/Turbo)**, and **Anima (2D Anime)** — tuned for 12 GB VRAM (RTX 4070 SUPER). **FLUX.2 is explicitly excluded** from the diffusion lineup (`flux2-vae.safetensors` is loaded solely as MOSS-Image's VAE).

## Supported Pipelines (`graphs.py` `SUPPORTED_PIPELINES`)

| Mode | Pipeline ID | Stage 1 (Base) | Stage 2 (Refine / Control) | VAE Handoff | Post-Process | Best Use Case |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `concept` | `moss+krea2` | MOSS-Image-SFT INT8 (35st / 8st DMD, `er_sde/simple`, SLG L22) | Krea 2 Turbo INT8 (`euler/beta`, 9st `start=6`, 2x latent) | Pixel (`flux2-vae` → `qwen_image_vae`) | MKL ColorMatch (`0.55`) | Complex poses, long prompts, MJ/concept stylization |
| `concept` | `krea2` | Krea 2 Turbo INT8 (8st, `CFG=1.0`, `euler/simple`; or Krea 2 Raw via checkpoint override) | — | `qwen_image_vae` | — | Fast iteration, 2.5D/illustration/stylization, native high-res |
| `concept` | `moss` | MOSS-Image-SFT INT8 (35st `CFG=3.0` or 8st DMD `CFG=1.5`, `er_sde/simple`, SLG L22) | — | `flux2-vae` | — | Strict Chinese/English prompt, text, and layout adherence (Apache-2.0) |
| `concept` | `zimage` | Z-Image-Base INT8 (25st `CFG=4.0`, `res_multistep`, AuraFlow shift `3.0`; or Z-Image Turbo / `--fast-8step` at 8st `CFG=1.0` `euler/simple`) | — | `ae.safetensors` | — | East-Asian photorealism, natural lighting, Chinese prompts (Apache-2.0) |
| `concept` | `zimage+krea2` | Z-Image-Base INT8 (25st or 8st Distill) | 4x SR → 12 MP → Tiled VAE → Krea 2 3-step (`start=6/9`, `euler_ancestral/simple`) | Pixel (`ae` → `qwen_image_vae`) | MKL ColorMatch (`0.65`) | East-Asian portraits with crisp 4K micro-texture |
| `concept` | `krea2+zimage` | Krea 2 Turbo + `ConditioningKrea2Rebalance` (8st, `CFG=1.0`) | Z-Image Refine: default Face ROI (`denoise=0.32`, 18st) OR `--full-image-polish` (`denoise=0.25`, 14st, `face_roi_only=False`) | Pixel (`qwen_image_vae` → `ae`) | MKL ColorMatch (`0.50` face / `0.45` full polish) | High-impact style / NSFW with refined East-Asian faces or anti-plastic full-image texture polish |
| `concept` | `anima` | **Anima Aesthetic v1.1** (Base: 32st `er_sde/simple` `CFG=4.5<=5.0`; Turbo via `--fast-8step` or Turbo LoRA: 10st `euler/simple` `CFG=1.0`) | — | `qwen_image_vae` (reused) | — | Flagship 2D anime, cel-shaded illustration, Danbooru-tag art (outputs commercial-OK) |
| `style` | `krea2_style_ref` | Krea 2 + `krea2_style_reference.safetensors` + `TextEncodeQwenImageEditPlus` + `ModelSamplingFlux` | — | `qwen_image_vae` | — | Zero-shot style transfer from anchor concept art |
| `style` | `moss+krea2` | MOSS-Image-SFT (25st, `CFG=3.0`) | Krea 2 1.5x latent refine (`start=5/9`) | Pixel (`flux2-vae` → `qwen_image_vae`) | MKL ColorMatch (`0.40`) | Layout-faithful stylization with MOSS + Krea 2 LoRAs |
| `sheet` | `krea2_identity_sheet` | Krea 2 + `krea2_identity_edit_v2_r64` + `comfyui-krea2edit` (`grounding_px=0`, `2000x1200`) | — | `qwen_image_vae` | Auto 4-Panel Slice (`portrait/front/side/back`) | Default turnaround sheet (SG-01 Rift Frame ready) |
| `sheet` | `krea2_quadview` | Krea 2 + `QuadView_krea2_v1` (manual local weight) + `comfyui-krea2edit` (`2000x1200`) | — | `qwen_image_vae` | Auto 4-Panel Slice | Turnaround sheet when local QuadView LoRA is installed |
| `edit` | `krea2_edit_v2` | Krea 2 + `krea2_identity_edit_v2_r64` / `krea2_general_edit_v2_r64` (`ref_boost=4.0`, `grounding_px=1024`) | — | `qwen_image_vae` | — | Single/dual-image outfit swap, restaging, mask edit (Non-Commercial weights) |
| `edit` | `moss_edit` | MOSS-SFT + `moss_image_edit_lora_rank_64_bf16` + `TextEncodeMOSSImageEdit` (30st or 8st DMD) | — | `flux2-vae` | — | Commercial-safe Apache-2.0 instruction editing & mask inpaint |
| `edit` | `krea2_inpaint` | Krea 2 + `krea2_inpaint_edit_v2_17500` + `ref_boost_mask` + `SetLatentNoiseMask` | — | `qwen_image_vae` | — | Dedicated freehand mask inpainting |
| `edit` | `anima_inpaint` | **Anima Aesthetic v1.1** + `VAEEncode` + `SetLatentNoiseMask` (+ optional `AnimaLLLiteApply` `inpainting-v2`) | — | `qwen_image_vae` (reused) | — | 2D anime img2img (`denoise=0.65`) and mask inpainting (`denoise=0.85`) |
| `pose` | `zimage_pose` | Z-Image Turbo INT8 (8st, `CFG=1.0`) + `Z-Image-Turbo-Fun-Controlnet-Union-2.1` | — | `ae.safetensors` | — | Fast skeleton/pose/depth control (Apache-2.0) |
| `pose` | `zimage_pose+krea2` | Z-Image Turbo + ControlNet Union 2.1 | Krea 2 1.5x refine (`start=6/9`) | Pixel (`ae` → `qwen_image_vae`) | MKL ColorMatch (`0.60`) | Pose transfer + Krea 2 stylization |
| `pose` | `moss_depth` | MOSS-SFT + `moss_image_color_depth_control` + `MOSSImageControl` | — | `flux2-vae` | — | Depth/color-guided composition control (Apache-2.0) |
| `pose` | `anima_pose` | **Anima Aesthetic v1.1** + `ModelPatchLoader` + `AnimaLLLiteApply` (`pose` / `depth` / `lineart`) | — | `qwen_image_vae` (reused) | — | 2D anime pose, depth, or lineart control |
| `pixel` | `krea2_pixel` | Krea 2 + `k2-pixel32/64/128` (MIT) at `1024x1024` | — | `qwen_image_vae` | Cutout + grid snap + binary alpha + `<=32` colors | Game-ready pixel sprites (`pixel-asset-studio` / SG-01) |
| `ui` | `ui_screen` | MOSS-SFT 8st DMD (~3.9 MP; MOSS Edit ~2.0 MP with `--source`; + MOSS Pixel Art LoRA for `--look pixel`) | — | `flux2-vae` | Pixel look: grid snap, `<=96` colors, true-size copy | Complete game UI screens with readable Chinese/English text |
| `ui` | `ui_kit` | Same MOSS models, one stage per part (`panel`, `title`, `button`, `tab`, `slot`, `close`, `bar`) | — | `flux2-vae` | Cutout + symmetry + nine-slice + 4 states (`ui_kit.json`) | Engine-ready stretchable UI kits |
| `ui` | `ui_icons` | Krea 2 + `k2-pixel32/64/128` (English names) OR MOSS + Pixel LoRA at 64/128 px (Chinese names) | — | `qwen_image_vae` / `flux2-vae` | Pixel cutout + quantization + `ui_icons.json` | Item, inventory, and skill icon sets |
| `upscale` | `sr4x_krea2_4k` | RealESRGAN 4x + Tiled Krea 2 USDU (`> 4 MP`) or Tiled VAE + Krea 2 3-step (`<= 4 MP`) | — | `qwen_image_vae` | MKL ColorMatch (`0.65`) | True 4K/12 MP detail preservation on 12 GB VRAM |
| `upscale` | `krea2_dual_15x` | Krea 2 7-step + `LatentUpscaleBy(bislerp, 1.5x)` + 10-step (`start=4`) | — | `qwen_image_vae` | MKL ColorMatch (`0.50`) | Native diffusion 1.5x high-res pass (4K → 6K) |
| `upscale` | `usdu_4k` | `UltimateSDUpscale` (768x768 tiles, `denoise=0.12`, 3 steps, `Linear`, `tiled_decode=True`) | — | `qwen_image_vae` | MKL ColorMatch (`0.70`) | Ultra-low-VRAM tiled 4K/6K |

## Anima Engine Invariants (`anima`, `anima_pose`, `anima_inpaint`)

1. **Architecture:** `anima-aesthetic-v1.1.safetensors` (Cosmos-Predict2 2B) + `qwen_3_06b_base.safetensors` + shared `qwen_image_vae.safetensors` (zero extra VAE download when Krea 2 is installed).
2. **Mandatory CLIP type:** Must load `qwen_3_06b_base.safetensors` with `CLIPLoader(type="stable_diffusion")` — any other `type` breaks conditioning.
3. **Two sampling profiles:**
   - **Base (default):** `32` steps, `sampler_name="er_sde"`, `scheduler="simple"`, `CFG <= 5.0` (default `4.5`).
   - **Turbo (`--fast-8step` or an Anima Turbo LoRA loaded):** auto-injects `anima-turbo-lora-v0.2.safetensors` (`strength=0.85`, deduplicated if already listed), `10` steps, `sampler_name="euler"`, `scheduler="simple"`, `CFG = 1.0` (capped `<= 1.5`).
4. **Canvas grid:** Width and height are clamped and snapped to multiples of `16` within **`[512, 1536]`**.
5. **Default negative prompt:** `worst quality, low quality, score_1, score_2, score_3, artist name, blurry, jpeg artifacts`.
6. **LLLite control patches (`ModelPatchLoader` + `AnimaLLLiteApply`):** `anima-lllite-pose-1.safetensors`, `anima-lllite-depth-1.safetensors`, `anima-lllite-lineart-1.safetensors`, `anima-lllite-inpainting-v2.safetensors`.
7. **License:** `CircleStone Non-Commercial v1.2` — **generated images are 100% commercial-OK; model weights themselves are non-commercial**.

## 12 GB VRAM Invariants (RTX 4070 SUPER)

1. **Pixel-space cross-VAE handoff + VRAM flush:** Distinct VAEs (`flux2-vae` vs `ae.safetensors` vs `qwen_image_vae`) always hand off in pixel space and issue ComfyUI `POST /free` (`unload_models=true, free_memory=true`) between stages (`vram_flush_barriers`).
2. **Automatic Tiled VAE (`>= 4.0 MP`):** Any stage at or above `4.0 MP` switches to `VAEEncodeTiled` / `VAEDecodeTiled` (`tile_size=512, overlap=64`). Above `4.0 MP` in `sr4x_krea2_4k`, Krea 2 automatically uses tiled `UltimateSDUpscale` (`1024x1024` tiles) to prevent quadratic DiT attention OOM.
3. **Zero-flush UI batching:** `ui_kit` and `ui_icons` keep the same loaded models across parts/icons (`vram_flush_barriers=0`).
4. **Auto-routing (`--auto-route`):** Automatically selects or bridges single/dual-pass pipelines to match loaded LoRA families (`krea2`, `moss`, `zimage`, `anima`) and filters each stage to its compatible LoRAs.
5. **Edit LoRA conflict rule:** Never stack `krea2_identity_edit_v2_r64` and `krea2_general_edit_v2_r64` together at full strength.
