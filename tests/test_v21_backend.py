"""Comprehensive V2.1 backend unit test suite (isolated from user's real HOME/SLASSGEAR_HOME)."""

from __future__ import annotations

import io
import json
import os
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import IsolatedCase  # noqa: E402

from silent_cartographer import comfy_runtime, graphs, lora_lab, prompts, qa_gate, style_reverse, worker
from silent_cartographer.comfy_runtime import JobCancelledError, _ComfyWSListener
from silent_cartographer.store import StudioStore


def _make_sample_png(path: Path, size: tuple[int, int] = (256, 256), color: tuple[int, int, int] = (64, 128, 192)) -> Path:
    im = Image.new("RGB", size, color)
    im.save(path, format="PNG")
    return path


def _ws_text_frame(text: str) -> bytes:
    payload = text.encode("utf-8")
    n = len(payload)
    if n < 126:
        header = bytes([0x81, n])
    elif n < 65536:
        header = struct.pack("!BBH", 0x81, 126, n)
    else:
        header = struct.pack("!BBQ", 0x81, 127, n)
    return header + payload


class TestGraphsV21(IsolatedCase):
    def test_anima_t2i_precision_and_turbo_invariants(self) -> None:
        # Precision mode: CLIPLoader(stable_diffusion), 16px clamping in [512, 1536], er_sde/simple CFG<=5, qwen_image_vae
        compiled = graphs.compile_recipe(
            {
                "mode": "concept",
                "pipeline": "anima",
                "prompt": "1girl, silver_hair, snowy cliff",
                "width": 300,
                "height": 2000,
                "cfg": 8.0,
                "seed": 77,
            }
        )
        self.assertEqual(compiled["width"], 512)
        self.assertEqual(compiled["height"], 1536)
        stage = compiled["stages"][0]
        self.assertEqual(stage["vae"], "qwen_image_vae.safetensors")
        nodes = stage["graph"].values()

        clip_nodes = [n for n in nodes if n["class_type"] == "CLIPLoader"]
        self.assertEqual(len(clip_nodes), 1)
        self.assertEqual(clip_nodes[0]["inputs"]["type"], "stable_diffusion")
        self.assertEqual(clip_nodes[0]["inputs"]["clip_name"], "qwen_3_06b_base.safetensors")

        vae_nodes = [n for n in nodes if n["class_type"] == "VAELoader"]
        self.assertEqual(len(vae_nodes), 1)
        self.assertEqual(vae_nodes[0]["inputs"]["vae_name"], "qwen_image_vae.safetensors")

        ks_nodes = [n for n in nodes if n["class_type"] == "KSampler"]
        self.assertEqual(len(ks_nodes), 1)
        self.assertEqual(ks_nodes[0]["inputs"]["sampler_name"], "er_sde")
        self.assertEqual(ks_nodes[0]["inputs"]["scheduler"], "simple")
        self.assertLessEqual(ks_nodes[0]["inputs"]["cfg"], 5.0)

        # Turbo mode: euler/simple CFG=1.0, and NO duplicate turbo LoRA when already provided
        turbo = graphs.compile_recipe(
            {
                "mode": "concept",
                "pipeline": "anima",
                "prompt": "1girl, cel shading",
                "width": 1001,
                "height": 1003,
                "fast_8step": True,
                "loras": [
                    {
                        "filename": "anima-turbo-lora-v0.2.safetensors",
                        "family": "anima",
                        "strength": 1.0,
                    },
                    {
                        "filename": "anima_style_a.safetensors",
                        "family": "anima",
                        "strength": 0.75,
                        "trigger_word": "cel_clean",
                    },
                ],
            }
        )
        self.assertEqual(turbo["width"] % 16, 0)
        self.assertEqual(turbo["height"] % 16, 0)
        t_nodes = list(turbo["stages"][0]["graph"].values())
        t_ks = next(n for n in t_nodes if n["class_type"] == "KSampler")
        self.assertEqual(t_ks["inputs"]["sampler_name"], "euler")
        self.assertEqual(t_ks["inputs"]["scheduler"], "simple")
        self.assertEqual(t_ks["inputs"]["cfg"], 1.0)
        self.assertIn(t_ks["inputs"]["steps"], (8, 10))

        lora_nodes = [n for n in t_nodes if n["class_type"] == "LoraLoaderModelOnly"]
        turbo_lora_count = sum(
            1 for n in lora_nodes if "anima-turbo-lora" in str(n["inputs"].get("lora_name", "")).lower()
        )
        self.assertEqual(turbo_lora_count, 1, f"Expected exactly 1 turbo LoRA, got {lora_nodes}")

    def test_anima_pose_and_inpaint_invariants(self) -> None:
        pose = graphs.compile_recipe(
            {
                "mode": "pose",
                "pipeline": "anima_pose",
                "prompt": "1girl, jumping",
                "source_image": "pose.png",
                "width": 832,
                "height": 1248,
            }
        )
        p_nodes = list(pose["stages"][0]["graph"].values())
        ctypes = {n["class_type"] for n in p_nodes}
        self.assertIn("ModelPatchLoader", ctypes)
        self.assertIn("AnimaLLLiteApply", ctypes)
        clip = next(n for n in p_nodes if n["class_type"] == "CLIPLoader")
        self.assertEqual(clip["inputs"]["type"], "stable_diffusion")
        vae = next(n for n in p_nodes if n["class_type"] == "VAELoader")
        self.assertEqual(vae["inputs"]["vae_name"], "qwen_image_vae.safetensors")

        inpaint = graphs.compile_recipe(
            {
                "mode": "edit",
                "pipeline": "anima_inpaint",
                "prompt": "emerald eyes",
                "source_image": "char.png",
                "mask_image": "mask.png",
                "width": 832,
                "height": 1248,
            }
        )
        i_nodes = list(inpaint["stages"][0]["graph"].values())
        i_types = {n["class_type"] for n in i_nodes}
        self.assertIn("SetLatentNoiseMask", i_types)
        self.assertIn("VAEEncode", i_types)
        clip_i = next(n for n in i_nodes if n["class_type"] == "CLIPLoader")
        self.assertEqual(clip_i["inputs"]["type"], "stable_diffusion")

    def test_anima_visual_blocks_and_trigger_propagation(self) -> None:
        compiled = graphs.compile_recipe(
            {
                "mode": "concept",
                "pipeline": "anima",
                "prompt": "1girl, long_hair, katana",
                "visual_blocks": ["med_cel_shading", "light_golden_rim"],
                "loras": [
                    {
                        "filename": "anima_cel_custom.safetensors",
                        "family": "anima",
                        "strength": 0.8,
                        "trigger_word": "studio_cel_v2",
                    }
                ],
            }
        )
        p_anima = compiled["compiled_prompt"]["prompt_anima"]
        self.assertIn("studio cel v2", p_anima)
        self.assertIn("long hair", p_anima)
        self.assertIn("score_9", p_anima)

        # Positive CLIPTextEncode node in Anima graph must receive prompt_anima (with blocks + trigger)
        pos_node = next(
            n
            for n in compiled["stages"][0]["graph"].values()
            if n["class_type"] == "CLIPTextEncode" and "Positive" in (n.get("_meta", {}).get("title") or "")
        )
        self.assertEqual(pos_node["inputs"]["text"], p_anima)
        self.assertIn("cel", pos_node["inputs"]["text"].lower())

    def test_zimage_turbo_family_normalization_and_auto_route(self) -> None:
        z_loras = [{"filename": "zit_portrait.safetensors", "family": "zimage_turbo", "strength": 0.8}]
        routed, note = graphs.resolve_auto_pipeline("concept", "krea2", z_loras)
        self.assertEqual(routed, "zimage")
        self.assertIsNotNone(note)

        compiled = graphs.compile_recipe(
            {
                "mode": "concept",
                "pipeline": "krea2",
                "auto_route": True,
                "prompt": "portrait",
                "loras": z_loras,
            }
        )
        self.assertEqual(compiled["pipeline"], "zimage")
        lora_names = [
            n["inputs"]["lora_name"]
            for n in compiled["stages"][0]["graph"].values()
            if n["class_type"] == "LoraLoaderModelOnly"
        ]
        self.assertIn("zit_portrait.safetensors", lora_names)

        # Mixed MOSS + Krea 2 bridges to moss+krea2
        routed_dual, _ = graphs.resolve_auto_pipeline(
            "concept",
            "krea2",
            [
                {"filename": "m.safetensors", "family": "moss", "strength": 0.7},
                {"filename": "k.safetensors", "family": "krea2", "strength": 0.7},
            ],
        )
        self.assertEqual(routed_dual, "moss+krea2")

    def test_compile_vary_recipes_guardrails(self) -> None:
        # Anima precision CFG stays <= 5.0 across variations
        variants = graphs.compile_vary_recipes(
            {"mode": "concept", "pipeline": "anima", "prompt": "1girl", "seed": 100, "cfg": 4.9, "steps": 28},
            count=4,
            strategy="safe_creative",
        )
        self.assertEqual(len(variants), 4)
        self.assertEqual(len({v["seed"] for v in variants}), 4)
        for v in variants:
            self.assertLessEqual(v["cfg"], 5.0)
            self.assertGreaterEqual(v["cfg"], 3.0)

        # seed_only leaves steps and cfg untouched
        seed_only = graphs.compile_vary_recipes(
            {"mode": "concept", "pipeline": "anima", "prompt": "1girl", "seed": 10, "cfg": 4.5, "steps": 28},
            count=3,
            strategy="seed_only",
        )
        for v in seed_only:
            self.assertEqual(v["cfg"], 4.5)
            self.assertEqual(v["steps"], 28)


