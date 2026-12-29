# Third-Party Notices & Model Licenses

The Silent Cartographer's own code is licensed under [`FSL-1.1-MIT`](LICENSE). Each component below stays under its own license; FSL-1.1-MIT does not apply to them.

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

## Models, LoRAs and ComfyUI

Not in the installers; the app downloads them when you ask for them. The app talks to ComfyUI and its custom nodes only over HTTP, as a separate process.

**Commercial work:** the Krea 2 Edit weights (`krea2-identity-edit`) are for personal, non-commercial use only. Use `MOSS-Image-Edit` (Apache-2.0) to edit pictures for commercial projects.

| Component | Source Repository | License | Notes |
| :--- | :--- | :--- | :--- |
| **Krea 2 (Raw/Turbo & Style Ref)** | `Comfy-Org/Krea-2` (`krea/Krea-2-Turbo`, `krea/Krea-2-Raw`) | Krea 2 Community License | Check upstream `LICENSE.pdf` for commercial thresholds |
| **MOSS-Image (Base/SFT/Edit/Control)** | `Comfy-Org/MOSS-Image` (`OpenMOSS-Team/MOSS-Image-SFT`) | Apache-2.0 | Commercial-friendly |
| **MOSS-Image 8-Step DMD** | `lodestones/MOSS-Image-SFT-8-steps-dmd` | Apache-2.0 | Speed LoRA (8 steps) |
| **Z-Image (Base/Turbo)** | `Comfy-Org/Z-Image` (`Tongyi-MAI/Z-Image`) | Apache-2.0 | Commercial-friendly |
| **Z-Image Fun ControlNet Union 2.1** | `alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1` | Apache-2.0 | OpenPose / Depth / Canny / Tile |
| **Krea 2 Pixel Art LoRAs** | `e-n-v-y/Krea-2-Pixel-Art` | MIT | 32/64/128 pixel grids; the Krea 2 Community License still applies to the base model |
| **MOSS Pixel Art LoRA (Optional)** | `civitai.com/models/3024672` | Civitai, commercial use and redistribution allowed | Pixel look of UI screens and kits; installed from the LoRA page |
| **Qwen3-VL-4B Heretic (Optional)** | `DreamFast/Qwen3-VL-4b-Heretic-ComfyUI` | Apache-2.0 | Opt-in NSFW/uncensored encoder |
| **MOSS-Image NSFW LoRA (Optional)** | `axiomofmind/Moss-image-nsfw-uncensored-lora` | Apache-2.0 | Opt-in NSFW composition unlock |
| **Krea 2 Identity / General Edit V2** | `conradlocke/krea2-identity-edit` | Personal / Non-Commercial | Commercial use requires author license; use `MOSS-Image-Edit` for Apache-2.0 commercial editing |
| **Krea 2 Inpaint / AnyPaint** | `Cierpliwy/krea2-inpaint-edit`, `yijunwang2/krea2-anypaint` | Krea 2 Community License | Mask-based inpainting/outpainting |
| **ComfyUI-Krea2Edit** | `lbouaraba/comfyui-krea2edit` | Apache-2.0 | Zero extra Python dependencies |
| **ComfyUI-Krea2-Conditioning** | `huwhitememes/comfyui-krea2-conditioning` | Apache-2.0 | Per-layer RMS conditioning rebalance |
| **ComfyUI_UltimateSDUpscale** | `ssitu/ComfyUI_UltimateSDUpscale` | GPL-3.0 | Optional low-VRAM tiled 4K/6K upscaling |
| **ComfyUI** | `Comfy-Org/ComfyUI` | GPL-3.0 | Separate download, started as its own process |
| **Runtime pack `comfy-runtime-cu130`** | `SlassGear/rift-frame` | GPL-3.0 and others | Python, PyTorch and libraries; its `THIRD_PARTY.md` lists them |
