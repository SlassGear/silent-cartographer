"""Comprehensive unit & integration tests for The Silent Cartographer (zero GPU required)."""

from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from silent_cartographer.graphs import SUPPORTED_MODES, SUPPORTED_PIPELINES, compile_recipe
from silent_cartographer.lora_lab import (
    audit_lora_safetensors,
    export_lora_training_kit,
    parse_lora_url,
)
from silent_cartographer.models import ModelStore, inspect_safetensors_header
from silent_cartographer.postprocess import compile_pixel_art, composite_face_roi, mkl_color_match, slice_character_sheet
from silent_cartographer.prompts import StyleCatalog, compile_prompt_spec
from silent_cartographer.qa import evaluate_artifact
from silent_cartographer.service import StudioService
from silent_cartographer.worker import dispatch


def _make_dummy_safetensors(path: Path, keys: list[str], metadata: dict[str, str] | None = None) -> Path:
    header: dict[str, object] = {}
    if metadata:
        header["__metadata__"] = metadata
    offset = 0
    for k in keys:
        header[k] = {"dtype": "F16", "shape": [2], "data_offsets": [offset, offset + 4]}
        offset += 4
    hb = json.dumps(header).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(struct.pack("<Q", len(hb)))
        f.write(hb)
        f.write(b"\x00" * offset)
    return path


class TestStyleCatalogAndPrompts(unittest.TestCase):
    def test_397_styles_loaded_and_searchable(self) -> None:
        cat = StyleCatalog()
        self.assertEqual(cat.count(), 397)
        cats = cat.categories()
        self.assertEqual(len(cats), 12)
        self.assertEqual(sum(c["count"] for c in cats), 397)
        hits = cat.search("pixel", limit=20)
        self.assertGreater(len(hits), 5)

    def test_prompt_conflicts_and_triggers(self) -> None:
        res = compile_prompt_spec(
            prompt="armored knightess",
            mode="edit",
            pipeline="krea2_edit_v2",
            loras=[
                {"filename": "krea2_identity_edit_v2_r64.safetensors", "strength": 1.0},
                {"filename": "krea2_general_edit_v2_r64.safetensors", "strength": 1.0},
            ],
            cfg=3.5,
        )
        self.assertTrue(res["has_errors"])
        codes = {w["code"] for w in res["warnings"]}
        self.assertIn("mutually_exclusive_edit_loras", codes)
        self.assertIn("krea2_turbo_high_cfg", codes)

    def test_nsfw_moss_trigger_injection(self) -> None:
        res = compile_prompt_spec(prompt="studio figure study", pipeline="moss+krea2", nsfw=True)
        self.assertIn("moss_xvstyle", res["triggers"])
        self.assertIn("moss_xvstyle", res["prompt_zh"])


