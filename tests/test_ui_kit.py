"""Cutting UI parts: what a game engine relies on, measured on drawings made here."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from silent_cartographer import ui_kit
from silent_cartographer.cli import main as cli_main
from silent_cartographer.graphs import compile_recipe
from silent_cartographer.postprocess import compile_pixel_art
from support import IsolatedCase

COLOURS = ((176, 134, 62), (38, 58, 98), (120, 30, 36))


def drawing(part: str, look: str = "painted", key: str = "#00FF00") -> Image.Image:
    size = (1024, 1024) if ui_kit.PARTS[part].aspect == "1:1" else (1216, 832)
    return ui_kit.demo_part(part, *size, look, key, COLOURS)


class CuttingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def cut(self, image: Image.Image, part: str, look: str = "painted") -> dict:
        path = self.dir / "drawing.png"
        image.save(path)
        return ui_kit.cut_part(path, part, look)

    def test_corners_survive_every_size(self) -> None:
        for look in ui_kit.LOOKS:
            cut = self.cut(drawing("panel", look), "panel", look)
            piece, m = cut["piece"], cut["margins"]
            self.assertEqual(cut["stretch"], "xy", look)
            corner = piece[: m["top"], : m["left"]]
            for width, height in ((piece.shape[1], piece.shape[0]), (900, 300), (301, 777)):
                grown = ui_kit.stretch(piece, m, width, height)
                self.assertEqual(grown.shape[:2], (height, width))
                np.testing.assert_array_equal(grown[: m["top"], : m["left"]], corner)
                np.testing.assert_array_equal(grown[-m["bottom"] :, -m["right"] :], piece[-m["bottom"] :, -m["right"] :])

    def test_states_share_size_and_outline(self) -> None:
        piece = self.cut(drawing("button"), "button")["piece"]
        looks = {state: ui_kit.with_state(piece, state) for state in ui_kit.STATES}
        for state, other in looks.items():
            np.testing.assert_array_equal(other[..., 3], piece[..., 3], state)
        means = [float(looks[s][..., :3].mean()) for s in ("disabled", "pressed", "normal", "hover")]
        self.assertGreater(means[3], means[2])
        self.assertGreater(means[2], means[1])

    def test_backdrop_leaves_no_colour_and_no_shadow(self) -> None:
        for key, shade in (("#00FF00", (0, 120, 0)), ("#FF00FF", (120, 0, 120))):
            image = drawing("slot", key=key).resize((512, 512), Image.Resampling.BICUBIC).resize((1024, 1024), Image.Resampling.BICUBIC)
            # A soft shadow under the piece is darker backdrop, not part of the piece.
            shadow = Image.new("RGB", image.size, key)
            ImageDraw.Draw(shadow).rectangle([250, 810, 780, 840], fill=shade)
            a, b = np.asarray(image), np.asarray(shadow)
            backdrop = np.abs(a.astype(int) - np.asarray(Image.new("RGB", image.size, key))).max(axis=2) < 8
            cut = self.cut(Image.fromarray(np.where(backdrop[..., None], b, a)), "slot")
            self.assertLess(cut["drawn_size"][1], 640)
            ui_kit.write_kit({"slot": cut}, self.dir / "kit", look="painted")
            report = ui_kit.check_kit(self.dir / "kit")
            self.assertEqual((report["issues"], report["backdrop_pixels"]), ([], 0), key)

    def test_ornament_in_the_middle_is_not_stretched(self) -> None:
        image = drawing("title")
        draw = ImageDraw.Draw(image)
        draw.polygon([(608, 280), (650, 320), (608, 360), (566, 320)], fill=(250, 240, 200))
        cut = self.cut(image, "title")
        self.assertEqual(cut["stretch"], "x")
        self.assertEqual((cut["margins"]["top"], cut["margins"]["bottom"]), (0, 0))
        middle = cut["piece"][:, cut["margins"]["left"] : -cut["margins"]["right"]]
        self.assertLess(float(np.abs(middle - middle[:, :1]).max()), 1e-6)

    def test_no_plain_edge_keeps_the_size_and_says_so(self) -> None:
        image = drawing("button")
        draw = ImageDraw.Draw(image)
        for i, x in enumerate(range(180, 1040, 16)):
            draw.rectangle([x, 290, x + 7, 540], fill=COLOURS[i % 3])
        cut = self.cut(image, "button")
        self.assertIn("x", cut["fixed_axes"])
        self.assertNotIn("x", cut["stretch"])
        self.assertTrue(any("no plain edge" in w for w in cut["warnings"]))

    def test_a_drawing_without_its_backdrop_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "backdrop"):
            self.cut(Image.new("RGB", (1024, 1024), (200, 200, 205)), "panel")

    def test_pixel_kit_has_hard_edges_and_one_palette(self) -> None:
        cuts = {part: self.cut(drawing(part, "pixel"), part, "pixel") for part in ("panel", "button", "close")}
        manifest = ui_kit.write_kit(cuts, self.dir / "kit", look="pixel", max_colors=6)
        self.assertLessEqual(len(manifest["palette"]), 6)
        allowed = {tuple(int(c[i : i + 2], 16) for i in (1, 3, 5)) for c in manifest["palette"]}
        for part in cuts:
            a = np.asarray(Image.open(self.dir / "kit" / f"{part}.png"))
            self.assertEqual(set(np.unique(a[..., 3])) - {0, 255}, set())
            self.assertLessEqual({tuple(c) for c in a[a[..., 3] > 0][:, :3].tolist()}, allowed)

    def test_grid_is_found_wherever_it_starts(self) -> None:
        small = np.random.default_rng(3).integers(0, 255, (40, 50, 3), dtype=np.uint8)
        big = small.repeat(8, axis=0).repeat(8, axis=1)
        for dy, dx in ((0, 0), (3, 5), (7, 1)):
            lock, phase_y, phase_x = ui_kit.grid_lock(big[dy:, dx:], 8)
            self.assertGreater(lock, ui_kit.GRID_LOCKED)
            self.assertEqual((phase_y, phase_x), (-dy % 8, -dx % 8))
            sampled = ui_kit.sample_grid(big[dy:, dx:], 8, phase_y, phase_x)
            np.testing.assert_array_equal(sampled, small[1 if dy else 0 :, 1 if dx else 0 :])
        smooth = np.linspace(0, 255, 400).astype(np.uint8)[None, :, None].repeat(320, 0).repeat(3, 2)
        self.assertLess(ui_kit.grid_lock(smooth, 8)[0], ui_kit.GRID_LOCKED)

    def test_few_colours_keep_a_small_bright_one(self) -> None:
        grey = np.random.default_rng(1).integers(60, 120, (200, 200, 1), dtype=np.uint8).repeat(3, axis=2)
        grey[:6, :6] = (220, 20, 30)
        palette = ui_kit.quantize(grey, 8)
        self.assertLessEqual(len(palette), 8)
        self.assertLess(np.abs(palette.astype(int) - (220, 20, 30)).max(axis=1).min(), 40)

    def test_ring_sprite_has_a_hole_and_keeps_its_grid(self) -> None:
        small = Image.new("RGB", (64, 64), (212, 212, 214))
        ImageDraw.Draw(small).ellipse([14, 14, 50, 50], outline=(190, 140, 30), width=6)
        big = np.asarray(small.resize((1024, 1024), Image.Resampling.NEAREST))
        Image.fromarray(np.roll(big, (5, 3), axis=(0, 1))).save(self.dir / "ring.png")
        meta = compile_pixel_art(self.dir / "ring.png", self.dir / "out")
        self.assertTrue(meta["grid_aligned"])
        alpha = np.asarray(Image.open(meta["sprite_path"]))[..., 3]
        self.assertEqual((alpha.shape, alpha[32, 32], alpha[0, 0]), ((64, 64), 0, 0))
        self.assertGreater(int((alpha == 255).sum()), 400)

    def test_backdrop_colour_inside_a_piece_is_reported(self) -> None:
        for look in ui_kit.LOOKS:
            image = drawing("panel", look)
            self.assertFalse(self.cut(image, "panel", look)["keyed_face"])
            ImageDraw.Draw(image).rectangle([256, 256, 767, 767], fill="#10F010")
            cut = self.cut(image, "panel", look)
            self.assertTrue(cut["keyed_face"])
            ui_kit.write_kit({"panel": cut}, self.dir / look, look=look)
            self.assertIn("panel: the face is hollow", ui_kit.check_kit(self.dir / look)["issues"][0])

    def test_glare_of_the_backdrop_goes_and_real_colours_stay(self) -> None:
        for key, glare in (("#00FF00", (10, 60, 10)), ("#FF00FF", (70, 15, 70))):
            image = drawing("panel", key=key)
            draw = ImageDraw.Draw(image)
            draw.rectangle([480, 300, 540, 340], fill=glare)
            draw.rectangle([480, 600, 540, 640], fill=(200, 40, 30))
            image.save(self.dir / "g.png")
            piece = ui_kit.key_out(np.asarray(image))
            shades = {tuple(c) for c in (piece[piece[..., 3] == 1][:, :3] * 255 + 0.5).astype(int).tolist()}
            self.assertIn((200, 40, 30), shades)
            self.assertIn(COLOURS[0], shades)
            self.assertNotIn(glare, shades)

    def test_reference_colours_reach_the_prompt(self) -> None:
        image = Image.new("RGB", (400, 300), (29, 26, 25))
        ImageDraw.Draw(image).rectangle([40, 30, 360, 270], outline=(184, 134, 60), width=8)
        image.save(self.dir / "ref.png")
        frame, face = ui_kit.reference_colours(self.dir / "ref.png")
        self.assertEqual((frame, face), ("#B8863C", "#1D1A19"))
        graph = json.dumps(compile_recipe({"mode": "ui", "pipeline": "ui_kit", "prompt": "x", "source_image": str(self.dir / "ref.png")})["stages"][0]["graph"], ensure_ascii=False)
        self.assertIn(frame, graph)
        self.assertEqual(ui_kit.key_for("", ("#30A040", face))[1], "#FF00FF")

    def test_backdrop_differs_from_the_design(self) -> None:
        self.assertEqual(ui_kit.key_for("翡翠绿边框")[1], "#FF00FF")
        self.assertEqual(ui_kit.key_for("aged bronze")[1], "#00FF00")


class UiRunTest(IsolatedCase):
    def setUp(self) -> None:
        super().setUp()
        self.dir = self.home
        self.service = self.new_service(data_dir=self.dir / "data", models_dir=self.dir / "models", backend="fixture")
        self.project = self.service.create_project("UI", mode="ui")["id"]

    def run_ui(self, pipeline: str, **recipe) -> dict:
        return self.service.run_recipe(self.project, {"mode": "ui", "pipeline": pipeline, "prompt": "aged bronze frame", "source_image": "", **recipe})

    def test_kit_then_one_part_again(self) -> None:
        kit = self.run_ui("ui_kit", seed=3)
        self.assertEqual(kit["qa"]["issues"], [])
        made = kit["extras"]["ui"]
        self.assertEqual(set(made["manifest"]["parts"]), set(ui_kit.PARTS))
        redo = self.service.run_recipe(self.project, {"mode": "ui", "pipeline": "ui_kit", "ui_from": kit["id"], "ui_parts": ["button"], "seed": 4})
        self.assertEqual(redo["extras"]["ui"]["drawn"], ["button"])
        self.assertEqual(redo["recipe"]["prompt"], "aged bronze frame")
        before, after = Path(made["folder"]), Path(redo["extras"]["ui"]["folder"])
        for path in before.glob("*.png"):
            same = path.read_bytes() == (after / path.name).read_bytes()
            self.assertEqual(same, not path.name.startswith(("button", "overview")), path.name)
        # The project still opens with the whole kit, not with the correction.
        self.assertNotIn("ui_from", self.service.store.get_project(self.project)["config"]["last_recipe"])
        with self.assertRaisesRegex(ValueError, "look of its kit"):
            self.run_ui("ui_kit", ui_from=kit["id"], ui_parts=["tab"], ui_look="pixel")
        with self.assertRaisesRegex(ValueError, "Not a UI kit"):
            self.run_ui("ui_kit", ui_from="missing", ui_parts=["tab"])

    def test_a_part_without_plain_edges_is_drawn_twice_and_kept(self) -> None:
        real = ui_kit.cut_part
        calls: list[str] = []

        def unlucky(path, part_id, look):
            calls.append(part_id)
            cut = real(path, part_id, look)
            return {**cut, "stretch": "", "fixed_axes": ["x", "y"], "margins": dict.fromkeys(cut["margins"], 0), "warnings": [f"{part_id}: fixed"]} if part_id == "tab" else cut

        with mock.patch("silent_cartographer.service.cut_part", unlucky):
            kit = self.run_ui("ui_kit", ui_parts=["button", "tab"])
        self.assertEqual(calls, ["button", "tab", "tab"])
        self.assertEqual(kit["qa"]["issues"], ["tab: fixed"])
        self.assertTrue(kit["qa"]["passed"])

    def test_a_part_off_its_pixel_grid_gets_the_better_of_two_drawings(self) -> None:
        real, first = ui_kit.cut_part, []

        def once_off(path, part_id, look):
            cut = real(path, part_id, look)
            first.append(part_id)
            return {**cut, "off_grid": True, "warnings": ["off the grid"]} if len(first) == 1 else cut

        with mock.patch("silent_cartographer.service.cut_part", once_off):
            kit = self.run_ui("ui_kit", ui_look="pixel", ui_parts=["bar"])
        self.assertEqual((len(first), kit["qa"]["issues"]), (2, []))

    def test_screen_and_icons(self) -> None:
        painted = self.run_ui("ui_screen")
        self.assertNotIn("folder", painted["extras"]["ui"])
        pixel = self.run_ui("ui_screen", ui_look="pixel")
        width, height = pixel["extras"]["ui"]["true_size"]
        self.assertEqual((pixel["width"], pixel["height"]), (width * 8, height * 8))
        icons = self.run_ui("ui_icons", ui_items="铁剑\n\n red potion \n")
        manifest = icons["extras"]["ui"]["manifest"]
        self.assertEqual([i["item"] for i in manifest["icons"]], ["铁剑", "red potion"])
        self.assertEqual(manifest["size"], [64, 64])

    def test_export_folder_never_overwrites_other_files(self) -> None:
        kit = self.run_ui("ui_kit", ui_parts=["slot"])
        out = self.dir / "game"
        exported = self.service.export_folder(kit["id"], out)
        self.assertIn(ui_kit.MANIFEST, exported["files"])
        self.assertEqual(self.service.export_folder(kit["id"], out)["exported_to"], str(out.resolve()))
        # What the user painted over since then stays, here and in the folder that the app makes.
        for subfolder in (False, True):
            first = Path(self.service.export_folder(kit["id"], out, subfolder=subfolder)["exported_to"])
            (first / "slot.png").write_bytes(b"painted")
            again = Path(self.service.export_folder(kit["id"], out, subfolder=subfolder)["exported_to"])
            self.assertEqual((again, (first / "slot.png").read_bytes()), (first.with_name(f"{first.name}-2"), b"painted"))
            self.assertTrue((again / ui_kit.MANIFEST).is_file())
        other = self.dir / "other"
        other.mkdir()
        (other / "slot.png").write_text("mine")
        with self.assertRaisesRegex(ValueError, "same names"):
            self.service.export_folder(kit["id"], other)
        self.assertEqual((other / "slot.png").read_text(), "mine")
        self.assertEqual(Path(self.service.export_folder(kit["id"], other, subfolder=True)["exported_to"]).parent, other.resolve())
        with self.assertRaisesRegex(ValueError, "no folder"):
            self.service.export_folder(self.run_ui("ui_screen")["id"], out)

    def test_graphs_use_the_right_models(self) -> None:
        def loaded(**recipe) -> str:
            return json.dumps([s["graph"] for s in compile_recipe({"mode": "ui", "prompt": "bronze", **recipe})["stages"]])

        self.assertNotIn(ui_kit.PIXEL_LORA, loaded(pipeline="ui_kit"))
        self.assertIn(ui_kit.PIXEL_LORA, loaded(pipeline="ui_kit", ui_look="pixel"))
        self.assertIn("sub/x.safetensors", loaded(pipeline="ui_screen", ui_look="pixel", ui_pixel_lora="sub/x.safetensors"))
        self.assertIn(ui_kit.PIXEL_LORA, loaded(pipeline="ui_kit", ui_look="pixel", source_image="ref.png"))
        self.assertIn("ref.png", loaded(pipeline="ui_kit", source_image="ref.png"))
        self.assertIn("k2-pixel128", loaded(pipeline="ui_icons", pixel_grid=128, ui_items=["key"]))
        chinese = loaded(pipeline="ui_icons", ui_items="金钥匙\niron sword")
        self.assertIn(ui_kit.PIXEL_LORA, chinese)
        self.assertNotIn("k2-pixel", chinese)
        with self.assertRaisesRegex(ValueError, "in English"):
            loaded(pipeline="ui_icons", ui_items="金钥匙", pixel_grid=32)
        screens = [compile_recipe({"mode": "ui", "pipeline": "ui_screen", "prompt": "x", "source_image": s}) for s in ("", "ref.png")]
        self.assertGreater(screens[0]["width"] * screens[0]["height"], 3.8e6)
        self.assertLess(screens[1]["width"] * screens[1]["height"], 2.2e6)
        kit = compile_recipe({"mode": "ui", "pipeline": "ui_kit", "prompt": "bronze", "seed": 9})
        alone = compile_recipe({"mode": "ui", "pipeline": "ui_kit", "prompt": "bronze", "seed": 9, "ui_parts": "slot"})
        self.assertEqual(kit["vram_flush_barriers"], 0)
        self.assertEqual(next(s for s in kit["stages"] if s["part"] == "slot")["graph"], alone["stages"][0]["graph"])
        for wrong in ({"ui_look": "3d"}, {"ui_parts": ["door"]}, {"pipeline": "ui_icons", "pixel_grid": 48}):
            with self.assertRaises(ValueError):
                loaded(**{"pipeline": "ui_kit", **wrong})

    def test_missing_pixel_lora_is_named_before_anything_runs(self) -> None:
        service = self.new_service(data_dir=self.dir / "gpu", models_dir=self.dir / "models", backend="comfyui")
        project = service.create_project("UI", mode="ui")["id"]
        with self.assertRaisesRegex(ValueError, "MOSS Pixel Art"):
            service.run_recipe(project, {"mode": "ui", "pipeline": "ui_kit", "ui_look": "pixel", "prompt": "x", "source_image": ""})
        nested = self.dir / "models" / "loras" / "candidates" / ui_kit.PIXEL_LORA
        nested.parent.mkdir(parents=True)
        nested.write_bytes(b"x")
        self.assertEqual(service.models.find_lora(ui_kit.PIXEL_LORA), f"candidates/{ui_kit.PIXEL_LORA}")

    def test_cli(self) -> None:
        def cli(*args: str) -> tuple[int, dict]:
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                code = cli_main(["--data-dir", str(self.dir / "cli"), "--backend", "fixture", "ui", *args, "--json"])
            return code, json.loads(out.getvalue() or "{}")

        code, kit = cli("--make", "kit", "--look", "pixel", "--prompt-zh", "翡翠边框", "--parts", "button,slot", "--export-dir", str(self.dir / "kit"))
        self.assertEqual((code, kit["qa"]["issues"]), (0, []))
        manifest = json.loads((self.dir / "kit" / ui_kit.MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual((manifest["look"], list(manifest["parts"])), ("pixel", ["button", "slot"]))
        # An exported folder is enough to go on from, also without the project.
        code, redo = cli("--from-kit", str(self.dir / "kit"), "--parts", "slot")
        self.assertEqual((code, redo["extras"]["ui"]["look"], redo["recipe"]["prompt"]), (0, "pixel", "翡翠边框"))
        code, icons = cli("--make", "icons", "--items", "iron sword", "--items", "铁剑")
        self.assertEqual((code, len(icons["extras"]["ui"]["manifest"]["icons"])), (0, 2))
        self.assertEqual(cli("--from-kit", str(self.dir / "kit"))[0], 2)
        self.assertEqual(cli("--make", "screen", "--prompt", "x", "--export-dir", str(self.dir / "s"))[0], 2)


if __name__ == "__main__":
    unittest.main()
