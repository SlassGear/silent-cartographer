"""Unified CLI (`silent-cartographer`) with structured --json output for humans and AI Agent Skills."""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path
from typing import Any

from libkakunouko import KitError

from .comfy_runtime import ComfyUIError
from .graphs import SUPPORTED_MODES, SUPPORTED_PIPELINES, compile_recipe
from .qa import evaluate_artifact
from .server import run_http_server
from .data_move import DataMoveError
from .models import COMPONENTS_FILE, RUNTIME, kit_program
from .service import MissingModels, StudioService
from .ui_kit import LOOKS, PARTS

KIT_COMMAND = "kakunouko"


def _emit(data: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))


def _show_progress(step: dict[str, Any]) -> None:
    """One line on a terminal that stays in place; nothing into a pipe."""
    if sys.stderr.isatty():
        done, total = step["bytes_done"], step["bytes_total"]
        text = f"{step['stage']} {step.get('component', '')} {done / 1e9:.2f}/{total / 1e9:.2f} GB"
        print(f"\r{text[:100]:<100}", end="\n" if done == total else "", file=sys.stderr, flush=True)


def _parse_lora_flags(values: list[str] | None) -> list[dict[str, Any]]:
    loras: list[dict[str, Any]] = []
    for raw in values or []:
        parts = raw.split(":")
        filename = parts[0].strip()
        strength = float(parts[1]) if len(parts) > 1 and parts[1].strip() else 0.85
        trigger = parts[2].strip() if len(parts) > 2 else ""
        family = parts[3].strip() if len(parts) > 3 else "krea2"
        loras.append({"filename": filename, "strength": strength, "trigger_word": trigger, "family": family})
    return loras


def _add_common_gen_flags(p: argparse.ArgumentParser, default_mode: str) -> None:
    p.add_argument("--prompt", default="", help="English or primary prompt")
    p.add_argument("--prompt-zh", default=None, help="Chinese semantic prompt (for MOSS / Z-Image track)")
    p.add_argument("--negative", default=None, help="Negative prompt override")
    p.add_argument("--pipeline", default=None, help=f"Pipeline ({', '.join(SUPPORTED_PIPELINES[default_mode])})")
    p.add_argument("--style", dest="style_id", default=None, help="Style ID from the 397-style library")
    p.add_argument("--preset", dest="preset_id", default=None, help="Curated preset ID (supports preset@variant syntax)")
    p.add_argument("--blocks", dest="visual_blocks", default=None, help="Comma-separated visual director block IDs")
    p.add_argument("--aspect", default=None, help="Aspect ratio (1:1, 2:3, 3:2, 3:4, 9:16, 16:9, sheet)")
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--megapixels", type=float, default=1.0)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--steps", type=int, default=None)
    p.add_argument("--cfg", type=float, default=None)
    p.add_argument("--lora", action="append", dest="loras", help="LoRA spec: filename[:strength[:trigger[:family]]]")
    p.add_argument("--auto-route", action="store_true", help="Automatically route or bridge dual-pass pipeline from loaded LoRAs")
    p.add_argument("--nsfw", action="store_true", help="Enable opt-in NSFW profile (Heretic encoder / MOSS NSFW)")
    p.add_argument("--source", dest="source_image", default=None, help="Primary input/reference image path")
    p.add_argument("--source-b", dest="source_image_b", default=None, help="Secondary reference image path (dual-image edit)")
    p.add_argument("--mask", dest="mask_image", default=None, help="Mask image path for inpainting")
    p.add_argument("--ref-boost", type=float, default=None)
    p.add_argument("--ref-boost-a", type=float, default=None)
    p.add_argument("--grounding-px", type=int, default=None)
    p.add_argument("--control-strength", type=float, default=None)
    p.add_argument("--sheet-notes", default=None, help="Extra turnaround sheet notes")
    p.add_argument("--edit-kind", choices=["identity", "general"], default="identity")
    p.add_argument("--pixel-grid", type=int, choices=[32, 64, 128], default=64)
    p.add_argument("--max-colors", type=int, default=32)
    p.add_argument("--no-remove-bg", action="store_true", help="Keep pixel art background instead of cutting out")
    p.add_argument("--scale-by", type=float, default=None)
    p.add_argument("--target-mp", type=float, default=None)
    p.add_argument("--fast-8step", action="store_true", help="Enable 8-step/Turbo fast acceleration LoRA (MOSS / Z-Image / Anima)")
    p.add_argument("--full-image-polish", action="store_true", help="Enable full-image low-denoise Z-Image anti-plastic polish on krea2+zimage")
    p.add_argument("--project", default=None, help="Project ID (auto-creates cli-default if omitted)")
    p.add_argument("-o", "--output", default=None, help="Copy final output image to this path")
    p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")


