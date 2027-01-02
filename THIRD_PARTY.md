# Third-Party Notices & Model Licenses

The Silent Cartographer's own code is licensed under [`FSL-1.1-MIT`](LICENSE). Each component below stays under its own license; `FSL-1.1-MIT` does not apply to them.

## In the installers

| Component | License |
| :--- | :--- |
| Electron, with Chromium | MIT; Chromium's notices ship as `LICENSES.chromium.html` (includes an LGPL-2.1 FFmpeg library) |
| React, React DOM, Radix UI, shadcn/ui, Tailwind CSS, clsx, tailwind-merge, tw-animate-css | MIT |
| class-variance-authority | Apache-2.0 |
| Lucide | ISC |
| kakunouko and libkakunouko | FSL-1.1-MIT; the Go packages in it are listed in `kakunouko-THIRD_PARTY.txt` |
| CPython | PSF-2.0 |
| NumPy | BSD-3-Clause |
| Pillow | MIT-CMU |
| PyYAML | MIT |
| opencv-python-headless | Apache-2.0; its wheel carries LGPL-2.1 FFmpeg libraries |

## Models, LoRAs, Style Reverse & ComfyUI

Not bundled in the installers; the app downloads pinned files on demand via `kakunouko` (`src/silent_cartographer/data/components.json` & `models.json`). The app talks to ComfyUI and its custom nodes only over HTTP as a separate process.

### Commercial Usage & Security Notes

- **Anima (`core-anima`, `pack-anima-lllite`) — CircleStone Non-Commercial v1.2:** **Generated outputs are 100% commercial-OK** (you may use rendered artwork in commercial games, books, and products); **the model weights themselves are non-commercial** (no commercial weight redistribution or paid hosted inference service without CircleStone authorization).
- **Krea 2 Identity / General Edit V2 (`pack-krea2-edit`) — Personal / Non-Commercial:** For commercial image editing projects, use **`MOSS-Image-Edit` (`Apache-2.0`)** instead.
- **No `csd-vit-l.pth` pickle weights shipped:** `csd-vit-l.pth` has been removed from `pack-style-reverse` and is not shipped or downloaded. Style Reverse uses only safe **GGUF** (`Qwen3-VL-4B/8B`) and **ONNX** (`WD-EVA02-Large-Tagger-v3`) weights.

### Core Engines & Shared Weights

| Component | Source Repository | License | Notes |
| :--- | :--- | :--- | :--- |
| **Krea 2 Turbo / Raw & Style Reference** | `Comfy-Org/Krea-2` (`krea/Krea-2-Turbo`, `krea/Krea-2-Raw`) | Krea 2 Community License | Check upstream `LICENSE.pdf` for commercial revenue thresholds |
| **Qwen3-VL-4B FP8 Text Encoder** | `Comfy-Org/Krea-2` | Apache-2.0 | Default text encoder for Krea 2 (`qwen3vl_4b_fp8_scaled.safetensors`) |
| **Qwen Image VAE** | `Comfy-Org/Krea-2` | Apache-2.0 | `qwen_image_vae.safetensors`; shared by **Krea 2** and **Anima** (zero duplicate download) |
| **MOSS-Image (SFT / Edit / Color-Depth Control)** | `Comfy-Org/MOSS-Image` (`OpenMOSS-Team/MOSS-Image-SFT`) | Apache-2.0 | Commercial-friendly base, editing, depth control, and Game UI engine |
| **Qwen3.5-9B W4A8 GPTQ & FLUX.2 VAE** | `Comfy-Org/MOSS-Image` | Apache-2.0 | Text encoder (`qwen3.5_9b_w4a8_gptq`) and VAE (`flux2-vae`) used solely by MOSS-Image |
| **MOSS-Image 8-Step DMD LoRA** | `lodestones/MOSS-Image-SFT-8-steps-dmd` | Apache-2.0 | 8-step acceleration LoRA for MOSS-Image |
| **Z-Image (Base & Turbo)** | `Comfy-Org/Z-Image`, `Comfy-Org/z_image_turbo` (`Tongyi-MAI/Z-Image`) | Apache-2.0 | Commercial-friendly East-Asian photorealism, polish, and pose engine (+ `qwen_3_4b` & `ae.safetensors`) |
| **Z-Image Fun 8-Step Distill LoRA** | `alibaba-pai/Z-Image-Fun-Lora-Distill` | Apache-2.0 | 8-step acceleration LoRA for Z-Image Base |
| **Z-Image Fun ControlNet Union 2.1** | `alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1` | Apache-2.0 | OpenPose / Depth / Canny / Tile control patch |
| **Anima Aesthetic v1.1** | `circlestone-labs/Anima` | CircleStone Non-Commercial v1.2 | **Generated outputs 100% commercial-OK; model weights non-commercial** (`anima-aesthetic-v1.1.safetensors`) |
| **Anima Turbo LoRA v0.2** | `circlestone-labs/Anima-Official-LoRAs` | CircleStone Non-Commercial v1.2 | **Generated outputs 100% commercial-OK; model weights non-commercial** (10-step `CFG=1.0` accelerator) |
| **Anima LLLite (Lineart / Depth / Pose / Inpainting v2)** | `Comfy-Org/Anima-LLLite` / `kohya-ss/Anima-LLLite` | CircleStone Non-Commercial v1.2 | **Generated outputs 100% commercial-OK; model weights non-commercial** (`pack-anima-lllite`) |
| **Qwen3-0.6B-Base** | `circlestone-labs/Anima` (`Qwen/Qwen3-0.6B-Base`) | Apache-2.0 | Text encoder for Anima (`qwen_3_06b_base.safetensors`) |

