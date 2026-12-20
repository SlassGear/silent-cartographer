# Pipelines & 12GB VRAM Engineering Reference

| Mode | Pipeline ID | Stage 1 (Base) | Stage 2 (Refine/Control) | VAE Handoff | Post-Process | Best Use Case |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `concept` | `moss+krea2` | MOSS-Image-SFT INT8 (35st / 8st DMD, `er_sde`, SLG L22) | Krea 2 Turbo INT8 (`euler/beta`, 9st `start=6`, 2x latent) | Pixel (`flux2-vae` → `qwen_image_vae`) | MKL ColorMatch (0.55) | Complex poses, long prompts, MJ/concept stylization |
| `concept` | `krea2` | Krea 2 Turbo INT8 (8st, CFG 1.0, up to 5 LoRAs) | — | `qwen_image_vae` | — | Fast iteration, anime/2.5D/GPT-render, native 4K |
| `concept` | `moss` | MOSS-Image-SFT INT8 (35st or 8st DMD) | — | `flux2-vae` | — | Strict prompt/text/JSON layout adherence |
| `concept` | `zimage` | Z-Image-Base INT8 (25st, `res_multistep`, AuraFlow 3) | — | `ae.safetensors` | — | East-Asian photorealism, Chinese prompts |
| `concept` | `zimage+krea2` | Z-Image-Base INT8 (Chinese prompt) | 4x SR → 12MP → Tiled VAE → Krea 2 3-step (`start=6/9`) | Pixel (`ae` → `qwen_image_vae`) | MKL ColorMatch (0.65) | East-Asian portraits at crisp 4K texture |
| `concept` | `krea2+zimage` | Krea 2 Turbo + Conditioning Rebalance (NSFW/Style) | Z-Image Face/Detail Refine (`denoise=0.35`) | Pixel (`qwen_image_vae` → `ae`) | MKL ColorMatch (0.50) | NSFW or high-impact style with refined East-Asian faces |
| `style` | `krea2_style_ref` | Krea 2 + `krea2_style_reference.safetensors` + `TextEncodeQwenImageEditPlus` | — | `qwen_image_vae` | — | Zero-shot style transfer from anchor art |
| `sheet` | `krea2_quadview` | Krea 2 + `QuadView_krea2_v1` + `comfyui-krea2edit` (`grounding_px=0`, `2000x1200`) | — | `qwen_image_vae` | Auto 4-Panel Slice | Turnaround sheets for `h3-character-studio` |
| `edit` | `krea2_edit_v2` | Krea 2 + `krea2_identity_edit_v2` / `general_edit_v2` (`ref_boost=4`, `grounding_px=1024`) | — | `qwen_image_vae` | — | Single/dual-image outfit swap, restaging, mask edit (Non-Commercial) |
| `edit` | `moss_edit` | MOSS-SFT + `moss_image_edit_lora` + `TextEncodeMOSSImageEdit` | — | `flux2-vae` | — | Commercial-safe Apache-2.0 instruction editing & mask inpaint |
| `edit` | `krea2_inpaint` | Krea 2 + `krea2_inpaint_edit_v2_17500` + `ref_boost_mask` | — | `qwen_image_vae` | — | Dedicated freehand mask inpainting |
| `pose` | `zimage_pose+krea2` | Z-Image + `Z-Image-Turbo-Fun-Controlnet-Union-2.1` | Krea 2 1.5x Style Refine | Pixel (`ae` → `qwen_image_vae`) | MKL ColorMatch (0.60) | Action/skeleton pose transfer + stylization |
| `pixel` | `krea2_pixel` | Krea 2 + `k2-pixel32/64/128` (MIT) | — | `qwen_image_vae` | Cutout + BOX Downsample + `<=32` Quantize | Game-ready sprites for `pixel-asset-studio` |
| `upscale` | `sr4x_krea2_4k` | 4x SR + 12MP + Tiled VAE (512/64) + Krea 2 3-step | — | `qwen_image_vae` | MKL ColorMatch (0.65) | True 4K detail preservation on 12GB VRAM |
| `upscale` | `krea2_dual_15x` | Krea 2 7-step + `bislerp 1.5x` + 10-step (`start=4`) | — | `qwen_image_vae` | MKL ColorMatch (0.50) | 4K → 6K native diffusion upscale |
| `upscale` | `usdu_4k` | `UltimateSDUpscale` (`denoise=0.12`, `Linear`, tiled) | — | `qwen_image_vae` | MKL ColorMatch (0.70) | Ultra-low-VRAM tiled 4K/6K |

## 12GB VRAM Invariants (RTX 4070 SUPER)
1. Cross-model stages always issue ComfyUI `POST /free` (`unload_models=true, free_memory=true`) between stages.
2. Any output `>= 4.0 MP` automatically switches to `VAEEncodeTiled` / `VAEDecodeTiled` (`tile_size=512, overlap=64`).
3. Never load `krea2_identity_edit_v2` and `krea2_general_edit_v2` together at full strength.