class TestServiceV21(IsolatedCase):
    def test_preset_variant_propagation_into_recipe(self) -> None:
        svc = self.new_service(backend="fixture")
        proj = svc.create_project("Preset Variant Test")

        # Anima fast-turbo variant must propagate steps=8, cfg=1.0, sampler, scheduler, loras, visual_blocks
        art = svc.run_recipe(
            proj["id"],
            {"preset_id": "anima-modern-cel@fast-turbo", "prompt": "1girl, silver hair", "seed": 123},
            force_fixture=True,
        )
        rec = art["recipe"]
        self.assertEqual(rec["mode"], "concept")
        self.assertEqual(rec["pipeline"], "anima")
        self.assertEqual(rec["steps"], 8)
        self.assertEqual(rec["cfg"], 1.0)
        self.assertEqual(rec["sampler"], "euler")
        self.assertEqual(rec["scheduler"], "simple")
        self.assertTrue(rec.get("visual_blocks"))
        self.assertTrue(any("anima-turbo-lora" in str(l.get("filename", "")) for l in rec.get("loras") or []))

        # Pixel preset variant must propagate pixel_grid, max_colors, remove_bg
        art_px = svc.run_recipe(
            proj["id"],
            {"preset_id": "pixel-64-chibi-sprite", "prompt": "knight sprite", "seed": 124},
            force_fixture=True,
        )
        self.assertEqual(art_px["mode"], "pixel")
        self.assertEqual(art_px["pipeline"], "krea2_pixel")
        self.assertEqual(art_px["recipe"]["pixel_grid"], 64)
        self.assertEqual(art_px["compiled"]["postprocess"]["pixel"]["target_size"], 64)

    def test_security_hardening_endpoint_role_and_lora_file_override(self) -> None:
        svc = self.new_service(backend="fixture")
        proj = svc.create_project("Security Test")

        # 1. set_runtime_endpoint rejects non-HTTP(S) schemes
        for bad_url in ("file:///etc/passwd", "ftp://127.0.0.1:8188", "javascript:alert(1)", "http://"):
            with self.assertRaises(ValueError, msg=f"Should reject {bad_url}"):
                svc.set_runtime_endpoint(bad_url)
        ok = svc.set_runtime_endpoint("http://127.0.0.1:8199/")
        self.assertEqual(ok["remote_comfy_url"], "http://127.0.0.1:8199")
        cleared = svc.set_runtime_endpoint("")
        self.assertEqual(cleared["remote_comfy_url"], "")

        # 2. import_image_to_project rejects path traversal roles
        img = _make_sample_png(self.home / "sample.png")
        for bad_role in ("../escape", "sub/dir", "a\\b", "", "bad role!"):
            with self.assertRaises(ValueError, msg=f"Should reject role {bad_role!r}"):
                svc.import_image_to_project(proj["id"], img, role=bad_role)
        good_art = svc.import_image_to_project(proj["id"], img, role="pose_ref-1")
        self.assertEqual(good_art["pipeline"], "pose_ref-1")

        # 3. install_lora_from_url rejects unsafe file overrides (.ckpt, .pkl, traversal)
        for bad_file in ("evil.ckpt", "payload.pkl", "weights.pt", "../escape.safetensors", "/etc/passwd.safetensors"):
            with self.assertRaises(ValueError, msg=f"Should reject file override {bad_file!r}"):
                svc.install_lora_from_url("https://huggingface.co/owner/repo", file=bad_file)

    def test_check_presets_gate_passes_100(self) -> None:
        svc = self.new_service(backend="fixture")
        report = svc.check_presets_gate()
        self.assertTrue(report["passed"], report)
        self.assertEqual(report["score"], 100.0)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["stats"]["preset_count"], 48)
        self.assertGreaterEqual(report["stats"]["variant_count"], 100)
        self.assertGreaterEqual(report["stats"]["alias_count"], 20)
        self.assertGreaterEqual(report["stats"]["opt_in_pack_count"], 2)

        # Also reachable via worker.dispatch("qa.checkPresets")
        rpc_res = worker.dispatch(svc, "qa.checkPresets", {})
        self.assertTrue(rpc_res["passed"])

    def test_cancellation_and_vram_release_and_progress_forwarding(self) -> None:
        svc = self.new_service(backend="fixture")
        proj = svc.create_project("Cancel & Progress")

        # Pre-set cancel_event stops run_recipe cleanly in fixture mode
        ev = threading.Event()
        ev.set()
        with self.assertRaises(JobCancelledError):
            svc.run_recipe(proj["id"], {"mode": "concept", "pipeline": "krea2", "prompt": "test"}, cancel_event=ev)

        # Pre-set cancel_event stops run_vary_grid before running
        with self.assertRaises(JobCancelledError):
            svc.run_vary_grid(proj["id"], {"mode": "concept", "pipeline": "krea2", "prompt": "test"}, count=2, cancel_event=ev)

        # run_vary_grid forwards scaled progress smoothly up to 100%
        progress_events: list[dict] = []
        arts = svc.run_vary_grid(
            proj["id"],
            {"mode": "concept", "pipeline": "krea2", "prompt": "test"},
            count=2,
            progress_cb=progress_events.append,
        )
        self.assertEqual(len(arts), 2)
        self.assertTrue(progress_events)
        self.assertEqual(progress_events[-1]["percent"], 100.0)

        # UI mode forwards scaled progress and honors cancel_event
        ui_progress: list[dict] = []
        svc.run_recipe(
            proj["id"],
            {"mode": "ui", "pipeline": "ui_screen", "ui_look": "painted", "prompt": "bronze rpg hud"},
            force_fixture=True,
            progress_cb=ui_progress.append,
        )
        self.assertTrue(ui_progress)
        self.assertEqual(ui_progress[-1]["percent"], 100.0)
        with self.assertRaises(JobCancelledError):
            svc.run_recipe(
                proj["id"],
                {"mode": "ui", "pipeline": "ui_screen", "ui_look": "painted", "prompt": "bronze rpg hud"},
                force_fixture=True,
                cancel_event=ev,
            )

        # _comfy() unconditionally calls release_reverse_vram()
        with mock.patch("silent_cartographer.service.release_reverse_vram") as mock_release:
            with mock.patch.object(svc.client, "is_alive", return_value=True):
                svc._comfy()
            mock_release.assert_called_once()

        # cancel_active_job snapshots client safely
        fake_client = mock.Mock()
        svc._active_client = fake_client
        svc._active_cancel = threading.Event()
        res = svc.cancel_active_job()
        self.assertTrue(res["cancelled"])
        self.assertTrue(svc._active_cancel.is_set())
        fake_client.interrupt.assert_called_once_with(clear_queue=True)