def _args_to_recipe(args: argparse.Namespace, mode: str) -> dict[str, Any]:
    r: dict[str, Any] = {
        "mode": mode,
        "prompt": args.prompt,
        "seed": args.seed,
        "megapixels": args.megapixels,
        "nsfw": args.nsfw,
        "loras": _parse_lora_flags(args.loras),
        "edit_kind": args.edit_kind,
        "pixel_grid": args.pixel_grid,
        "max_colors": args.max_colors,
        "fast_8step": args.fast_8step,
    }
    if getattr(args, "no_remove_bg", False):
        r["remove_bg"] = False
    if getattr(args, "auto_route", False):
        r["auto_route"] = True
    if getattr(args, "full_image_polish", False):
        r["full_image_polish"] = True
    if getattr(args, "visual_blocks", None):
        r["visual_blocks"] = [b.strip() for b in str(args.visual_blocks).split(",") if b.strip()]
    for k in (
        "prompt_zh",
        "pipeline",
        "style_id",
        "preset_id",
        "aspect",
        "width",
        "height",
        "steps",
        "cfg",
        "source_image",
        "source_image_b",
        "mask_image",
        "ref_boost",
        "ref_boost_a",
        "grounding_px",
        "control_strength",
        "sheet_notes",
        "scale_by",
        "target_mp",
    ):
        val = getattr(args, k, None)
        if val is not None:
            r[k] = val
    if args.negative is not None:
        r["negative_prompt"] = args.negative
    return r


