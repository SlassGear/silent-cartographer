# The Silent Cartographer CLI Schema Reference

All commands accept global flags before the subcommand:
`silent-cartographer [--data-dir PATH] [--models-dir PATH] [--comfy-url URL] [--backend auto|comfyui|fixture] <command>`

## Subcommands

| Command | Purpose | Key Flags |
| :--- | :--- | :--- |
| `doctor` | Inspect GPU/VRAM/RAM, shared models, LoRAs, ComfyUI status | `--json` |
| `models inspect` | List all 7 model groups, licenses, and paths and states | `--json` |
| `models download` | Download what a group is missing and check it by SHA-256 | `--group <id> [--dry-run] --json` |
| `models register` | Safely register a local `.safetensors`/`.gguf` file | `<path> --subdir <dir> --mode reference\|copy` |
| `runtime install` | Install the ComfyUI runtime (about 4 GB) | `--json` |
| `runtime verify-nodes` | Check every pipeline against the running ComfyUI | `--json` |
| `kakunouko …` | Folders (`locations set\|move`), `repair`, `usage`, `clean`, `mirrors`, `checkup`, `diagnostics`; run it alone for the list | `--json` |
| `styles categories` | List all 12 style categories (397 total) | `--json` |
| `styles search` | Search bilingual styles by keyword or category | `--query TEXT [--category ID] [--limit N] --json` |
| `styles show` | Show full prompt metadata for a style ID | `<style_id> --json` |
| `loras list` | List scanned & imported local LoRAs | `[--family krea2\|moss\|zimage] [--category CAT] --json` |
| `loras import` | Validate safetensors header and import local LoRA. Another LoRA with the same file name keeps it; the new one becomes `name-2` (see `filename`) | `<path> [--category style] [--trigger WORD] [--strength 0.85] [--nsfw]` |
| `loras export-trainer` | Export `ai-toolkit` dataset + YAML config with 12GB/RAM warnings. Files of an earlier export stay, and other pictures get a folder of their own, so use the returned `config_yaml` and `dataset_dir` | `--name N --family krea2\|moss\|zimage --trigger T --images ... --out DIR` |
| `compile` | Dry-run compile prompt + ComfyUI graph + conflict check | `--mode <mode> --pipeline <pipe> --prompt ... --json` |
| `gen` | Run Concept & T2I (`moss+krea2`, `krea2`, `moss`, `zimage`, `zimage+krea2`, `krea2+zimage`) | `--pipeline`, `--style`, `--prompt`, `--prompt-zh`, `--lora`, `--aspect`, `--seed`, `--nsfw`, `-o` |
| `style-transfer` | Run Style Reference or MOSS+Krea2 transfer | `--source <ref.png>`, `--pipeline krea2_style_ref\|moss+krea2`, `--prompt`, `-o` |
| `character-sheet` | Generate 2000×1200 4-view turnaround + auto-slice panels | `--source <char.png>`, `--grounding-px 0`, `-o` |
| `edit` | Single/dual-image edit (`krea2_edit_v2` or Apache-2.0 `moss_edit`) | `--source`, `--source-b`, `--mask`, `--edit-kind identity\|general`, `--ref-boost 4.0`, `-o` |
| `inpaint` | Dedicated mask inpainting (`krea2_inpaint`) | `--source`, `--mask`, `--prompt`, `-o` |
| `pose` | Action/pose transfer (`zimage_pose`, `zimage_pose+krea2`, `moss_depth`) | `--source <pose.png>`, `--prompt`, `--prompt-zh`, `-o` |
| `pixel` | Pixel art sprite + deterministic cutout + `<=32`-color quantization | `--pixel-grid 32\|64\|128`, `--max-colors 32`, `--prompt`, `-o` |
| `ui` | Game UI: whole screen, kit of stretchable parts, or pixel icons | `--make screen\|kit\|icons`, `--look painted\|pixel`, `--prompt-zh`, `--source <reference>`, `--parts panel,title,button,tab,slot,close,bar`, `--items TEXT` (repeat) or `--items-file`, `--pixel-grid`, `--from-kit <artifact id\|folder>`, `--export-dir DIR`, `-o` |
| `upscale` | 4K/6K super-resolution (`sr4x_krea2_4k`, `krea2_dual_15x`, `usdu_4k`) | `--source`, `--scale-by 1.5`, `--target-mp 12`, `-o` |
| `qa` | Run 100-point objective QA check | `<image_path> --mode <mode> [--reference <ref.png>] [--max-colors 32] --json` |
| `bundle create\|verify\|install` | Offline bundles with models and the runtime | `--output DIR [--groups ID …]`, `<folder>`, `--mode reference\|copy` |
| `serve` | Run local HTTP JSON-RPC server (`GET /health`, `POST /api/rpc`) | `--host 127.0.0.1 --port 18660` |

The projects move to another folder in the app (LoRA & models > Base Models). While they move, every command that uses them ends with code 2 and "The projects are being moved"; run it again afterwards. The app refuses to move them while a command or `serve` runs.

## `--lora` Flag Format
Repeat `--lora` up to 5 times:
`--lora "filename.safetensors:strength:trigger_word:family"`
Example: `--lora "krea2_retroanime.safetensors:0.8:purple retro anime style:krea2"`