class TestStyleReverseV21(IsolatedCase):
    def test_vlm_subprocess_teardown_on_success_error_and_timeout(self) -> None:
        img = _make_sample_png(self.home / "ref.png", size=(256, 256))
        l1 = style_reverse.analyze_image_cpu(img)

        fake_probe = {
            "available": True,
            "reason": "ready",
            "binary": str(self.home / "llama-mtmd-cli"),
            "binary_kind": "mtmd",
            "model": str(self.home / "qwen3_vl_4b.gguf"),
            "mmproj": str(self.home / "qwen3_vl_4b_mmproj.gguf"),
        }
        valid_json = json.dumps(
            {
                "style_dna": {
                    "medium": "clean cel shading",
                    "lighting": "warm sunset rim light",
                    "palette": "warm amber and indigo",
                    "camera": "medium portrait",
                    "finish": "crisp ink outlines",
                },
                "style_prompt_en": "clean cel shading, crisp ink outlines",
                "style_prompt_zh": "干净赛璐珞上色，利落线稿",
                "subject_prompt_en": "lone traveler",
                "subject_prompt_zh": "独行旅人",
                "anima_scene_en": "cel shading, warm rim light",
                "is_anime_or_2d": True,
                "recommended_engine": "anima",
            }
        )

        # 1. Success path
        proc_ok = mock.Mock()
        proc_ok.returncode = 0
        proc_ok.poll.return_value = 0
        proc_ok.communicate.return_value = (valid_json, "")

        runner = style_reverse.VlmReverseRunner(profile="qwen3_vl_4b")
        with mock.patch.object(runner, "probe", return_value=fake_probe):
            with mock.patch("silent_cartographer.style_reverse.subprocess.Popen", return_value=proc_ok):
                out = runner.analyze(img, l1, backend="comfyui")
        self.assertTrue(out["vlm_available"])
        self.assertEqual(out["vram_residual_mb"], 0)
        self.assertEqual(len(style_reverse._ACTIVE_VLM_PROCS), 0)

        # 2. Error path (nonzero exit + lingering process must be terminated in finally)
        proc_err = mock.Mock()
        proc_err.returncode = 1
        proc_err.poll.return_value = None  # simulate still alive
        proc_err.communicate.return_value = ("", "boom")

        runner_err = style_reverse.VlmReverseRunner(profile="qwen3_vl_4b")
        with mock.patch.object(runner_err, "probe", return_value=fake_probe):
            with mock.patch("silent_cartographer.style_reverse.subprocess.Popen", return_value=proc_err):
                out_err = runner_err.analyze(img, l1, backend="comfyui")
        self.assertFalse(out_err["vlm_available"])
        self.assertEqual(out_err["vram_residual_mb"], 0)
        proc_err.terminate.assert_called_once()
        self.assertEqual(len(style_reverse._ACTIVE_VLM_PROCS), 0)

        # 3. Timeout path
        proc_to = mock.Mock()
        proc_to.poll.return_value = None
        proc_to.communicate.side_effect = subprocess.TimeoutExpired(cmd="llama-mtmd-cli", timeout=1.0)

        runner_to = style_reverse.VlmReverseRunner(profile="qwen3_vl_4b", timeout_s=1.0)
        with mock.patch.object(runner_to, "probe", return_value=fake_probe):
            with mock.patch("silent_cartographer.style_reverse.subprocess.Popen", return_value=proc_to):
                out_to = runner_to.analyze(img, l1, backend="comfyui")
        self.assertFalse(out_to["vlm_available"])
        proc_to.terminate.assert_called_once()
        self.assertEqual(len(style_reverse._ACTIVE_VLM_PROCS), 0)

        # 4. Global release_reverse_vram() kills any tracked proc
        stray = mock.Mock()
        stray.poll.return_value = None
        with style_reverse._VLM_LOCK:
            style_reverse._ACTIVE_VLM_PROCS.add(stray)
        rel = style_reverse.release_reverse_vram()
        self.assertTrue(rel["released"])
        self.assertEqual(rel["terminated_procs"], 1)
        self.assertEqual(rel["vram_residual_mb"], 0)
        stray.terminate.assert_called_once()

    def test_compile_reverse_recipe_strict_keep_toggling(self) -> None:
        analysis = {
            "image_path": str(self.home / "ref.png"),
            "aspect_ratio": "16:9",
            "detected_medium": "painterly",
            "composition": "wide-scene",
            "recommended_engine": "krea2",
            "style_dna": {
                "medium": "oil impasto brushwork",
                "lighting": "dramatic rim lighting",
                "palette": "crimson gold twilight palette",
                "camera": "epic wide shot",
                "finish": "textured canvas grain",
            },
            "style_dna_zh": {
                "medium": "油画厚涂笔触",
                "lighting": "戏剧逆光",
                "palette": "绯红金黄暮色",
                "camera": "史诗广角",
                "finish": "画布肌理",
            },
            "subject_prompt_en": "ancient clockwork dragon",
            "subject_prompt_zh": "古老发条巨龙",
            "recommended_blocks": {
                "medium": "med_oil_impasto",
                "lighting": "light_golden_rim",
                "palette": "pal_warm_amber",
                "camera": "cam_epic_wide",
                "finish": "fin_canvas_weave",
            },
            "top_styles": [{"id": "067-mj-concept-mj-epic-concept-keyframe"}],
        }

        # palette=False strips palette DNA and palette block
        no_pal = style_reverse.compile_reverse_recipe(
            analysis,
            keep={"palette": False, "medium": True, "lighting": True, "camera": True, "aspect": True, "subject": True},
        )
        self.assertNotIn("crimson gold twilight palette", no_pal["prompt"])
        self.assertNotIn("pal_warm_amber", no_pal["visual_blocks"])
        self.assertIn("oil impasto brushwork", no_pal["prompt"])
        self.assertEqual(no_pal["aspect"], "16:9")

        # subject=False replaces original subject with custom_subject; aspect=False resets to 1:1
        swapped = style_reverse.compile_reverse_recipe(
            analysis,
            keep={"palette": True, "medium": True, "lighting": True, "camera": False, "aspect": False, "subject": False},
            custom_subject="cyberpunk tea merchant",
            custom_subject_zh="赛博茶商",
        )
        self.assertNotIn("ancient clockwork dragon", swapped["prompt"])
        self.assertIn("cyberpunk tea merchant", swapped["prompt"])
        self.assertNotIn("epic wide shot", swapped["prompt"])
        self.assertEqual(swapped["aspect"], "1:1")