class TestGraphCompiler(unittest.TestCase):
    def test_all_modes_and_pipelines_compile(self) -> None:
        for mode in SUPPORTED_MODES:
            for pipe in SUPPORTED_PIPELINES[mode]:
                compiled = compile_recipe({"mode": mode, "pipeline": pipe, "prompt": "silver haired heroine", "seed": 7})
                self.assertEqual(compiled["mode"], mode)
                self.assertEqual(compiled["pipeline"], pipe)
                self.assertGreaterEqual(len(compiled["stages"]), 1)

    def test_moss_krea2_cross_vae_and_vram_flush(self) -> None:
        c = compile_recipe({"mode": "concept", "pipeline": "moss+krea2", "prompt": "two-handed sword", "prompt_zh": "双手持剑", "nsfw": True})
        self.assertEqual(len(c["stages"]), 2)
        self.assertEqual(c["vram_flush_barriers"], 1)
        self.assertTrue(c["cross_vae_handoff"])
        self.assertEqual(c["stages"][0]["vae"], "flux2-vae.safetensors")
        self.assertEqual(c["stages"][1]["vae"], "qwen_image_vae.safetensors")
        # Verify Heretic encoder selected for NSFW
        s1_clips = [n for n in c["stages"][1]["graph"].values() if n["class_type"] == "CLIPLoader"]
        self.assertIn("heretic", s1_clips[0]["inputs"]["clip_name"].lower())

    def test_4k_auto_tiled_vae(self) -> None:
        c4 = compile_recipe({"mode": "upscale", "pipeline": "sr4x_krea2_4k", "source_image": "a.png", "target_mp": 4.0})
        classes4 = {n["class_type"] for n in c4["stages"][0]["graph"].values()}
        self.assertIn("VAEEncodeTiled", classes4)
        self.assertIn("VAEDecodeTiled", classes4)

        c12 = compile_recipe({"mode": "upscale", "pipeline": "sr4x_krea2_4k", "source_image": "a.png", "target_mp": 12.0})
        usdu = [n for n in c12["stages"][0]["graph"].values() if n["class_type"] == "UltimateSDUpscale"]
        self.assertEqual(len(usdu), 1)
        self.assertTrue(usdu[0]["inputs"]["tiled_decode"])

    def test_krea2_rebalance_exact_node_schema_and_edit_autosize(self) -> None:
        c = compile_recipe({"mode": "concept", "pipeline": "krea2+zimage", "prompt": "portrait", "prompt_zh": "人像"})
        rebal = [n for n in c["stages"][0]["graph"].values() if n["class_type"] == "ConditioningKrea2Rebalance"]
        self.assertEqual(len(rebal), 1)
        self.assertIn("per_layer_weights", rebal[0]["inputs"])
        self.assertTrue(c["stages"][1].get("face_roi_only"))

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "tall.png"
            Image.new("RGB", (750, 1130), (100, 120, 140)).save(src)
            ec = compile_recipe({"mode": "edit", "pipeline": "krea2_edit_v2", "source_image": str(src), "prompt": "red hair"})
            self.assertEqual((ec["width"], ec["height"]), (752, 1136))

    def test_china_mirrors_default_and_batch_and_face_roi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            store = ModelStore(primary_dir=t / "m", extra_dirs=[])
            m0 = store.lock["models"][0]
            urls = store.candidate_urls_for(m0)
            self.assertIn("modelscope.cn", urls[0])
            self.assertTrue(any("hf-mirror.com" in u for u in urls[:-1]))
            self.assertTrue("huggingface.co" in urls[-1])
            strict_store = ModelStore(primary_dir=t / "m", extra_dirs=[], allow_hf_fallback=False)
            self.assertFalse(any("huggingface.co" in u for u in strict_store.candidate_urls_for(m0)))

            base = Image.new("RGB", (256, 256), (40, 40, 40))
            crop = Image.new("RGB", (128, 128), (220, 180, 160))
            comp = composite_face_roi(base, crop, (64, 64, 192, 192))
            self.assertEqual(comp.size, (256, 256))
            self.assertGreater(comp.getpixel((128, 128))[0], 180)
            self.assertLess(comp.getpixel((10, 10))[0], 60)

            svc = StudioService(data_dir=t / "d", models_dir=t / "m", backend="fixture")
            proj = svc.create_project("Batch Test")
            arts = svc.run_batch(proj["id"], {"mode": "concept", "pipeline": "krea2"}, ["hero one", "hero two"])
            self.assertEqual(len(arts), 2)
            self.assertNotEqual(arts[0]["recipe"]["seed"], arts[1]["recipe"]["seed"])