def _args_to_ui_recipe(args: argparse.Namespace) -> dict[str, Any]:
    if args.ui_from and not args.ui_parts:
        raise ValueError("--from-kit needs --parts: name the parts to redo")
    if args.export_dir and not args.ui_from and args.make == "screen" and args.ui_look != "pixel":
        raise ValueError("A painted screen is one picture: use --output instead of --export-dir")
    pipeline = "ui_kit" if args.ui_from else f"ui_{args.make}"
    # The same seed would only draw the same part again.
    seed = args.seed if args.seed is not None else random.randrange(2**31) if args.ui_from else 42
    r = _args_to_recipe(args, "ui") | {"pipeline": pipeline, "seed": seed}
    if (megapixels := r.pop("megapixels")) is not None:
        r["ui_megapixels"] = megapixels
    # Only a picture named here is a reference; the project's last source has nothing to do with this run.
    if not args.source_image and not args.ui_from:
        r["source_image"] = ""
    items = list(args.ui_items or [])
    if args.items_file:
        items += Path(args.items_file).read_text(encoding="utf-8").splitlines()
    for key, value in (("ui_look", args.ui_look), ("ui_parts", args.ui_parts), ("ui_items", items), ("ui_from", args.ui_from)):
        if value:
            r[key] = value
    return r


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="silent-cartographer", description="The Silent Cartographer unified CLI")
    parser.add_argument("--data-dir", default=None, help="Data folder (default: $SILENT_CARTOGRAPHER_DATA_DIR or ~/.local/share/silent-cartographer)")
    parser.add_argument("--models-dir", default=None, help="Put new models into this folder from now on. All SG tools share the setting")
    parser.add_argument("--comfy-url", default=None, help="Use only this ComfyUI (default: the one at http://127.0.0.1:8188 if it runs, else the installed runtime)")
    parser.add_argument("--backend", choices=["auto", "comfyui", "fixture"], default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_doc = sub.add_parser("doctor", help="Inspect GPU, VRAM, shared models, LoRAs, and ComfyUI health")
    p_doc.add_argument("--json", action="store_true", dest="as_json")

    # models
    p_mod = sub.add_parser("models", help="Inspect, download, or register local weights")
    mod_sub = p_mod.add_subparsers(dest="models_cmd", required=True)
    p_mi = mod_sub.add_parser("inspect")
    p_mi.add_argument("--json", action="store_true", dest="as_json")
    p_md = mod_sub.add_parser("download")
    p_md.add_argument("--group", required=True)
    p_md.add_argument("--dry-run", action="store_true", help="Only show the state of the files")
    p_md.add_argument("--json", action="store_true", dest="as_json")
    p_mr = mod_sub.add_parser("register")
    p_mr.add_argument("path")
    p_mr.add_argument("--subdir", default="diffusion_models")
    p_mr.add_argument("--mode", choices=["reference", "copy"], default="reference")
    p_mr.add_argument("--json", action="store_true", dest="as_json")

    # styles
    p_st = sub.add_parser("styles", help="Browse and search the 397 bilingual art style catalog")
    st_sub = p_st.add_subparsers(dest="styles_cmd", required=True)
    p_sc = st_sub.add_parser("categories")
    p_sc.add_argument("--json", action="store_true", dest="as_json")
    p_ss = st_sub.add_parser("search")
    p_ss.add_argument("--query", default="")
    p_ss.add_argument("--category", default=None)
    p_ss.add_argument("--limit", type=int, default=30)
    p_ss.add_argument("--json", action="store_true", dest="as_json")
    p_sh = st_sub.add_parser("show")
    p_sh.add_argument("style_id")
    p_sh.add_argument("--json", action="store_true", dest="as_json")

    # loras
    p_lo = sub.add_parser("loras", help="Manage local LoRA library and export ai-toolkit training kits")
    lo_sub = p_lo.add_subparsers(dest="loras_cmd", required=True)
    p_ll = lo_sub.add_parser("list")
    p_ll.add_argument("--family", default=None)
    p_ll.add_argument("--category", default=None)
    p_ll.add_argument("--json", action="store_true", dest="as_json")
    p_li = lo_sub.add_parser("import")
    p_li.add_argument("path")
    p_li.add_argument("--category", default=None)
    p_li.add_argument("--trigger", default=None)
    p_li.add_argument("--strength", type=float, default=None)
    p_li.add_argument("--nsfw", action="store_true", default=None)
    p_li.add_argument("--json", action="store_true", dest="as_json")
    p_lt = lo_sub.add_parser("export-trainer")
    p_lt.add_argument("--name", required=True)
    p_lt.add_argument("--family", choices=["krea2", "moss", "zimage", "anima"], default="krea2")
    p_lt.add_argument("--trigger", required=True)
    p_lt.add_argument("--images", nargs="+", required=True)
    p_lt.add_argument("--out", required=True)
    p_lt.add_argument("--resolution", type=int, default=768)
    p_lt.add_argument("--steps", type=int, default=1500)
    p_lt.add_argument("--json", action="store_true", dest="as_json")
    p_lc = lo_sub.add_parser("candidates", help="List curated staged candidate LoRAs")
    p_lc.add_argument("--json", action="store_true", dest="as_json")
    p_lp = lo_sub.add_parser("promote", help="Promote user-approved candidate LoRAs into the active studio library")
    p_lp.add_argument("--ids", required=True, help="Comma-separated candidate IDs (or 'all')")
    p_lp.add_argument("--no-download", action="store_true")
    p_lp.add_argument("--json", action="store_true", dest="as_json")
    p_lr = lo_sub.add_parser("registry", help="Browse remote slassgear.com LoRA registry (zero pre-installed)")
    p_lr.add_argument("--url", default=None, help="Override registry JSON URL (defaults to slassgear.com)")
    p_lr.add_argument("--refresh", action="store_true")
    p_lr.add_argument("--json", action="store_true", dest="as_json")
    p_lres = lo_sub.add_parser("resolve-url", help="Inspect a HuggingFace/ModelScope/direct LoRA URL without downloading")
    p_lres.add_argument("url")
    p_lres.add_argument("--json", action="store_true", dest="as_json")
    p_liu = lo_sub.add_parser("install-url", help="Download, safetensors-audit, and install any LoRA directly by URL")
    p_liu.add_argument("url")
    p_liu.add_argument("--file", default=None)
    p_liu.add_argument("--name", default=None)
    p_liu.add_argument("--family", choices=["krea2", "moss", "zimage", "anima"], default=None)
    p_liu.add_argument("--variant", choices=["default", "turbo", "raw"], default=None)
    p_liu.add_argument("--category", default=None)
    p_liu.add_argument("--trigger", default=None)
    p_liu.add_argument("--strength", type=float, default=None)
    p_liu.add_argument("--nsfw", action="store_true", default=None)
    p_liu.add_argument("--favorite", action="store_true")
    p_liu.add_argument("--json", action="store_true", dest="as_json")
    p_lir = lo_sub.add_parser("install-registry", help="Install a LoRA by ID from the slassgear.com remote registry")
    p_lir.add_argument("registry_id")
    p_lir.add_argument("--url", default=None)
    p_lir.add_argument("--favorite", action="store_true")
    p_lir.add_argument("--json", action="store_true", dest="as_json")
    p_lf = lo_sub.add_parser("favorite", help="Star or unstar an installed LoRA")
    p_lf.add_argument("lora_id")
    p_lf.add_argument("--off", action="store_true")
    p_lf.add_argument("--json", action="store_true", dest="as_json")
    p_lu = lo_sub.add_parser("uninstall", help="Remove a LoRA from the studio library (optionally delete weight file)")
    p_lu.add_argument("lora_id")
    p_lu.add_argument("--delete-file", action="store_true", help="Also delete the file. Refused when this app did not install it or it changed since; of an imported link only the link goes")
    p_lu.add_argument("--json", action="store_true", dest="as_json")
    p_lqt = lo_sub.add_parser("quick-test", help="Run a 1-click same-seed Baseline vs LoRA A/B test")
    p_lqt.add_argument("lora_id")
    p_lqt.add_argument("--prompt", default=None)
    p_lqt.add_argument("--seed", type=int, default=4242)
    p_lqt.add_argument("--json", action="store_true", dest="as_json")
    p_lsw = lo_sub.add_parser("strength-sweep", help="Run a 4-tile fixed-seed LoRA strength strip (0.0/0.5/0.8/1.1)")
    p_lsw.add_argument("lora_id")
    p_lsw.add_argument("--prompt", default=None)
    p_lsw.add_argument("--strengths", default=None, help="Comma-separated strengths (e.g. 0.0,0.5,0.8,1.1)")
    p_lsw.add_argument("--seed", type=int, default=4242)
    p_lsw.add_argument("--json", action="store_true", dest="as_json")
    p_lb = lo_sub.add_parser("budget", help="Check same-family LoRA stacking weight budget and auto-balance")
    p_lb.add_argument("--lora", action="append", dest="loras", required=True)
    p_lb.add_argument("--json", action="store_true", dest="as_json")
    p_ltok = lo_sub.add_parser("token", help="Inspect or configure Civitai API token (stored 0600, never echoed)")
    p_ltok.add_argument("--set", dest="token_value", default=None, help="Save token (or empty string to clear)")
    p_ltok.add_argument("--json", action="store_true", dest="as_json")

    # presets (48 curated V2.1 recipes with @variant support)
    p_pr = sub.add_parser("presets", help="Browse and resolve the 48 curated flagship recipes and @variants")
    pr_sub = p_pr.add_subparsers(dest="presets_cmd", required=True)
    p_prl = pr_sub.add_parser("list", help="Search curated commercial-safe presets")
    p_prl.add_argument("--query", default="")
    p_prl.add_argument("--category", default=None)
    p_prl.add_argument("--mood", default=None)
    p_prl.add_argument("--engine", default=None)
    p_prl.add_argument("--limit", type=int, default=60)
    p_prl.add_argument("--json", action="store_true", dest="as_json")
    p_prr = pr_sub.add_parser("resolve", help="Resolve a preset@variant reference into its compiled fields")
    p_prr.add_argument("preset_ref")
    p_prr.add_argument("--json", action="store_true", dest="as_json")

    # blocks (5-rail visual director building blocks)
    p_bl = sub.add_parser("blocks", help="Inspect the 5-rail visual art director building blocks")
    bl_sub = p_bl.add_subparsers(dest="blocks_cmd", required=True)
    p_bll = bl_sub.add_parser("list", help="List visual director rails and blocks")
    p_bll.add_argument("--json", action="store_true", dest="as_json")

    # reverse (GPU-accelerated + CPU fallback style & image reverse)
    p_rv = sub.add_parser("reverse", help="Reverse-engineer style DNA, palette, tags, and matching recipes from a reference image")
    rv_sub = p_rv.add_subparsers(dest="reverse_cmd", required=True)
    p_rva = rv_sub.add_parser("analyze", help="Analyze a reference image (GPU Qwen3-VL + WD-EVA02 + CSD-ViT-L, or CPU fallback)")
    p_rva.add_argument("image_path")
    p_rva.add_argument("--vlm-profile", choices=["qwen3_vl_4b", "qwen3_vl_8b", "joycaption", "cpu_only"], default="qwen3_vl_4b")
    p_rva.add_argument("--json", action="store_true", dest="as_json")
    p_rvc = rv_sub.add_parser("compile", help="Compile a reverse analysis into an editable recipe with Keep toggles")
    p_rvc.add_argument("image_path")
    p_rvc.add_argument("--strategy", choices=["stay_close", "fresh_twist", "mashup"], default="fresh_twist")
    p_rvc.add_argument("--subject", default="")
    p_rvc.add_argument("--subject-zh", default="")
    p_rvc.add_argument("--engine", default=None)
    p_rvc.add_argument("--drop", default="", help="Comma-separated dimensions to uncheck from Keep (palette,medium,lighting,camera,aspect,subject)")
    p_rvc.add_argument("--json", action="store_true", dest="as_json")

    # compile (dry-run)
    p_comp = sub.add_parser("compile", help="Dry-run compile prompt + ComfyUI graph and report conflicts")
    p_comp.add_argument("--mode", choices=list(SUPPORTED_MODES), default="concept")
    _add_common_gen_flags(p_comp, "concept")

    # mode commands
    for cmd_name, mode in [
        ("gen", "concept"),
        ("style-transfer", "style"),
        ("character-sheet", "sheet"),
        ("edit", "edit"),
        ("inpaint", "edit"),
        ("pose", "pose"),
        ("pixel", "pixel"),
        ("upscale", "upscale"),
    ]:
        pm = sub.add_parser(cmd_name, help=f"Run {mode} workflow ({cmd_name})")
        _add_common_gen_flags(pm, mode)

    p_ui = sub.add_parser("ui", help="Design game UI: a whole screen, a kit of stretchable parts, or pixel icons")
    _add_common_gen_flags(p_ui, "ui")
    p_ui.add_argument("--make", choices=["screen", "kit", "icons"], default="screen")
    p_ui.add_argument("--look", dest="ui_look", choices=list(LOOKS), default=None, help="For screen and kit (default: painted; with --from-kit, that kit's look)")
    p_ui.add_argument("--parts", dest="ui_parts", default=None, help=f"Comma-separated kit parts (default: all of {', '.join(PARTS)})")
    p_ui.add_argument("--items", dest="ui_items", action="append", default=None, help="One icon to draw, in English or Chinese; repeat for more")
    p_ui.add_argument("--items-file", default=None, help="Text file with one icon per line")
    p_ui.add_argument("--from-kit", dest="ui_from", default=None, help="Artifact ID or folder of a kit: redo only --parts and keep the rest")
    p_ui.add_argument("--export-dir", default=None, help="Copy the kit, icon set or pixel screen with all its files into this folder")
    p_ui.set_defaults(seed=None, megapixels=None)

    # qa
    p_qa = sub.add_parser("qa", help="Run 100-point objective QA check on an image artifact")
    p_qa.add_argument("image_path")
    p_qa.add_argument("--mode", choices=list(SUPPORTED_MODES), default="concept")
    p_qa.add_argument("--reference", default=None)
    p_qa.add_argument("--mask", default=None)
    p_qa.add_argument("--pipeline", default=None)
    p_qa.add_argument("--max-colors", type=int, default=32)
    p_qa.add_argument("--json", action="store_true", dest="as_json")

    # qa-gate (Tier 1 static catalog, Tier 2 reverse benchmark, Tier 3 presets catalog, release report, pre-render lint, apply-fix)
    p_qg = sub.add_parser("qa-gate", help="Run Tier 1 static catalog, Tier 2 reverse benchmark, presets gate, release report, pre-render lint, or apply QA fix")
    qg_sub = p_qg.add_subparsers(dest="qa_gate_cmd", required=True)
    p_qgs = qg_sub.add_parser("check-static", help="Audit styles_397, presets_v2, visual_blocks, and LoRA registry")
    p_qgs.add_argument("--json", action="store_true", dest="as_json")
    p_qgr = qg_sub.add_parser("check-reverse", help="Run 12-image style reverse accuracy benchmark")
    p_qgr.add_argument("--json", action="store_true", dest="as_json")
    p_qgp = qg_sub.add_parser("check-presets", help="Audit all 48 curated presets, @variant resolutions, aliases, opt_in_packs, paired styles, and blocks")
    p_qgp.add_argument("--json", action="store_true", dest="as_json")
    p_qgrep = qg_sub.add_parser("report", help="Run static, reverse, and presets release gates and compute overall weighted release score")
    p_qgrep.add_argument("--json", action="store_true", dest="as_json")
    p_qgl = qg_sub.add_parser("lint", help="Run 0-GPU pre-render recipe linter")
    p_qgl.add_argument("--recipe-json", required=True, help="Recipe JSON string or path to recipe.json")
    p_qgl.add_argument("--json", action="store_true", dest="as_json")
    p_qgf = qg_sub.add_parser("apply-fix", help="Apply a machine-executable QA fix_action to a recipe")
    p_qgf.add_argument("--recipe-json", required=True, help="Recipe JSON string or path to recipe.json")
    p_qgf.add_argument("--fix-json", required=True, help="fix_action JSON string")
    p_qgf.add_argument("--json", action="store_true", dest="as_json")

    # bundle
    p_bu = sub.add_parser("bundle", help="Create, verify, or install offline bundles with models and the runtime")
    bu_sub = p_bu.add_subparsers(dest="bundle_cmd", required=True)
    p_bc = bu_sub.add_parser("create")
    p_bc.add_argument("--output", required=True)
    p_bc.add_argument("--groups", nargs="*", default=None)
    p_bc.add_argument("--json", action="store_true", dest="as_json")
    p_bv = bu_sub.add_parser("verify")
    p_bv.add_argument("bundle", help="Folder of the bundle, or the list inside it")
    p_bv.add_argument("--json", action="store_true", dest="as_json")
    p_bi = bu_sub.add_parser("install")
    p_bi.add_argument("bundle", help="Folder of the bundle, or the list inside it")
    p_bi.add_argument("--mode", choices=["reference", "copy"], default="reference")
    p_bi.add_argument("--json", action="store_true", dest="as_json")

    # serve
    p_sv = sub.add_parser("serve", help="Run local HTTP JSON-RPC API server")
    p_sv.add_argument("--host", default="127.0.0.1")
    p_sv.add_argument("--port", type=int, default=18660)

    # runtime
    p_rt = sub.add_parser("runtime", help="Install the ComfyUI runtime and verify live node schemas")
    rt_sub = p_rt.add_subparsers(dest="runtime_cmd", required=True)
    p_rtp = rt_sub.add_parser("install")
    p_rtp.add_argument("--json", action="store_true", dest="as_json")
    p_rtv = rt_sub.add_parser("verify-nodes")
    p_rtv.add_argument("--json", action="store_true", dest="as_json")
    p_rtr = rt_sub.add_parser("set-remote", help="Point ComfyUI execution to a remote server URL (or empty to use local)")
    p_rtr.add_argument("url", nargs="?", default="")
    p_rtr.add_argument("--json", action="store_true", dest="as_json")

    # Handled before the arguments are parsed; here for --help.
    sub.add_parser(KIT_COMMAND, help="Folders, repair, disk usage, mirrors, checkup: everything about models and runtime. Run it alone for its commands")

    # batch
    p_ba = sub.add_parser("batch", help="Run P5/P6 style multi-line batch prompt queue")
    p_ba.add_argument("--prompts-file", required=True, help="Text file with one prompt per line")
    p_ba.add_argument("--prompts-zh-file", default=None, help="Optional Chinese prompts file (one per line)")
    p_ba.add_argument("--mode", choices=list(SUPPORTED_MODES), default="concept")
    _add_common_gen_flags(p_ba, "concept")

    return parser


def main(argv: list[str] | None = None) -> int:
    # Output is UTF-8 JSON with Chinese text; a Windows pipe would otherwise use the ANSI code page and fail.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv[:1] == [KIT_COMMAND]:
            return subprocess.run([kit_program(), "--lock", COMPONENTS_FILE, *argv[1:]]).returncode
        args = build_parser().parse_args(argv)
        svc = StudioService(data_dir=args.data_dir, models_dir=args.models_dir, comfy_url=args.comfy_url, backend=args.backend)
    except (DataMoveError, KitError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        return _run(args, svc)
    except KitError as exc:
        print(f"{exc.key}: {exc}", file=sys.stderr)
        return 1
    except MissingModels as exc:
        print(f"{exc}. Install with: " + "; ".join(f"silent-cartographer models download --group {g}" for g in exc.groups), file=sys.stderr)
        return 1
    except ComfyUIError as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        svc.close()


def _run(args: argparse.Namespace, svc: StudioService) -> int:
    if args.cmd == "doctor":
        _emit(svc.doctor(), args.as_json)
        return 0
    if args.cmd == "models":
        if args.models_cmd == "inspect":
            _emit(svc.models.inspect(), args.as_json)
        elif args.models_cmd == "download":
            _emit(svc.models.install(args.group, _show_progress) if not args.dry_run else {"group": args.group, "components": svc.models.kit.status(args.group)}, args.as_json)
        elif args.models_cmd == "register":
            _emit(svc.models.register_local_weight(args.path, subdir=args.subdir, mode=args.mode), args.as_json)
        return 0
    if args.cmd == "styles":
        if args.styles_cmd == "categories":
            _emit(svc.styles.categories(), args.as_json)
        elif args.styles_cmd == "search":
            _emit(svc.styles.search(args.query, category=args.category, limit=args.limit), args.as_json)
        elif args.styles_cmd == "show":
            st = svc.styles.get(args.style_id)
            if not st:
                print(f"Style not found: {args.style_id}", file=sys.stderr)
                return 2
            _emit(st, args.as_json)
        return 0
    if args.cmd == "loras":
        if args.loras_cmd == "list":
            from .lora_lab import scan_local_loras
            scan_local_loras(svc.models, svc.store)
            _emit(svc.store.list_loras(family=args.family, category=args.category), args.as_json)
        elif args.loras_cmd == "import":
            _emit(svc.import_local_lora(args.path, category=args.category, trigger_word=args.trigger, recommended_strength=args.strength, nsfw=args.nsfw), args.as_json)
        elif args.loras_cmd == "export-trainer":
            _emit(svc.export_training_kit(name=args.name, target_family=args.family, trigger_word=args.trigger, dataset_images=args.images, output_dir=args.out, resolution=args.resolution, steps=args.steps), args.as_json)
        elif args.loras_cmd == "candidates":
            _emit(svc.list_candidate_loras(), args.as_json)
        elif args.loras_cmd == "promote":
            if args.ids.strip().lower() == "all":
                ids = [c["id"] for c in svc.list_candidate_loras()]
            else:
                ids = [x.strip() for x in args.ids.split(",") if x.strip()]
            _emit(svc.promote_candidate_loras(ids, download_missing=not args.no_download), args.as_json)
        elif args.loras_cmd == "registry":
            _emit(svc.fetch_lora_registry(registry_url=args.url, refresh=args.refresh), args.as_json)
        elif args.loras_cmd == "resolve-url":
            _emit(svc.resolve_lora_url(args.url), args.as_json)
        elif args.loras_cmd == "install-url":
            _emit(
                svc.install_lora_from_url(
                    args.url,
                    file=args.file,
                    display_name=args.name,
                    family=args.family,
                    base_variant=args.variant,
                    category=args.category,
                    trigger_word=args.trigger,
                    recommended_strength=args.strength,
                    nsfw=args.nsfw,
                    favorite=args.favorite,
                ),
                args.as_json,
            )
        elif args.loras_cmd == "install-registry":
            _emit(svc.install_lora_from_registry(args.registry_id, registry_url=args.url, favorite=args.favorite), args.as_json)
        elif args.loras_cmd == "favorite":
            _emit(svc.update_lora_meta(args.lora_id, favorite=not args.off), args.as_json)
        elif args.loras_cmd == "uninstall":
            _emit(svc.uninstall_lora(args.lora_id, delete_file=args.delete_file), args.as_json)
        elif args.loras_cmd == "quick-test":
            _emit(svc.quick_test_lora(svc._scratch_project_id(), args.lora_id, prompt=args.prompt, seed=args.seed), args.as_json)
        elif args.loras_cmd == "strength-sweep":
            strengths = [float(x.strip()) for x in args.strengths.split(",") if x.strip()] if args.strengths else None
            _emit(svc.run_strength_sweep(args.lora_id, prompt=args.prompt, strengths=strengths, seed=args.seed), args.as_json)
        elif args.loras_cmd == "budget":
            _emit(svc.lora_budget(_parse_lora_flags(args.loras)), args.as_json)
        elif args.loras_cmd == "token":
            if args.token_value is not None:
                _emit(svc.set_civitai_token(args.token_value), args.as_json)
            else:
                _emit(svc.get_civitai_token_status(), args.as_json)
        return 0
    if args.cmd == "presets":
        if args.presets_cmd == "list":
            _emit(svc.list_presets(query=args.query, category=args.category, mood=args.mood, engine=args.engine, limit=args.limit), args.as_json)
        elif args.presets_cmd == "resolve":
            _emit(svc.resolve_preset(args.preset_ref), args.as_json)
        return 0
    if args.cmd == "blocks":
        if args.blocks_cmd == "list":
            _emit(svc.list_visual_blocks(), args.as_json)
        return 0
    if args.cmd == "reverse":
        if args.reverse_cmd == "analyze":
            _emit(svc.reverse_analyze(args.image_path, vlm_profile=args.vlm_profile), args.as_json)
        elif args.reverse_cmd == "compile":
            analysis = svc.reverse_analyze(args.image_path)
            dropped = {x.strip() for x in args.drop.split(",") if x.strip()}
            keep = {k: (k not in dropped) for k in ("palette", "medium", "lighting", "camera", "aspect", "subject")}
            _emit(
                svc.reverse_compile(
                    analysis,
                    keep=keep,
                    strategy=args.strategy,
                    custom_subject=args.subject,
                    custom_subject_zh=args.subject_zh,
                    target_engine=args.engine,
                ),
                args.as_json,
            )
        return 0
    if args.cmd == "compile":
        recipe = _args_to_recipe(args, args.mode)
        _emit(compile_recipe(recipe, catalog=svc.styles), args.as_json)
        return 0
    if args.cmd in ("gen", "style-transfer", "character-sheet", "edit", "inpaint", "pose", "pixel", "upscale"):
        mode_map = {"gen": "concept", "style-transfer": "style", "character-sheet": "sheet", "edit": "edit", "inpaint": "edit", "pose": "pose", "pixel": "pixel", "upscale": "upscale"}
        mode = mode_map[args.cmd]
        recipe = _args_to_recipe(args, mode)
        if args.cmd == "inpaint" and "pipeline" not in recipe:
            recipe["pipeline"] = "krea2_inpaint"
        pid = args.project
        if not pid:
            existing = svc.store.get_project("cli-default")
            if not existing:
                svc.store.create_project("CLI Default", svc.projects_root / "cli-default", active_mode=mode, project_id="cli-default")
            pid = "cli-default"
        art = svc.run_recipe(pid, recipe, output_path=args.output)
        _emit(art, args.as_json)
        return 0
    if args.cmd == "ui":
        try:
            recipe = _args_to_ui_recipe(args)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        pid = args.project or "cli-default"
        if not svc.store.get_project(pid):
            svc.store.create_project("CLI Default", svc.projects_root / pid, active_mode="ui", project_id=pid)
        art = svc.run_recipe(pid, recipe, output_path=args.output)
        if args.export_dir:
            art = {**art, "export": svc.export_folder(art["id"], args.export_dir)}
        _emit(art, args.as_json)
        return 0
    if args.cmd == "qa":
        res = evaluate_artifact(
            args.image_path,
            mode=args.mode,
            reference_path=args.reference,
            mask_path=args.mask,
            max_colors=args.max_colors,
            pipeline=args.pipeline,
        )
        _emit(res, args.as_json)
        return 0 if res["passed"] else 1
    if args.cmd == "qa-gate":
        if args.qa_gate_cmd == "check-static":
            res = svc.qa_check_static()
            _emit(res, args.as_json)
            return 0 if res.get("passed") else 1
        if args.qa_gate_cmd == "check-reverse":
            res = svc.qa_check_reverse()
            _emit(res, args.as_json)
            return 0 if res.get("passed") else 1
        if args.qa_gate_cmd == "check-presets":
            res = svc.check_presets_gate()
            _emit(res, args.as_json)
            return 0 if res.get("passed") else 1
        if args.qa_gate_cmd == "report":
            from .qa_gate import compute_overall_release_score

            t1 = svc.qa_check_static()
            t2 = svc.qa_check_reverse()
            t3 = svc.check_presets_gate()
            overall = compute_overall_release_score(t1, t2, t3)
            res = {"overall": overall, "tier1_static": t1, "tier2_reverse": t2, "tier3_presets": t3}
            _emit(res, args.as_json)
            return 0 if overall.get("passed") else 1
        raw_r = Path(args.recipe_json).read_text(encoding="utf-8") if Path(args.recipe_json).is_file() else args.recipe_json
        recipe_obj = json.loads(raw_r)
        if args.qa_gate_cmd == "lint":
            _emit(svc.lint_recipe(recipe_obj), args.as_json)
            return 0
        if args.qa_gate_cmd == "apply-fix":
            fix_obj = json.loads(args.fix_json)
            _emit({"recipe": svc.apply_qa_fix(recipe_obj, fix_obj)}, args.as_json)
            return 0
        return 0
    if args.cmd == "bundle":
        if args.bundle_cmd == "create":
            _emit({"bundle": str(svc.models.kit.create_bundle(args.output, args.groups or (), _show_progress))}, args.as_json)
        elif args.bundle_cmd == "verify":
            res = svc.models.kit.inspect_bundle(args.bundle)
            _emit(res, args.as_json)
            return 0 if res["ready"] else 1
        elif args.bundle_cmd == "install":
            svc.models.kit_for_new_files().import_bundle(args.bundle, _show_progress, reference=args.mode == "reference")
            _emit(svc.models.inspect(), args.as_json)
        return 0
    if args.cmd == "serve":
        run_http_server(svc, host=args.host, port=args.port)
        return 0
    if args.cmd == "runtime":
        if args.runtime_cmd == "install":
            _emit(svc.models.install(RUNTIME, _show_progress), args.as_json)
        elif args.runtime_cmd == "verify-nodes":
            res = svc.verify_all_graphs_live()
            _emit(res, args.as_json)
            return 0 if res["ok"] else 1
        elif args.runtime_cmd == "set-remote":
            _emit(svc.set_runtime_endpoint(args.url), args.as_json)
            return 0
        return 0
    if args.cmd == "batch":
        prompts = [l.strip() for l in Path(args.prompts_file).read_text(encoding="utf-8").splitlines() if l.strip()]
        prompts_zh = [l.strip() for l in Path(args.prompts_zh_file).read_text(encoding="utf-8").splitlines() if l.strip()] if args.prompts_zh_file else None
        recipe = _args_to_recipe(args, args.mode)
        pid = args.project or "cli-default"
        if not svc.store.get_project(pid):
            svc.store.create_project("CLI Default", svc.projects_root / pid, active_mode=args.mode, project_id=pid)
        arts = svc.run_batch(pid, recipe, prompts, prompts_zh=prompts_zh)
        _emit({"count": len(arts), "artifacts": arts}, args.as_json)
        return 0
    return 0