class TestLoraLabV21(IsolatedCase):
    def test_civitai_url_parsing_and_pickle_rejection(self) -> None:
        m = lora_lab.parse_lora_url("https://civitai.com/models/123456/retro-cel?modelVersionId=789012")
        self.assertEqual(m["platform"], "civitai")
        self.assertEqual(m["model_id"], "123456")
        self.assertEqual(m["version_id"], "789012")
        self.assertEqual(m["download_url"], "https://civitai.com/api/download/models/789012")

        dl = lora_lab.parse_lora_url("https://civitai.com/api/download/models/998877")
        self.assertEqual(dl["platform"], "civitai")
        self.assertEqual(dl["version_id"], "998877")

        for unsafe_url in (
            "https://example.com/weights/bad.ckpt",
            "https://example.com/weights/bad.pkl",
            "https://example.com/weights/bad.pt",
            "https://example.com/weights/bad.bin",
            "file:///tmp/local.safetensors",
        ):
            with self.assertRaises(ValueError, msg=f"Must reject {unsafe_url}"):
                lora_lab.parse_lora_url(unsafe_url)

    def test_civitai_token_permissions_and_masked_only_status(self) -> None:
        secret = "civ_super_secret_token_9876543210"
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CIVITAI_API_KEY", None)
            status = lora_lab.set_civitai_token(secret)
            self.assertTrue(status["configured"])
            self.assertEqual(status["source"], "file")
            self.assertNotIn(secret, json.dumps(status))
            self.assertIn("…", status["masked"])

            tok_path = lora_lab.civitai_token_path()
            self.assertTrue(tok_path.is_file())
            if os.name == "posix":
                mode = stat.S_IMODE(tok_path.stat().st_mode)
                self.assertEqual(mode, 0o600, f"Expected 0o600, got {oct(mode)}")

            cleared = lora_lab.set_civitai_token("")
            self.assertFalse(cleared["configured"])
            self.assertFalse(tok_path.exists())

    def test_compute_lora_budget(self) -> None:
        # Distill LoRAs are excluded from the style strength sum
        budget_safe = lora_lab.compute_lora_budget(
            [
                {"filename": "anima-turbo-lora-v0.2.safetensors", "family": "anima", "strength": 1.0},
                {"filename": "anima_style_a.safetensors", "family": "anima", "strength": 0.9},
            ]
        )
        self.assertEqual(budget_safe["status"], "safe")
        self.assertFalse(budget_safe["needs_balance"])
        self.assertEqual(len(budget_safe["excluded_distill"]), 1)

        # Overbake (> 1.65) triggers needs_balance and balanced_loras <= 1.35
        budget_over = lora_lab.compute_lora_budget(
            [
                {"filename": "s1.safetensors", "family": "krea2", "strength": 0.95, "role_slot": "style"},
                {"filename": "s2.safetensors", "family": "krea2", "strength": 0.9, "role_slot": "modifier"},
            ]
        )
        self.assertEqual(budget_over["status"], "overbake")
        self.assertTrue(budget_over["needs_balance"])
        balanced_sum = sum(x["strength"] for x in budget_over["balanced_loras"])
        self.assertLessEqual(balanced_sum, 1.36)