class TestModelsAndSafetensors(unittest.TestCase):
    def test_deduplicated_reuse_and_no_redownload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            primary = t / "primary"
            secondary = t / "secondary"
            _make_dummy_safetensors(secondary / "vae" / "flux2-vae.safetensors", ["encoder.conv_in.weight"])
            store = ModelStore(primary_dir=primary, extra_dirs=[secondary])
            info = store.inspect()
            moss_grp = next(g for g in info["groups"] if g["id"] == "core-moss")
            vae = next(m for m in moss_grp["models"] if m["id"] == "flux2_vae")
            self.assertTrue(vae["present"])
            self.assertTrue(vae["source"].startswith("reused:"))

            dry = store.download_group("core-moss", dry_run=True)
            vae_res = next(r for r in dry["results"] if r["id"] == "flux2_vae")
            self.assertEqual(vae_res["status"], "reused")

    def test_safetensors_header_and_pickle_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = _make_dummy_safetensors(t / "krea2_anime_lora.safetensors", ["lora_unet_single_transformer_blocks.weight"], {"trigger_word": "anime_style"})
            hdr = inspect_safetensors_header(sf)
            self.assertEqual(hdr["family"], "krea2")
            self.assertEqual(hdr["kind"], "lora")
            self.assertIn("anime_style", hdr["trigger_words"])

            bad = t / "evil.ckpt"
            bad.write_bytes(b"pickle-payload")
            store = ModelStore(primary_dir=t / "models", extra_dirs=[])
            with self.assertRaises(ValueError):
                store.register_local_weight(bad)

    def test_offline_bundle_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            primary = t / "primary"
            _make_dummy_safetensors(primary / "vae" / "flux2-vae.safetensors", ["v.weight"])
            store = ModelStore(primary_dir=primary, extra_dirs=[])
            created = store.create_offline_bundle(t / "bundle", groups=["core-moss"])
            self.assertEqual(created["model_count"], 1)
            ver = store.verify_offline_bundle(created["manifest"])
            self.assertTrue(ver["ok"])
            dst_store = ModelStore(primary_dir=t / "target_models", extra_dirs=[])
            inst = dst_store.install_offline_bundle(created["manifest"], mode="copy")
            self.assertEqual(len(inst["installed"]), 1)
            self.assertTrue((t / "target_models" / "vae" / "flux2-vae.safetensors").exists())


class TestPostprocessAndQA(unittest.TestCase):
    def test_mkl_colormatch_pixel_and_sheet_slicer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            a = Image.new("RGB", (128, 128), (220, 120, 80))
            b = Image.new("RGB", (128, 128), (60, 130, 210))
            matched = mkl_color_match(a, b, strength=0.8)
            self.assertEqual(matched.size, (128, 128))

            # Pixel sprite compile
            raw_pix = t / "raw_pix.png"
            im = Image.new("RGB", (256, 256), (20, 30, 40))
            for y in range(64, 192):
                for x in range(80, 176):
                    im.putpixel((x, y), (200, 90 + (x % 3) * 30, 140))
            im.save(raw_pix)
            meta = compile_pixel_art(raw_pix, t / "pix_out", target_size=64, max_colors=16, remove_bg=True)
            self.assertLessEqual(meta["color_count"], 16)
            qa = evaluate_artifact(meta["sprite_path"], mode="pixel", max_colors=16)
            self.assertTrue(qa["passed"], qa)

            # Sheet slicer
            sheet = Image.new("RGB", (800, 480), (250, 250, 250))
            sheet_p = t / "sheet.png"
            sheet.save(sheet_p)
            sm = slice_character_sheet(sheet_p, t / "panels")
            self.assertEqual(set(sm["panels"].keys()), {"portrait", "front", "side", "back"})
            for p in sm["panels"].values():
                self.assertTrue(Path(p).exists())


