# The Silent Cartographer V2.1 CLI Schema Reference

All commands accept global flags before the subcommand:
`silent-cartographer [--data-dir PATH] [--models-dir PATH] [--comfy-url URL] [--backend auto|comfyui|fixture] <command>`

Every command emits UTF-8 JSON when `--json` is passed.

## Subcommands (62 Registered CLI Commands)

| Command | Purpose | Key Flags |
| :--- | :--- | :--- |
| `doctor` | Inspect GPU/VRAM/RAM, shared models, LoRAs, and ComfyUI health | `--json` |
| `models inspect` | List all 10 model groups, licenses, paths, and readiness states | `--json` |
| `models download` | Download missing files for a model group and verify SHA-256 | `--group <id> [--dry-run] --json` |
| `models register` | Register a local `.safetensors`/`.gguf` file into `~/Models/shared` | `<path> [--subdir diffusion_models] [--mode reference\|copy] --json` |
| `runtime install` | Install the managed ComfyUI runtime (~4 GB) | `--json` |
| `runtime verify-nodes` | Validate every pipeline graph against the live ComfyUI node registry | `--json` |
| `runtime set-remote` | Point ComfyUI execution to a remote server URL (empty resets to local) | `[url] --json` |
| `kakunouko …` | Folders (`locations set\|move`), `repair`, `usage`, `clean`, `mirrors`, `checkup`, `diagnostics` | `--json` |
| `styles categories` | List all style categories in the 397-style library | `--json` |
| `styles search` | Search upgraded bilingual styles by keyword or category | `[--query TEXT] [--category ID] [--limit 30] --json` |
| `styles show` | Show full prompt metadata and upgraded fields for one style ID | `<style_id> --json` |
| `presets list` | Search the 48 curated V2.1 flagship presets (+ 112 `@variants`) | `[--query TEXT] [--category ID] [--mood M] [--engine E] [--limit 60] --json` |
| `presets resolve` | Resolve a `preset` or `preset@variant` reference into compiled fields | `<preset_ref> --json` |
| `blocks list` | List the 5 visual director rails (`medium`, `lighting`, `camera`, `palette`, `finish`) and 36 blocks | `--json` |
| `reverse analyze` | Reverse-engineer style DNA, palette, and tags (GPU Qwen3-VL + WD-EVA02 or CPU fallback) | `<image_path> [--vlm-profile qwen3_vl_4b\|qwen3_vl_8b\|joycaption\|cpu_only] --json` |
| `reverse compile` | Compile reverse analysis into an editable recipe with Keep toggles | `<image_path> [--strategy stay_close\|fresh_twist\|mashup] [--subject TEXT] [--subject-zh TEXT] [--engine E] [--drop LIST] --json` |
| `loras list` | Scan and list local LoRAs by family or category | `[--family krea2\|moss\|zimage\|anima] [--category CAT] --json` |
| `loras registry` | Browse the remote `slassgear.com` LoRA registry (zero pre-installed) | `[--url URL] [--refresh] --json` |
| `loras resolve-url` | Inspect a HuggingFace/ModelScope/Civitai/direct LoRA URL without downloading | `<url> --json` |
| `loras install-registry` | Install a LoRA by ID from the remote registry | `<registry_id> [--url URL] [--favorite] --json` |
| `loras install-url` | Download, safetensors-audit, and install any LoRA by URL | `<url> [--file F] [--name N] [--family krea2\|moss\|zimage\|anima] [--variant default\|turbo\|raw] [--category C] [--trigger T] [--strength 0.85] [--nsfw] [--favorite] --json` |
| `loras import` | Validate safetensors header and import a local LoRA (duplicates rename to `name-2`) | `<path> [--category CAT] [--trigger WORD] [--strength 0.85] [--nsfw] --json` |
| `loras favorite` | Star or unstar an installed LoRA | `<lora_id> [--off] --json` |
| `loras uninstall` | Remove a LoRA from the studio library (optionally delete managed file) | `<lora_id> [--delete-file] --json` |
| `loras quick-test` | Run a 1-click same-seed Baseline vs LoRA A/B comparison | `<lora_id> [--prompt TEXT] [--seed 4242] --json` |
| `loras strength-sweep` | Run a 4-tile fixed-seed LoRA strength strip (default `0.0,0.5,0.8,1.1`) | `<lora_id> [--prompt TEXT] [--strengths LIST] [--seed 4242] --json` |
| `loras budget` | Check same-family LoRA stacking weight budget and auto-balance advice | `--lora SPEC [--lora SPEC ...] --json` |
| `loras token` | Inspect or save Civitai API token (stored `0600`, never echoed) | `[--set TOKEN] --json` |
| `loras candidates` | List curated staged candidate LoRAs | `--json` |
| `loras promote` | Promote user-approved candidate LoRAs into the active library | `--ids id1,id2\|all [--no-download] --json` |
| `loras export-trainer` | Export `ai-toolkit` dataset + YAML config with 12 GB VRAM warnings | `--name N --family krea2\|moss\|zimage\|anima --trigger T --images IMG... --out DIR [--resolution 768] [--steps 1500] --json` |
| `compile` | Dry-run compile prompt + ComfyUI graph + conflict & VRAM barrier check | `--mode <mode> --pipeline <pipe> [--preset REF] [--style ID] [--blocks LIST] --prompt ... --json` |
| `gen` | Run Concept & T2I (`moss+krea2`, `krea2`, `moss`, `zimage`, `zimage+krea2`, `krea2+zimage`, `anima`) | `--pipeline`, `--preset`, `--style`, `--blocks`, `--prompt`, `--prompt-zh`, `--lora`, `--auto-route`, `--fast-8step`, `--full-image-polish`, `--aspect`, `--seed`, `--nsfw`, `-o` |
| `style-transfer` | Run Style Reference (`krea2_style_ref`) or MOSS+Krea2 (`moss+krea2`) transfer | `--source <ref.png>`, `--pipeline krea2_style_ref\|moss+krea2`, `--prompt`, `-o` |
| `character-sheet` | Generate `2000x1200` 4-view turnaround (`krea2_identity_sheet`, `krea2_quadview`) + auto-slice | `--source <char.png>`, `--grounding-px 0`, `--sheet-notes TEXT`, `-o` |
| `edit` | Single/dual-image edit (`krea2_edit_v2`, Apache-2.0 `moss_edit`, `krea2_inpaint`, `anima_inpaint`) | `--source`, `--source-b`, `--mask`, `--edit-kind identity\|general`, `--ref-boost 4.0`, `--ref-boost-a 1.0`, `-o` |
| `inpaint` | Dedicated mask inpainting (defaults to `krea2_inpaint`; supports `anima_inpaint`, `moss_edit`) | `--source`, `--mask`, `--prompt`, `--pipeline`, `-o` |
| `pose` | Action/pose transfer (`zimage_pose`, `zimage_pose+krea2`, `moss_depth`, `anima_pose`) | `--source <pose.png>`, `--control-strength 0.85`, `--prompt`, `--prompt-zh`, `-o` |
| `pixel` | Pixel art sprite (`krea2_pixel`) + cutout + grid snap + `<=32`-color quantization | `--pixel-grid 32\|64\|128`, `--max-colors 32`, `[--no-remove-bg]`, `--prompt`, `-o` |
| `ui` | Game UI: whole screen (`ui_screen`), nine-slice kit (`ui_kit`), or pixel icons (`ui_icons`) | `--make screen\|kit\|icons`, `--look painted\|pixel`, `--prompt-zh`, `--source`, `--parts`, `--items` / `--items-file`, `--pixel-grid`, `--from-kit <id\|dir>`, `--export-dir DIR`, `-o` |
| `upscale` | 4K/6K super-resolution (`sr4x_krea2_4k`, `krea2_dual_15x`, `usdu_4k`) | `--source`, `--scale-by 1.5`, `--target-mp 12`, `-o` |
| `batch` | Run multi-line prompt queue from text file(s) across any mode | `--prompts-file FILE [--prompts-zh-file FILE] [--mode concept] ... --json` |
| `qa` | Run 100-point 7-domain objective QA check on an image artifact | `<image_path> --mode <mode> [--pipeline P] [--reference REF] [--mask M] [--max-colors 32] --json` |
| `qa-gate check-static` | Tier 1 static catalog audit (`styles_397`, `presets_v2`, `visual_blocks`, LoRA registry) | `--json` |
| `qa-gate check-reverse` | Tier 2 12-image Style Reverse accuracy benchmark | `--json` |
| `qa-gate check-presets` | Tier 3 audit of all 48 presets, 112 `@variants`, aliases, opt-in packs, styles, and blocks | `--json` |
| `qa-gate report` | Run static + reverse + presets gates and compute weighted release score | `--json` |
| `qa-gate lint` | Run zero-GPU pre-render recipe linter | `--recipe-json <json_or_path> --json` |
| `qa-gate apply-fix` | Apply a machine-executable QA `fix_action` to a recipe | `--recipe-json <json_or_path> --fix-json <json> --json` |
| `bundle create\|verify\|install` | Create, verify, or import offline model + runtime bundles | `--output DIR [--groups ID ...]`, `<bundle>`, `[--mode reference\|copy] --json` |
| `serve` | Run local HTTP JSON-RPC API server (`GET /health`, `POST /api/rpc`) | `[--host 127.0.0.1] [--port 18660]` |

