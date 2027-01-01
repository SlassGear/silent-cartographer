"""Comprehensive unit & integration tests for The Silent Cartographer (zero GPU required)."""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import queue
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import yaml
from libkakunouko import KitError
from PIL import Image

from silent_cartographer.comfy_runtime import ComfyUIError
from silent_cartographer.graphs import SUPPORTED_MODES, SUPPORTED_PIPELINES, compile_recipe
from silent_cartographer.lora_lab import (
    audit_lora_safetensors,
    export_lora_training_kit,
    install_lora_from_spec,
    parse_lora_url,
    scan_local_loras,
)
from silent_cartographer.models import ModelStore, inspect_safetensors_header
from silent_cartographer.postprocess import compile_pixel_art, composite_face_roi, mkl_color_match, slice_character_sheet
from silent_cartographer.prompts import StyleCatalog, compile_prompt_spec
from silent_cartographer.qa import evaluate_artifact
from silent_cartographer.worker import Worker, dispatch
from support import IsolatedCase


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


class TestStyleCatalogAndPrompts(IsolatedCase):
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


class TestGraphCompiler(IsolatedCase):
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

    def test_batch_and_face_roi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            base = Image.new("RGB", (256, 256), (40, 40, 40))
            crop = Image.new("RGB", (128, 128), (220, 180, 160))
            comp = composite_face_roi(base, crop, (64, 64, 192, 192))
            self.assertEqual(comp.size, (256, 256))
            self.assertGreater(comp.getpixel((128, 128))[0], 180)
            self.assertLess(comp.getpixel((10, 10))[0], 60)

            svc = self.new_service(data_dir=t / "d", models_dir=t / "m", backend="fixture")
            proj = svc.create_project("Batch Test")
            arts = svc.run_batch(proj["id"], {"mode": "concept", "pipeline": "krea2"}, ["hero one", "hero two"])
            self.assertEqual(len(arts), 2)
            self.assertNotEqual(arts[0]["recipe"]["seed"], arts[1]["recipe"]["seed"])