class TestComfyWSAndWorkerV21(IsolatedCase):
    def test_ws_listener_parses_piggybacked_frame_in_handshake_packet(self) -> None:
        received: list[tuple[int, int, str | None]] = []
        done = threading.Event()

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        srv.listen(1)
        self.addCleanup(srv.close)

        def _serve() -> None:
            conn, _ = srv.accept()
            with conn:
                conn.recv(4096)
                handshake = (
                    b"HTTP/1.1 101 Switching Protocols\r\n"
                    b"Upgrade: websocket\r\n"
                    b"Connection: Upgrade\r\n"
                    b"Sec-WebSocket-Accept: dummy\r\n\r\n"
                )
                frame = _ws_text_frame(
                    json.dumps({"type": "progress", "data": {"value": 4, "max": 8, "prompt_id": "pid-42"}})
                )
                close_frame = bytes([0x88, 0x00])
                # Piggyback the WS frame in the exact same TCP sendall() as the HTTP 101 header!
                conn.sendall(handshake + frame + close_frame)

        t = threading.Thread(target=_serve, daemon=True)
        t.start()

        def _on_step(val: int, mx: int, pid: str | None) -> None:
            received.append((val, mx, pid))
            done.set()

        listener = _ComfyWSListener(f"http://127.0.0.1:{port}", "client-1", {}, _on_step)
        listener.start()
        self.assertTrue(done.wait(timeout=3.0), "WS listener did not parse piggybacked progress frame")
        listener.stop()
        t.join(timeout=2.0)

        self.assertTrue(listener.connected)
        self.assertTrue(listener.received_step)
        self.assertEqual(received, [(4, 8, "pid-42")])

    def test_worker_stream_cancel_isolation_and_data_move_guard(self) -> None:
        svc = self.new_service(backend="fixture")
        out = io.StringIO()
        w = worker.Worker(svc, "", out)

        started = threading.Event()
        release_download = threading.Event()
        observed_cancel = threading.Event()

        def fake_install_from_url(*args, cancel_event=None, **kwargs):
            started.set()
            while not release_download.is_set():
                if cancel_event is not None and cancel_event.is_set():
                    observed_cancel.set()
                    raise InterruptedError("Download cancelled")
                time.sleep(0.01)
            return {"lora": {"id": "l1"}}

        # 1. Start a non-ComfyUI stream (loras.installFromUrl), attempt data.move while active, then cancel it
        lines_q: list[str] = []

        def line_iter():
            yield json.dumps(
                {
                    "id": 10,
                    "method": "stream.call",
                    "params": {"method": "loras.installFromUrl", "params": {"url": "https://example.com/a.safetensors"}},
                }
            )
            self.assertTrue(started.wait(timeout=2.0))
            # While stream 10 is active, data.move must be refused
            yield json.dumps({"id": 11, "method": "data.move", "params": {"path": str(self.home / "moved")}})
            # Cancel non-ComfyUI stream 10: must set stop event WITHOUT calling cancel_active_job()
            yield json.dumps({"id": 12, "method": "stream.cancel", "params": {"id": 10}})
            self.assertTrue(observed_cancel.wait(timeout=2.0))

        with mock.patch.object(svc, "install_lora_from_url", side_effect=fake_install_from_url):
            with mock.patch.object(svc, "cancel_active_job") as mock_cancel_comfy:
                w.run(line_iter())
                mock_cancel_comfy.assert_not_called()

        msgs = [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]
        move_resp = next(m for m in msgs if m.get("id") == 11)
        self.assertFalse(move_resp["ok"])
        self.assertIn("background stream", move_resp["error"].lower())

        dl_resp = next(m for m in msgs if m.get("id") == 10 and "ok" in m)
        self.assertFalse(dl_resp["ok"])

        # 2. Cancelling a ComfyUI stream (job.run) MUST call cancel_active_job()
        out2 = io.StringIO()
        svc2 = self.new_service(backend="fixture")
        w2 = worker.Worker(svc2, "", out2)
        job_started = threading.Event()
        job_cancelled = threading.Event()

        def fake_run_recipe(*args, cancel_event=None, **kwargs):
            job_started.set()
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    job_cancelled.set()
                    raise JobCancelledError("cancelled")
                time.sleep(0.01)

        def line_iter_job():
            yield json.dumps(
                {
                    "id": 20,
                    "method": "stream.call",
                    "params": {"method": "job.run", "params": {"project_id": "p1", "recipe": {"mode": "concept"}}},
                }
            )
            self.assertTrue(job_started.wait(timeout=2.0))
            yield json.dumps({"id": 21, "method": "stream.cancel", "params": {"id": 20}})
            self.assertTrue(job_cancelled.wait(timeout=2.0))

        with mock.patch.object(svc2, "run_recipe", side_effect=fake_run_recipe):
            with mock.patch.object(svc2, "cancel_active_job") as mock_cancel_comfy2:
                w2.run(line_iter_job())
                mock_cancel_comfy2.assert_called_once()