## Common Generation Flags

Available on `compile`, `gen`, `style-transfer`, `character-sheet`, `edit`, `inpaint`, `pose`, `pixel`, `ui`, `upscale`, and `batch`:

- Prompting & presets: `--prompt`, `--prompt-zh`, `--negative`, `--pipeline`, `--preset <id[@variant]>`, `--style <style_id>`, `--blocks <id1,id2,...>`
- Canvas & sampling: `--aspect 1:1|2:3|3:2|3:4|9:16|16:9|sheet`, `--width`, `--height`, `--megapixels`, `--seed`, `--steps`, `--cfg`
- Routing & accelerators: `--lora SPEC` (repeatable up to 5), `--auto-route`, `--fast-8step` (MOSS 8-step DMD / Z-Image 8-step Distill / Anima Turbo 10-step), `--full-image-polish` (Z-Image low-denoise full-image anti-plastic polish on `krea2+zimage`), `--nsfw`
- References & controls: `--source`, `--source-b`, `--mask`, `--ref-boost`, `--ref-boost-a`, `--grounding-px`, `--control-strength`, `--sheet-notes`, `--edit-kind identity|general`, `--scale-by`, `--target-mp`
- Output & project: `--project <id>` (defaults to `cli-default`), `-o / --output <path>`, `--json`

## `--lora` Flag Format

Repeat `--lora` up to 5 user LoRAs (pipeline-required system LoRAs layer automatically on top):
`--lora "filename.safetensors[:strength[:trigger_word[:family]]]"`

- Supported families: `krea2`, `moss`, `zimage`, `anima` (defaults to `krea2`, strength `0.85`).
- Example: `--lora "krea2_retroanime.safetensors:0.8:purple retro anime style:krea2"`
- Example: `--lora "anima-turbo-lora-v0.2.safetensors:0.85::anima"`

## Project Data Folder Locking

Projects can be moved to another folder from the desktop app (**LoRA & models → Base Models**). While a move is in progress, any command touching project data exits with code `2` (`The projects are being moved`); retry after the move finishes. The desktop app refuses to start a move while a CLI command or `serve` is running.