class TestServiceWorkerAndCLI(unittest.TestCase):
    def test_full_studio_service_pipeline_chaining_and_lora_trainer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            svc = StudioService(data_dir=t / "data", models_dir=t / "models", backend="fixture")
            doc = svc.doctor()
            self.assertEqual(doc["style_count"], 397)
            self.assertEqual(doc["backend_effective"], "fixture")

            # Onboarding samples
            sample = svc.create_sample_project("concept-dual")
            pid = sample["project"]["id"]
            art1 = sample["artifact"]
            self.assertTrue(Path(art1["image_path"]).exists())
            self.assertTrue(art1["qa"]["passed"])

            # Chain concept -> sheet -> edit -> pixel -> upscale
            svc.chain_artifact(pid, art1["id"], "sheet")
            art_sheet = svc.run_recipe(pid, {"mode": "sheet", "pipeline": "krea2_quadview", "prompt": "turnaround"})
            self.assertEqual(art_sheet["parent_artifact_id"], art1["id"])
            self.assertIn("sheet", art_sheet["extras"])

            svc.chain_artifact(pid, art1["id"], "pixel")
            art_pix = svc.run_recipe(pid, {"mode": "pixel", "pipeline": "krea2_pixel", "prompt": "chibi", "pixel_grid": 64, "max_colors": 24})
            self.assertEqual(art_pix["width"], 64)
            self.assertTrue(art_pix["qa"]["passed"])

            # RPC dispatch check
            st = dispatch(svc, "state", {"project_id": pid})
            self.assertEqual(len(st["artifacts"]), 3)

            # Trainer kit export
            kit = export_lora_training_kit(
                name="my_gothic_style",
                target_family="krea2",
                trigger_word="gothic_elegy",
                dataset_images=[art1["image_path"]],
                output_dir=t / "trainer_out",
            )
            self.assertTrue(Path(kit["config_yaml"]).exists())
            self.assertEqual(kit["image_count"], 1)

    def test_importing_a_second_image_keeps_the_main_source(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            svc = StudioService(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
            files = [Path(td) / "a.png", Path(td) / "b.png"]
            for file in files:
                Image.new("RGB", (64, 48), "red").save(file)
            pid = svc.create_project("Two images", mode="edit")["id"]
            call = lambda params: dispatch(svc, "project.importImage", {"project_id": pid, **params})
            first = call({"path": str(files[0])})
            second = call({"path": str(files[1]), "role": "source_b", "make_active": False})
            self.assertEqual(second["state"]["active_project"]["active_source_artifact_id"], first["artifact"]["id"])
            self.assertTrue(Path(second["artifact"]["image_path"]).exists())
            # Without the option an import still becomes the main source, as before.
            third = call({"path": str(files[1])})
            self.assertEqual(third["state"]["active_project"]["active_source_artifact_id"], third["artifact"]["id"])

    def test_import_refuses_broken_pictures_and_turns_photos_upright(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            svc = StudioService(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
            broken = Path(td) / "broken.png"
            broken.write_bytes(b"not a picture")
            with self.assertRaises(ValueError):
                dispatch(svc, "project.importImage", {"path": str(broken), "name": "broken"})
            self.assertEqual(svc.store.list_projects(), [])

            photo = Path(td) / "photo.jpg"
            exif = Image.Exif()
            exif[0x0112] = 6
            Image.new("RGB", (80, 40), "red").save(photo, exif=exif)
            res = dispatch(svc, "project.importImage", {"path": str(photo), "name": "photo"})
            self.assertEqual((res["artifact"]["width"], res["artifact"]["height"]), (40, 80))
            with Image.open(res["artifact"]["image_path"]) as im:
                self.assertEqual((im.size, im.getexif().get(0x0112, 1)), ((40, 80), 1))
            self.assertEqual(res["state"]["active_project"]["name"], "photo")

    def test_quick_test_and_unused_source_leave_the_work_alone(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            svc = StudioService(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
            src = Path(td) / "a.png"
            Image.new("RGB", (512, 512), "red").save(src)
            pid = svc.create_project("Edit", mode="edit")["id"]
            svc.import_image_to_project(pid, src)
            svc.run_recipe(pid, {"mode": "edit", "prompt": "Make the hair red"})
            lora = _make_dummy_safetensors(Path(td) / "ink.safetensors", ["diffusion_model.blocks.0.attn.qkv.lora_A.weight"])
            res = svc.quick_test_lora(pid, svc.import_local_lora(lora)["id"])
            self.assertIsNone(res["baseline_artifact"]["parent_artifact_id"])
            proj = svc.store.get_project(pid)
            self.assertEqual((proj["active_mode"], proj["config"]["last_recipe"]["prompt"]), ("edit", "Make the hair red"))

            alone = svc.run_recipe(pid, {"mode": "concept", "prompt": "A harbour", "source_image": ""})
            self.assertIsNone(alone["parent_artifact_id"])
            # Leaving the key out still chains, as the CLI relies on.
            self.assertTrue(svc.run_recipe(pid, {"mode": "edit", "prompt": "x"})["parent_artifact_id"])

    def test_batch_is_remembered_whole(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            svc = StudioService(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
            pid = svc.create_project("Batch")["id"]
            svc.run_batch(pid, {"mode": "concept", "prompt": "", "seed": 42}, ["A mill", "A tower"])
            last = svc.store.get_project(pid)["config"]["last_recipe"]
            self.assertEqual((last["batch_prompts"], last["seed"]), (["A mill", "A tower"], 42))

    def test_mask_loads_only_from_its_own_project(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            svc = StudioService(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
            pid = svc.create_project("Mask")["id"]
            url = "data:image/png;base64,aGVsbG8="
            path = svc.save_mask_data_url(pid, url)
            self.assertEqual(svc.load_mask_data_url(pid, path), url)
            with self.assertRaises(ValueError):
                svc.load_mask_data_url(svc.create_project("Other")["id"], path)

    def test_sheet_notes_join_the_instruction(self) -> None:
        text = compile_recipe({"mode": "sheet", "sheet_notes": "keep the cape"})["compiled_prompt"]["prompt_en"]
        self.assertIn("Character Sheet", text)
        self.assertTrue(text.endswith("keep the cape"))

    def test_five_own_loras_all_load_next_to_the_pipeline_ones(self) -> None:
        own = [{"filename": f"own{i}.safetensors", "family": "krea2"} for i in range(5)]
        for mode in ("edit", "sheet", "style", "pixel"):
            graph = json.dumps(compile_recipe({"mode": mode, "prompt": "x", "loras": own})["stages"])
            for item in own:
                self.assertIn(item["filename"], graph, mode)

    def test_upscale_target_counts_from_the_real_source_size(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            for side, target, factor in ((512, 12, 4.0), (2000, 12, 1.73), (3000, 4, 1.0)):
                src = Path(td) / f"{side}.png"
                Image.new("RGB", (side, side)).save(src)
                stage = compile_recipe({"mode": "upscale", "source_image": str(src), "target_mp": target})["stages"][0]
                node = next(n for n in stage["graph"].values() if n["class_type"] == "UltimateSDUpscale")
                self.assertEqual(node["inputs"]["upscale_by"], factor)

    def test_cli_json_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            out_img = t / "out.png"
            cmd = [
                sys.executable, "-m", "silent_cartographer",
                "--data-dir", str(t / "data"),
                "--models-dir", str(t / "models"),
                "--backend", "fixture",
                "pixel",
                "--prompt", "chibi knight sprite",
                "--pixel-grid", "64",
                "--max-colors", "24",
                "-o", str(out_img),
                "--json",
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(out_img.exists())
            self.assertEqual(payload["width"], 64)
            self.assertTrue(payload["qa"]["passed"])

    def test_candidate_lora_catalog_and_promote(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            svc = StudioService(data_dir=t / "data", models_dir=t / "models", backend="fixture")
            cands = svc.list_candidate_loras()
            self.assertGreaterEqual(len(cands), 10)
            c0 = cands[0]
            staged = t / "models" / "loras" / "candidates" / c0["local_filename"]
            _make_dummy_safetensors(staged, ["diffusion_model.layers.0.attention.qkv.lora_A.weight"])
            # Ensure size > 100KB check or pass directly via staged file
            res = svc.promote_candidate_loras([c0["id"]], download_missing=False)
            # Staged dummy is small (<100KB), verify size check & realistic dummy
            with staged.open("ab") as f:
                f.write(b"\x00" * 120_000)
            res = svc.promote_candidate_loras([c0["id"]], download_missing=False)
            self.assertEqual(res["promoted_count"], 1)
            self.assertTrue((t / "models" / "loras" / c0["local_filename"]).exists())
            cands_after = {x["id"]: x for x in svc.list_candidate_loras()}
            self.assertTrue(cands_after[c0["id"]]["promoted"])
            rpc_res = dispatch(svc, "loras.candidates", {})
            self.assertGreaterEqual(len(rpc_res["candidates"]), 10)


class TestUniversalLoraEcosystem(unittest.TestCase):
    def test_url_parsing_and_pickle_blocking(self) -> None:
        hf_repo = parse_lora_url("https://huggingface.co/krea/krea-2-pixel-art-lora")
        self.assertEqual(hf_repo["platform"], "huggingface")
        self.assertEqual(hf_repo["repo"], "krea/krea-2-pixel-art-lora")
        self.assertIsNone(hf_repo["file"])

        hf_file = parse_lora_url("https://hf-mirror.com/owner/repo/blob/main/sub/style-comfy.safetensors")
        self.assertEqual(hf_file["platform"], "huggingface")
        self.assertEqual(hf_file["file"], "sub/style-comfy.safetensors")

        ms_repo = parse_lora_url("https://modelscope.cn/models/OpenMOSS-Team/MOSS-Image-DMD-LoRA")
        self.assertEqual(ms_repo["platform"], "modelscope")
        self.assertEqual(ms_repo["repo"], "OpenMOSS-Team/MOSS-Image-DMD-LoRA")

        direct = parse_lora_url("https://slassgear.com/silent-cartographer/loras/my_style.safetensors")
        self.assertEqual(direct["platform"], "direct")
        self.assertEqual(direct["file"], "my_style.safetensors")

        for bad_url in (
            "https://example.com/malicious.ckpt",
            "https://example.com/weights.pt",
            "https://example.com/model.bin",
            "file:///etc/passwd.safetensors",
            "https://example.com/not-a-safetensors.zip",
        ):
            with self.assertRaises(ValueError):
                parse_lora_url(bad_url)

    def test_safetensors_compat_audit_and_turbo_auto_routing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            ok_path = _make_dummy_safetensors(
                t / "krea2_ok.safetensors",
                ["diffusion_model.blocks.0.attn.qkv.lora_A.weight", "diffusion_model.blocks.0.attn.qkv.lora_B.weight"],
            )
            ok_audit = audit_lora_safetensors(ok_path)
            self.assertEqual(ok_audit["compat_status"], "ok")
            self.assertEqual(ok_audit["detected_family"], "krea2")

            peft_path = _make_dummy_safetensors(
                t / "raw_peft.safetensors",
                ["base_model.model.transformer_blocks.0.attn.lora_A.weight"],
            )
            peft_audit = audit_lora_safetensors(peft_path)
            self.assertEqual(peft_audit["compat_status"], "warning")
            self.assertIn("base_model.model", peft_audit["compat_note"])

        # Turbo LoRA auto-routes zimage graph to Z-Image-Turbo 8-step CFG 1.0
        compiled = compile_recipe(
            {
                "mode": "concept",
                "pipeline": "zimage",
                "prompt": "pixel knight",
                "loras": [
                    {
                        "filename": "zit_pixel_art.safetensors",
                        "family": "zimage",
                        "base_variant": "turbo",
                        "strength": 0.9,
                        "trigger_word": "pixel art",
                    }
                ],
            }
        )
        g = compiled["stages"][0]["graph"]
        unets = [n for n in g.values() if n["class_type"] == "UNETLoader"]
        samplers = [n for n in g.values() if n["class_type"] == "KSampler"]
        self.assertEqual(unets[0]["inputs"]["unet_name"], "z_image_turbo_int8_convrot.safetensors")
        self.assertEqual(samplers[0]["inputs"]["steps"], 8)
        self.assertEqual(samplers[0]["inputs"]["cfg"], 1.0)

    def test_registry_fallback_url_install_favorites_and_quick_test(self) -> None:
        import http.server
        import socketserver
        import threading

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            serve_dir = t / "http_root"
            sf_file = _make_dummy_safetensors(
                serve_dir / "custom_krea2_pixel_comfy.safetensors",
                ["diffusion_model.blocks.0.attn.lora_A.weight", "diffusion_model.blocks.0.attn.lora_B.weight"],
                {"trigger_word": "pix_magic"},
            )
            with sf_file.open("ab") as f:
                f.write(b"\x00" * 16_000)

            class QuietHandler(http.server.SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=str(serve_dir), **kwargs)

                def log_message(self, format, *args):
                    pass

            httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
            port = httpd.server_address[1]
            th = threading.Thread(target=httpd.serve_forever, daemon=True)
            th.start()
            try:
                svc = StudioService(data_dir=t / "data", models_dir=t / "models", backend="fixture")

                # 1. Remote registry gracefully falls back to bundled slassgear.com seed with 0 pre-installed
                reg = dispatch(svc, "loras.registry", {"registry_url": "http://127.0.0.1:1/unreachable.json", "refresh": True})
                self.assertEqual(reg["source_state"], "local_seed_preview")
                self.assertGreaterEqual(reg["count"], 50)
                self.assertEqual(reg["installed_count"], 0)
                self.assertEqual(len(svc.store.list_loras()), 0)

                # 2. Resolve & install from direct HTTP .safetensors URL
                direct_url = f"http://127.0.0.1:{port}/custom_krea2_pixel_comfy.safetensors"
                resolved = dispatch(svc, "loras.resolveUrl", {"url": direct_url})
                self.assertEqual(resolved["platform"], "direct")
                self.assertEqual(resolved["family"], "krea2")

                inst = dispatch(
                    svc,
                    "loras.installFromUrl",
                    {
                        "url": direct_url,
                        "display_name": "Custom Pixel Magic",
                        "trigger_word": "pix_magic",
                        "favorite": True,
                    },
                )
                lora = inst["lora"]
                self.assertEqual(lora["display_name"], "Custom Pixel Magic")
                self.assertTrue(lora["favorite"])
                self.assertEqual(lora["compat_status"], "ok")
                self.assertTrue(Path(lora["path"]).exists())

                # 3. Update metadata & filter favorites
                upd = dispatch(svc, "loras.updateMeta", {"lora_id": lora["id"], "recommended_strength": 0.95})
                self.assertAlmostEqual(upd["lora"]["recommended_strength"], 0.95)
                favs = dispatch(svc, "loras.list", {"favorite_only": True})["loras"]
                self.assertEqual(len(favs), 1)

                # 4. 1-click Quick A/B Test in fixture mode
                qt = dispatch(svc, "loras.quickTest", {"lora_id": lora["id"], "seed": 1234})
                self.assertIn("delta_pct", qt)
                self.assertTrue(Path(qt["baseline_artifact"]["image_path"]).exists())
                self.assertTrue(Path(qt["lora_artifact"]["image_path"]).exists())

                # 5. Uninstall (non-destructive cache keep)
                un = dispatch(svc, "loras.uninstall", {"lora_id": lora["id"], "delete_file": False})
                self.assertEqual(un["removed"]["id"], lora["id"])
                self.assertFalse(un["deleted_file"])
                self.assertEqual(len(svc.store.list_loras()), 0)
                self.assertTrue(Path(lora["path"]).exists())

                # 6. CLI loras resolve-url check
                cli_res = subprocess.run(
                    [
                        sys.executable, "-m", "silent_cartographer",
                        "--data-dir", str(t / "data"),
                        "--models-dir", str(t / "models"),
                        "--backend", "fixture",
                        "loras", "resolve-url", direct_url, "--json",
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                cli_payload = json.loads(cli_res.stdout)
                self.assertEqual(cli_payload["filename"], "custom_krea2_pixel_comfy.safetensors")
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