class TestStoreAndPromptsV21(IsolatedCase):
    def test_store_project_artifact_and_my_presets_crud(self) -> None:
        store = StudioStore(self.home / "studio.sqlite")
        proj = store.create_project("Initial Name", self.home / "proj1")
        renamed = store.rename_project(proj["id"], "Renamed Project")
        self.assertEqual(renamed["name"], "Renamed Project")

        img = _make_sample_png(self.home / "art.png")
        art = store.record_artifact(
            project_id=proj["id"],
            mode="concept",
            pipeline="anima",
            image_path=img,
            width=256,
            height=256,
            sha256="deadbeef",
            recipe={"mode": "concept", "pipeline": "anima"},
            compiled={},
        )
        store.update_project(proj["id"], active_source_artifact_id=art["id"])
        starred = store.set_artifact_starred(art["id"], True)
        self.assertTrue(starred["starred"])

        deleted_art = store.delete_artifact(art["id"])
        self.assertEqual(deleted_art["id"], art["id"])
        self.assertIsNone(store.get_artifact(art["id"]))
        self.assertIsNone(store.get_project(proj["id"])["active_source_artifact_id"])

        # my_presets CRUD
        created_p = store.save_my_preset("My Cel Setup", {"pipeline": "anima", "cfg": 4.5}, category="anima-2d")
        self.assertEqual(created_p["name"], "My Cel Setup")
        updated_p = store.save_my_preset(
            "My Cel Setup v2",
            {"pipeline": "anima", "cfg": 4.0},
            category="anima-2d",
            preset_id=created_p["id"],
        )
        self.assertEqual(updated_p["id"], created_p["id"])
        self.assertEqual(updated_p["recipe"]["cfg"], 4.0)
        self.assertEqual(len(store.list_my_presets()), 1)

        store.delete_my_preset(created_p["id"])
        self.assertEqual(store.list_my_presets(), [])

        # delete_project removes project
        store.delete_project(proj["id"])
        self.assertIsNone(store.get_project(proj["id"]))

    def test_presets_resolve_visual_blocks_and_format_anima_prompt(self) -> None:
        pcat = prompts.PresetCatalog()
        self.assertEqual(pcat.count(), 48)
        res_var = pcat.resolve("anima-modern-cel@fast-turbo")
        self.assertIsNotNone(res_var)
        self.assertEqual(res_var["resolved_ref"], "anima-modern-cel@fast-turbo")
        self.assertEqual(res_var["steps"], 8)
        self.assertEqual(res_var["cfg"], 1.0)

        # Alias resolution
        res_alias = pcat.resolve("anima-fast")
        self.assertIsNotNone(res_alias)
        self.assertEqual(res_alias["resolved_ref"], "anima-modern-cel@fast-turbo")
        self.assertIsNone(pcat.resolve("does-not-exist@nope"))

        # VisualBlockCatalog validation
        vcat = prompts.VisualBlockCatalog()
        ok = vcat.validate_blocks(["med_cel_shading", "light_golden_rim"], mode="concept", pipeline="anima")
        self.assertTrue(ok["valid"])
        bad_unknown = vcat.validate_blocks(["no_such_block"], mode="concept", pipeline="krea2")
        self.assertFalse(bad_unknown["valid"])
        self.assertTrue(bad_unknown["has_errors"])

        # format_anima_prompt preserves score_X and @artist_name while turning underscores to spaces
        formatted = prompts.format_anima_prompt(
            "1girl, silver_hair, blue_eyes, score_9, silver_hair",
            artists=["@studio_demo", "artist_two"],
        )
        self.assertIn("@studio_demo", formatted)
        self.assertIn("@artist_two", formatted)
        self.assertIn("score_9", formatted)
        self.assertIn("silver hair", formatted)
        self.assertNotIn("silver_hair", formatted)
        self.assertEqual(formatted.count("silver hair"), 1)


if __name__ == "__main__":
    unittest.main()