class TestModelsAndSafetensors(IsolatedCase):
    def store(self, **options) -> ModelStore:
        store = ModelStore(**options)
        self.addCleanup(store.close)
        return store

    def test_every_model_is_pinned_and_described(self) -> None:
        store = self.store()
        described = {c["id"] for c in store.components.values() if c["kind"] == "model"}
        self.assertEqual(described, set(store.info["models"]))
        self.assertEqual(set(store.features) - {"runtime"}, set(store.info["groups"]))
        for component in store.components.values():
            for file in component["files"]:
                self.assertRegex(file["sha256"], r"^[0-9a-f]{64}$")
            for source in component["sources"]:
                if source["type"] == "huggingface":
                    self.assertRegex(source["revision"], r"^[0-9a-f]{40}$")

    def sparse(self, store: ModelStore, model: str, folder: Path) -> Path:
        """A file with the name and size of a model; its content was never checked."""
        component = store.components[model]
        path = folder / component["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as stream:
            stream.truncate(component["files"][0]["size"])
        return path

    def test_folders_of_older_versions_are_read_and_a_new_one_is_not_forced_again(self) -> None:
        old, data = self.home / "Models" / "jibijibi-comfyui", self.home / "data"
        data.mkdir()
        store = self.store(data_dir=data)
        file = self.sparse(store, "k2_pixel32", old)
        self.assertEqual(store.folders(), [self.home / "Models" / "shared", old])
        rows = {m["id"]: m for g in store.inspect()["groups"] for m in g["models"]}
        self.assertEqual((rows["k2_pixel32"]["path"], rows["k2_pixel32"]["present"]), (str(file), True))
        self.assertFalse(rows["k2_pixel64"]["present"])
        self.assertIn(str(old / "loras"), store.comfy_folders()["loras"])
        # The user stops using the old folder; the next start respects that.
        store.kit.set_location("models", self.home / "Models" / "shared", keep=False)
        store.close()
        self.assertEqual(self.store(data_dir=data).folders(), [self.home / "Models" / "shared"])

    def test_a_folder_from_the_environment_receives_new_models(self) -> None:
        data, named = self.home / "data", self.home / "big disk" / "models"
        data.mkdir()
        os.environ["SILENT_CARTOGRAPHER_MODELS_DIR"] = str(named)
        self.assertEqual(self.store(data_dir=data).primary_dir, named)

    def folder_away(self, *, first: bool) -> Path:
        """A folder that another tool gave to kakunouko, on a disk that is not connected now."""
        folder = self.home / "disk" / "models"
        folder.mkdir(parents=True)
        other = self.store()
        self.sparse(other, "k2_pixel32", folder)
        other.kit.set_location("models", folder)
        if not first:
            other.kit.set_location("models", self.home / "Models" / "shared")
        other.close()
        (self.home / "disk").rename(self.home / "unplugged")
        return folder

    def test_a_folder_to_read_leaves_the_one_for_new_models_first(self) -> None:
        away, old, data = self.folder_away(first=True), self.home / "Models" / "jibijibi-comfyui", self.home / "data"
        old.mkdir(parents=True)
        data.mkdir()
        folders = self.store(data_dir=data).inspect()["search_dirs"]
        self.assertEqual(folders[0], str(away))
        self.assertIn(str(old), folders)

    def test_the_own_folder_is_away(self) -> None:
        away, shared = self.folder_away(first=False), self.home / "Models" / "shared"
        before = sorted(shared.rglob("*"))
        lora = _make_dummy_safetensors(self.home / "mine.safetensors", ["lora_unet_single_transformer_blocks.weight"], {})
        service = self.new_service(models_dir=away, backend="fixture")
        groups = {g["id"]: g for g in service.get_state()["models"]["groups"]}
        self.assertEqual({m["state"] for m in groups["pack-pixel-art"]["models"]}, {"offline"})
        for call in (lambda: service.models.install("pack-pixel-art"), lambda: service.models.register_local_weight(lora),
                     lambda: service.models.primary_dir):
            with self.assertRaises(KitError) as caught:
                call()
            self.assertEqual((caught.exception.key, caught.exception.values), ("location.offline", {"folder": str(away)}))
        service.client.is_alive, service._can_start = lambda: False, lambda: True
        with self.assertRaisesRegex(ComfyUIError, "not connected"):
            service._comfy(compile_recipe({"mode": "pixel", "pipeline": "krea2_pixel", "prompt": "x", "pixel_grid": 32}))
        self.assertFalse(away.parent.exists())
        self.assertEqual(sorted(shared.rglob("*")), before)

        (self.home / "unplugged").rename(self.home / "disk")
        self.assertEqual(service.models.primary_dir, away)

    def test_a_folder_from_the_environment_is_not_made_where_its_disk_belongs(self) -> None:
        away, data = self.folder_away(first=True), self.home / "data"
        data.mkdir()
        os.environ["SILENT_CARTOGRAPHER_MODELS_DIR"] = str(away)
        self.assertEqual(self.store(data_dir=data).inspect()["primary_dir"], str(away))
        self.assertFalse(away.exists())

    @unittest.skipIf(os.name == "nt", "holds the lock of kakunouko")
    def test_another_tool_is_moving_models(self) -> None:
        import fcntl

        chosen = self.home / "chosen"
        self.store().kit.set_location("models", self.home / "Models" / "shared")
        with (self.home / "slassgear" / "locks" / "layout.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            service = self.new_service(models_dir=chosen, backend="fixture")
            self.assertTrue(service.get_state()["models"]["groups"])
            with self.assertRaises(KitError) as busy:
                service.models.install("pack-pixel-art")
            self.assertEqual(busy.exception.key, "store.busy")
        self.assertEqual(service.models.primary_dir, chosen)

    def test_a_graph_names_the_groups_it_still_needs(self) -> None:
        store = self.store()
        graph = compile_recipe({"mode": "pixel", "pipeline": "krea2_pixel", "prompt": "x", "pixel_grid": 32})["stages"][0]["graph"]
        self.assertEqual(store.missing_for(graph), ["core-krea2", "pack-pixel-art"])
        self.sparse(store, "k2_pixel32", store.primary_dir)
        self.assertEqual(store.missing_for(graph), ["core-krea2"])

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
            store = self.store(models_dir=t / "models")
            with self.assertRaises(ValueError):
                store.register_local_weight(bad)


class TestWorker(IsolatedCase):
    def start(self, service):
        """The worker with pipes, as the desktop app runs it."""
        read_in, write_in = os.pipe()
        lines: queue.Queue = queue.Queue()
        out = mock.Mock(write=lambda text: lines.put(json.loads(text)))
        requests = os.fdopen(write_in, "w", encoding="utf-8")
        worker, incoming = Worker(service, "", out), os.fdopen(read_in, encoding="utf-8")
        self.addCleanup(incoming.close)
        thread = threading.Thread(target=worker.run, args=(incoming,))
        thread.start()

        def end() -> None:
            if not requests.closed:
                requests.close()
            thread.join(timeout=20)
            self.assertFalse(thread.is_alive())

        self.addCleanup(end)

        def ask(number, op, **params):
            requests.write(json.dumps({"id": number, "method": op, "params": params}) + "\n")
            requests.flush()

        return ask, lambda: lines.get(timeout=20), end

    def test_a_download_reports_can_be_cancelled_and_leaves_the_rest_responsive(self) -> None:
        begun = threading.Event()

        class Slow(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", "50000000")
                self.end_headers()
                try:
                    for _ in range(400):
                        self.wfile.write(bytes(100_000))
                        begun.set()
                        time.sleep(0.05)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()

        ask, answer, _ = self.start(self.new_service(backend="fixture"))
        url = f"http://127.0.0.1:{server.server_port}/style.safetensors"
        ask(1, "kit.call", method="model.fetch", params={"urls": [url], "path": "loras/style.safetensors"})
        self.assertTrue(begun.wait(20))
        ask(2, "styles.search", query="pixel", limit=1)
        seen = []
        while not seen or seen[-1]["id"] != 2:
            seen.append(answer())
        self.assertTrue(seen[-1]["ok"])
        while not any("progress" in m for m in seen):
            seen.append(answer())
        ask(0, "kit.cancel", id=1)
        while "ok" not in (last := answer()) or last["id"] != 1:
            pass
        self.assertEqual(last["problem"], {"key": "cancelled"})

    def test_problems_keep_their_key_and_values(self) -> None:
        ask, answer, end = self.start(self.new_service(backend="fixture"))
        ask(1, "kit.call", method="path", params={"component": "k2_pixel32"})
        problem = answer()["problem"]
        self.assertEqual((problem["key"], problem["values"]), ("component.notReady", {"component": "k2_pixel32", "state": "missing"}))
        end()


class TestPostprocessAndQA(IsolatedCase):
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


class TestServiceWorkerAndCLI(IsolatedCase):
    def test_full_studio_service_pipeline_chaining_and_lora_trainer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            svc = self.new_service(data_dir=t / "data", models_dir=t / "models", backend="fixture")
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
            svc = self.new_service(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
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
            svc = self.new_service(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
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
            svc = self.new_service(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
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
            svc = self.new_service(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
            pid = svc.create_project("Batch")["id"]
            svc.run_batch(pid, {"mode": "concept", "prompt": "", "seed": 42}, ["A mill", "A tower"])
            last = svc.store.get_project(pid)["config"]["last_recipe"]
            self.assertEqual((last["batch_prompts"], last["seed"]), (["A mill", "A tower"], 42))

    def test_mask_loads_only_from_its_own_project(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            svc = self.new_service(data_dir=Path(td) / "data", models_dir=Path(td) / "models", backend="fixture")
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
            svc = self.new_service(data_dir=t / "data", models_dir=t / "models", backend="fixture")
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


class TestLorasOfTheUser(IsolatedCase):
    def setUp(self) -> None:
        super().setUp()
        self.loras = self.home / "models" / "loras"
        self.svc = self.new_service(data_dir=self.home / "data", models_dir=self.home / "models", backend="fixture")

    def lora(self, path: Path, trigger: str, size: int = 0) -> Path:
        _make_dummy_safetensors(path, ["diffusion_model.blocks.0.attn.lora_A.weight"], {"trigger_word": trigger})
        with path.open("ab") as f:
            f.write(b"\0" * size)
        return path

    def install(self, source: Path, **spec) -> dict:
        """`source` stands for what would be downloaded."""
        def fetch(urls, name, sha256="", tokens=None):
            target = self.home / "models" / name
            shutil.copy2(source, target)
            return {"path": str(target), "verified": bool(sha256)}

        with mock.patch.object(self.svc.models.kit, "fetch_model", fetch):
            return install_lora_from_spec({"filename": "knight.safetensors", "download_url": "https://example.com/x", **spec}, self.svc.models, self.svc.store)

    def test_another_lora_of_the_same_name_gets_a_name_of_its_own(self) -> None:
        mine = self.lora(self.loras / "knight.safetensors", "mine")
        content = mine.read_bytes()
        (self.loras / "gone.safetensors").symlink_to(self.home / "unplugged.safetensors")
        for mode in ("reference", "copy"):
            with self.subTest(mode=mode):
                other = self.lora(self.home / mode / "knight.safetensors", f"other {mode}")
                rec = self.svc.import_local_lora(str(other), mode=mode)
                self.assertNotEqual(rec["filename"], "knight.safetensors")
                self.assertEqual((Path(rec["path"]).name, Path(rec["path"]).read_bytes()), (rec["filename"], other.read_bytes()))
                self.assertEqual(self.svc.import_local_lora(str(other), mode=mode)["filename"], rec["filename"])
                dispatch(self.svc, "loras.uninstall", {"lora_id": rec["id"], "delete_file": True})
                self.assertFalse(os.path.lexists(rec["path"]))
                self.assertTrue(other.is_file())
        self.assertEqual(mine.read_bytes(), content)
        late = self.svc.import_local_lora(str(self.lora(self.home / "gone.safetensors", "late")))
        self.assertEqual(late["filename"], "gone-2.safetensors")
        self.assertTrue((self.loras / "gone.safetensors").is_symlink())

    def test_importing_a_moved_lora_again_takes_the_place_of_its_dead_link(self) -> None:
        source = self.lora(self.home / "knight.safetensors", "mine")
        rec = self.svc.import_local_lora(str(source), recommended_strength=0.4)
        (self.home / "moved").mkdir()
        source = source.rename(self.home / "moved" / source.name)
        again = self.svc.import_local_lora(str(source))
        self.assertEqual((again["id"], again["filename"], again["recommended_strength"]), (rec["id"], "knight.safetensors", 0.4))
        self.assertTrue(Path(again["path"]).samefile(source))

    def test_deleting_takes_only_the_file_that_was_installed(self) -> None:
        mine = self.lora(self.loras / "mine.safetensors", "mine")
        found = next(r for r in scan_local_loras(self.svc.models, self.svc.store) if r["filename"] == mine.name)
        installed = self.install(self.lora(self.home / "x.safetensors", "x"))["lora"]
        own, content = Path(installed["path"]), self.lora(self.home / "y.safetensors", "trained further").read_bytes()
        original = own.read_bytes()
        own.write_bytes(content)
        for rec in (found, installed):
            with self.assertRaisesRegex(ValueError, "not deleted"):
                dispatch(self.svc, "loras.uninstall", {"lora_id": rec["id"], "delete_file": True})
            self.assertIsNotNone(self.svc.store.get_lora(rec["id"]))
            self.assertTrue(Path(rec["path"]).is_file())
        with self.assertRaisesRegex(ValueError, "only found the file"):
            dispatch(self.svc, "loras.uninstall", {"lora_id": found["id"], "delete_file": True})
        own.write_bytes(original)
        self.assertTrue(dispatch(self.svc, "loras.uninstall", {"lora_id": installed["id"], "delete_file": True})["deleted_file"])
        self.assertFalse(own.exists())

    def test_installing_never_writes_over_or_takes_over_another_file(self) -> None:
        source = self.lora(self.home / "x.safetensors", "theirs")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        for size in (0, 120_000):  # A small one counted as an unfinished download.
            with self.subTest(size=size):
                mine = self.lora(self.loras / "knight.safetensors", "mine", size)
                content = mine.read_bytes()
                for again in (False, True):
                    res = self.install(source, sha256=digest)
                    self.assertEqual((res["lora"]["filename"], res["lora"]["sha256"]), ("knight-2.safetensors", digest))
                    self.assertEqual(mine.read_bytes(), content)
                Path(res["lora"]["path"]).unlink()
        # Without a published hash the file there is used, but it is not certain that it is that LoRA.
        res = self.install(source)
        self.assertEqual((res["used_source"], res["lora"]["filename"], res["lora"]["sha256"]), ("existing", "knight.safetensors", ""))
        self.assertEqual(mine.read_bytes(), content)

    def test_installing_again_keeps_what_the_user_set(self) -> None:
        source = self.lora(self.home / "knight.safetensors", "published", 120_000)
        spec = {"display_name": "Knight", "category": "character", "recommended_strength": 0.9, "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
        # Found by a scan first: nobody chose its settings yet.
        shutil.copy2(source, self.lora(self.loras / "knight.safetensors", ""))
        scan_local_loras(self.svc.models, self.svc.store)
        rec = self.install(source, **spec)["lora"]
        self.assertEqual((rec["display_name"], rec["category"], rec["recommended_strength"]), ("Knight", "character", 0.9))
        mine = {"display_name": "My knight", "category": "pixel", "trigger_word": "mine", "recommended_strength": 0.4, "tags": ["a"], "nsfw": True, "favorite": True}
        self.svc.update_lora_meta(rec["id"], **mine)
        for again in (lambda: self.install(source, **spec)["lora"], lambda: dispatch(self.svc, "loras.import", {"path": str(source)})["lora"]):
            self.assertEqual({key: value for key, value in again().items() if key in mine}, mine)
        # What is typed now counts.
        rec = dispatch(self.svc, "loras.import", {"path": str(source), "strength": 0.7})["lora"]
        self.assertEqual((rec["recommended_strength"], rec["trigger_word"]), (0.7, "mine"))

    def test_the_training_kit_keeps_what_was_edited(self) -> None:
        picture, out = self.home / "a.png", self.home / "kit"
        picture.write_bytes(b"first")
        kit = lambda: export_lora_training_kit(name="k", target_family="krea2", trigger_word="t", dataset_images=[picture], output_dir=out)
        first = kit()
        self.assertEqual((first["name"], Path(first["config_yaml"]).name), ("k", "k_krea2_lora.yaml"))
        self.assertEqual(yaml.safe_load(Path(first["config_yaml"]).read_text(encoding="utf-8"))["config"]["name"], "k")
        # What a training tool or the file manager leaves there are no other pictures.
        for name in (".aitk_size.json", ".preview.png", "Thumbs.db"):
            (out / "dataset" / name).write_text("{}", encoding="utf-8")
        self.assertEqual(kit()["dataset_dir"], first["dataset_dir"])
        for name in (".aitk_size.json", ".preview.png", "Thumbs.db"):
            (out / "dataset" / name).unlink()
        files = {path: f"edited {path.name}".encode() for path in sorted(out.rglob("*")) if path.is_file()}
        self.assertEqual(len(files), 4)
        for path, content in files.items():
            path.write_bytes(content)
        again = kit()
        self.assertEqual({path: path.read_bytes() for path in files}, files)
        self.assertNotEqual(again["config_yaml"], first["config_yaml"])
        self.assertTrue(Path(again["config_yaml"]).is_file())
        count = len(list(out.rglob("*")))
        kit()
        self.assertEqual(len(list(out.rglob("*"))), count)

        # Training takes every picture in the folder, so old and new ones do not mix. A written caption goes with its picture.
        caption = Path(again["dataset_dir"]) / "001_a.txt"
        caption.write_text("mine", encoding="utf-8")
        other = self.home / "b.png"
        other.write_bytes(b"second")
        third = export_lora_training_kit(name="k", target_family="krea2", trigger_word="t", dataset_images=[other, picture], output_dir=out)
        folder = Path(third["dataset_dir"])
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["001_b.png", "001_b.txt", "002_a.png", "002_a.txt"])
        self.assertEqual((folder / "002_a.txt").read_text(encoding="utf-8"), "mine")
        config = yaml.safe_load(Path(third["config_yaml"]).read_text(encoding="utf-8"))
        self.assertEqual(config["config"]["process"][0]["datasets"][0]["folder_path"], str(folder))


class TestUniversalLoraEcosystem(IsolatedCase):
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
        import socketserver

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
                svc = self.new_service(data_dir=t / "data", models_dir=t / "models", backend="fixture")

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
