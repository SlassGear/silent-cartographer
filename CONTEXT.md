# The Silent Cartographer — Domain & Architecture Context

SG-05 The Silent Cartographer (`silent-cartographer`, formerly Krea Image Studio) is a unified standalone local AI image studio fusing **Krea 2 (Raw/Turbo)**, **MOSS-Image (Base/SFT)**, and **Z-Image (Base/Turbo)** into one Desktop App + CLI + Agent Skill workbench, optimized for **RTX 4070 SUPER (12GB VRAM)**.

## Bounded Contexts (9 Studio Modes)

1. **Concept & T2I (`concept`)**: Single-pass (`krea2`, `moss`, `zimage`) and Joint Dual-Pass (`moss+krea2` composition-locked stylization, `zimage+krea2` East-Asian portrait + 4K texture, `krea2+zimage` NSFW/strong-style + face refinement), 397+ bilingual style presets, 5-slot LoRA stacking, and opt-in NSFW profile (`Qwen3-VL-4b-Heretic-fp8` + `MOSS-NSFW`).
2. **Style Transfer (`style`)**: Zero-shot `krea2_style_reference.safetensors` image style reference or MOSS composition + Krea 2 style LoRA transfer for concept art lineups.
3. **Character Sheet (`sheet`)**: Single reference to `2000x1200` 4-view turnaround (`QuadView_krea2_v1` / `Krea2 Identity Edit V2`, `grounding_px=0`), automatic 4-panel slicing (`portrait`, `front`, `side`, `back`), and SG-01 Rift Frame-ready export.
4. **Edit & Inpaint (`edit`)**: Single-image & dual-image instruction editing (`Krea2 Edit V2` with `ref_boost`/`ref_position`/`ref_boost_mask` or Apache-2.0 `MOSS-Image-Edit`), interactive HTML5 canvas mask painting, and dedicated inpainting (`krea2-inpaint-edit` / `krea2-anypaint` / `SetLatentNoiseMask`).
5. **Pose Transfer (`pose`)**: Reference pose extraction + `Z-Image-Turbo-Fun-Controlnet-Union-2.1` or `MOSSImageControl` depth/color guidance, with optional Krea 2 stylization pass.
6. **Pixel Art Forge (`pixel`)**: `Krea 2 + k2-pixel32/64/128` (MIT) + deterministic grid snapping (one sample per drawn pixel; alpha-weighted BOX downsampling when no grid is found), `<=32`-color palette quantization, ToonOut cutout (`~/Models/shared/toonout`), and `pixel-asset-studio` export.
7. **Game UI (`ui`)**: `ui_screen`, `ui_kit` (both MOSS-Image 8-step; MOSS Edit when a reference is given) and `ui_icons` (Krea 2 + `k2-pixel` for English names; MOSS + MOSS Pixel Art when a name is Chinese, which Krea 2 misreads). Terms:
   - **Look**: `painted` (smooth, soft edges) or `pixel` (MOSS Pixel Art LoRA `civ_3024672_moss_pixelart`, 8 px per drawn pixel, hard edges, one palette per kit).
   - **Part**: one drawing on a flat green or magenta backdrop, cut out and mirrored left to right. Parts are drawn one by one, so one can be redone while the rest of the kit stays.
   - **Nine-slice margins**: the corners that keep their size; everything between them is one repeated line. An axis without a plain run is drawn once more, then kept at a fixed size and reported by QA.
   - **States**: `normal`, `hover`, `pressed`, `disabled`, derived from one drawing by colour only, so size and outline are identical.
   - **Kit**: the folder with PNG files, `overview.png` and `ui_kit.json`. `ui_kit.py` owns the part table and the cutting.
8. **4K / 6K Super-Res (`upscale`)**: Three selectable high-res engines — `Krea 2` dual-pass `bislerp 1.5x` + MKL ColorMatch, `4x SR + Tiled VAE + Krea 2 3-step refine`, and `Ultimate SD Upscale` (`denoise=0.12`) / optional `SeedVR2`.
9. **LoRA & Model Lab (`loras`)**: Local LoRA asset manager (auto-detecting safetensors target architecture, trigger words, strength, tags, SHA-256), 7 model groups and the ComfyUI runtime kept by kakunouko (`data/components.json` pins every file; `data/models.json` describes the models), Studio/Native ComfyUI bridge, offline bundles, and `ai-toolkit` / `krea2edit-trainer` dataset + YAML config exporter.

## Where ComfyUI comes from

In this order: the server named by `--comfy-url` or `SILENT_CARTOGRAPHER_COMFY_URL` (then nothing else is tried); one that answers at `127.0.0.1:8188`; our own, started from the installed runtime on a free port when a picture needs it; the fixture backend.

The runtime is two read-only packs: `comfy-runtime-cu130` with Python and PyTorch, shared with other SG tools, and `silent-cartographer-comfy` with the ComfyUI version, custom nodes and few libraries this app needs (`desktop/comfy_pack.py`). One worker process holds the only kakunouko connection, because moving a folder waits until every user of it is gone.

## Cross-Mode Pipeline Chaining & Zero-GPU Fixture Mode

- Every generated artifact is recorded in `studio.sqlite` (WAL mode) with full parent lineage (`parent_artifact_id`), frozen recipe, compiled ComfyUI API graph, and SHA-256 digest.
- Any output artifact can be routed in one click to `style`, `sheet`, `edit`, `pose`, `pixel`, `ui`, or `upscale`. A finished UI screen goes on as the reference for a kit.
- Setting `SILENT_CARTOGRAPHER_TEST_BACKEND=fixture` runs all 9 modes, postprocessing, pixel quantization, 4-view slicing, UI cutting, MKL ColorMatch, QA scoring, and desktop E2E tests deterministically without a GPU.