### GPU Style Reverse (`pack-style-reverse`)

| Component | Source Repository | License | Notes |
| :--- | :--- | :--- | :--- |
| **Qwen3-VL-4B / 8B Instruct GGUF + mmproj** | `Qwen/Qwen3-VL-4B-Instruct-GGUF` (optional `Qwen/Qwen3-VL-8B-Instruct-GGUF`) | Apache-2.0 | Local multimodal VLM for visual DNA extraction (`Q4_K_M.gguf` + `mmproj-F16.gguf`) |
| **WD-EVA02-Large-Tagger-v3 ONNX** | `SmilingWolf/wd-eva02-large-tagger-v3` | Apache-2.0 | Anime/style Danbooru tagger in safe ONNX format (`wd-eva02-large-tagger-v3.onnx`) |

### Specialized Packs, Optional LoRAs & Upscalers

| Component | Source Repository | License | Notes |
| :--- | :--- | :--- | :--- |
| **Krea 2 Pixel Art LoRAs (32/64/128)** | `e-n-v-y/Krea-2-Pixel-Art` | MIT | Pixel Art Forge & English UI icons; Krea 2 Community License still applies to the base model |
| **MOSS Pixel Art LoRA (Optional)** | `civitai.com/models/3024672` | Civitai (commercial use & redistribution allowed) | Pixel look for UI screens/kits and Chinese pixel icons; installed via LoRA Lab |
| **Krea 2 Identity / General Edit V2** | `conradlocke/krea2-identity-edit` | Personal / Non-Commercial | Commercial use requires author license; use `MOSS-Image-Edit` (Apache-2.0) for commercial editing |
| **Krea 2 Inpaint Edit V2** | `Cierpliwy/krea2-inpaint-edit` | Krea 2 Community License | Dedicated mask-based inpainting (`krea2_inpaint_edit_v2_17500.safetensors`) |
| **Qwen3-VL-4B Heretic FP8 (Optional)** | `DreamFast/Qwen3-VL-4b-Heretic-ComfyUI` | Apache-2.0 | Opt-in NSFW/uncensored Krea 2 encoder (`pack-nsfw-uncensored`) |
| **MOSS-Image NSFW LoRA (Optional)** | `axiomofmind/Moss-image-nsfw-uncensored-lora` | Apache-2.0 | Opt-in NSFW composition unlock (`pack-nsfw-uncensored`) |
| **RealESRGAN x4plus** | `xinntao/Real-ESRGAN` | BSD-3-Clause | 4x super-resolution utility (`pack-sr-upscalers`, SHA-256 pinned) |
| **ToonOut BiRefNet Matting** | `joelseytre/toonout` | MIT | Anime/character matting utility (`pack-sr-upscalers`, SHA-256 pinned) |

### ComfyUI Runtime & Custom Nodes

| Component | Source Repository | License | Notes |
| :--- | :--- | :--- | :--- |
| **ComfyUI** | `Comfy-Org/ComfyUI` | GPL-3.0 | Separate download, started as its own process |
| **ComfyUI-Krea2Edit** | `lbouaraba/comfyui-krea2edit` | Apache-2.0 | Grounded edit & turnaround sheet nodes (zero extra Python deps) |
| **ComfyUI-Krea2-Conditioning** | `huwhitememes/comfyui-krea2-conditioning` | Apache-2.0 | Per-layer RMS conditioning rebalance |
| **ComfyUI_UltimateSDUpscale** | `ssitu/ComfyUI_UltimateSDUpscale` | GPL-3.0 | Low-VRAM tiled 4K/6K upscaling |
| **Runtime pack `comfy-runtime-cu130`** | `SlassGear/rift-frame` | GPL-3.0 and others | Bundled Python, PyTorch, and runtime libraries (see its `THIRD_PARTY.md`) |
| **Overlay pack `silent-cartographer-comfy`** | `SlassGear/silent-cartographer` | GPL-3.0, Apache-2.0 and MIT | ComfyUI + custom nodes overlay for SG-05 |
