"""Turns drawings of single UI parts into game-ready pieces: cut out, nine-sliced, with button states.

Two looks share the same steps. "painted" pieces are smooth and keep soft edges. "pixel" pieces are first
sampled down to one value per drawn pixel, so every later step works on whole pixels with hard edges.
Pieces are float RGBA arrays (0..1, straight alpha), shape (height, width, 4).
"""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

LOOKS = ("painted", "pixel")
STATES = ("normal", "hover", "pressed", "disabled")
MANIFEST = "ui_kit.json"
ICONS_MANIFEST = "ui_icons.json"
OVERVIEW = "overview.png"

PIXEL_LORA = "civ_3024672_moss_3434941.safetensors"
PIXEL_CELL = 8
KIT_COLORS = 48
SCREEN_COLORS = 96


@dataclass(frozen=True)
class Part:
    """`stretch` names the axes the piece may grow along: "xy", "x", or "" for a fixed size."""

    id: str
    aspect: str
    stretch: str
    has_states: bool
    prompt_zh: str


PARTS: dict[str, Part] = {
    p.id: p
    for p in (
        Part("panel", "1:1", "xy", False, "单个空白的方形游戏窗口边框，四角有装饰，四条边是平直素边，边的中间没有任何装饰，内部平整"),
        Part("title", "3:2", "x", False, "单个空白的横向标题牌，左右两端有对称的装饰，中段是平直素边，牌面平整"),
        Part("button", "3:2", "xy", True, "单个空白的横向长方形按钮，只有一层窄边框，四角有很小的装饰，四条边平直，边框以内整块都是平整的按钮面，颜色比边框醒目"),
        Part("tab", "3:2", "xy", True, "单个空白的横向页签按钮，窄边框，四角小切角，表面平整、颜色较暗"),
        Part("slot", "1:1", "xy", True, "单个空的正方形物品格，只有一层细边框，四角有很小的角饰，边框以内整块都是平整的深色，没有内框"),
        Part("close", "1:1", "", True, "单个小巧的正方形按钮，一层细边框，按钮面上只有一个粗大醒目的叉号 X，叉号居中并占满按钮面，没有其他装饰"),
        Part("bar", "3:2", "x", False, "单个空的横向细长进度条外框，两端有包边，槽内平整的深色"),
    )
}


def parse_parts(value: Any) -> list[str]:
    """Part ids in the kit's own order; nothing chosen means the whole kit."""
    if isinstance(value, str):
        value = value.replace(",", " ").split()
    chosen = [str(v).strip() for v in value or []]
    unknown = [v for v in chosen if v not in PARTS]
    if unknown:
        raise ValueError(f"Unknown UI part: {', '.join(unknown)}. Choose from {', '.join(PARTS)}")
    return [p for p in PARTS if p in chosen] or list(PARTS)


def parse_items(value: Any) -> list[str]:
    lines = value.splitlines() if isinstance(value, str) else list(value or [])
    return [str(line).strip() for line in lines if str(line).strip()]


# --- Prompts ---

_GREENISH = ("绿", "翡翠", "翠", "玉", "森林", "green", "emerald", "jade", "teal", "forest", "lime")
_PIXEL_ZH = "pixel art，像素画，16-bit 复古游戏界面，像素颗粒清晰，硬边，有限配色"


def key_for(description: str, colours: tuple[str, str] | None = None) -> tuple[str, str]:
    """The backdrop must not be a colour of the piece itself."""
    low = description.lower()
    green = any(word in low for word in _GREENISH)
    for colour in colours or ():
        r, g, b = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
        green = green or g > max(r, b) + 24
    return ("纯洋红色", "#FF00FF") if green else ("纯绿色", "#00FF00")


def reference_colours(image_path: Path | str) -> tuple[str, str]:
    """Frame and face colour of a reference screen, as hex.

    Redrawing from a picture, the model paints faces in the backdrop's green unless their colour is spelled out.
    """
    with Image.open(image_path) as im:
        small = im.convert("RGB")
        small.thumbnail((256, 256))
    flat = np.asarray(small).reshape(-1, 3)
    palette = quantize(flat[None], 12)
    shades = _lab(palette)
    nearest = ((_lab(flat)[:, None] - shades[None]) ** 2).sum(axis=2).argmin(axis=1)
    share = np.bincount(nearest, minlength=len(palette)) / len(flat)
    face = int(share.argmax())
    contrast = np.linalg.norm(shades - shades[face], axis=1)
    frame = int((np.power(share, 0.25) * contrast * (5 + np.hypot(shades[:, 1], shades[:, 2]))).argmax())
    return tuple("#{:02X}{:02X}{:02X}".format(*palette[i]) for i in (frame, face))


def has_chinese(text: str) -> bool:
    return re.search(r"[\u3400-\u9fff]", text) is not None


def part_prompt(part_id: str, description: str, look: str, *, from_reference: bool = False, colours: tuple[str, str] | None = None) -> str:
    name, code = key_for(description, colours)
    bits = [_PIXEL_ZH] if look == "pixel" else []
    if from_reference:
        bits.append("参考图中界面的材质和边框样式，重新设计")
    if description.strip():
        bits.append(description.strip())
    bits.append(PARTS[part_id].prompt_zh)
    if colours:
        bits.append(f"边框是 {colours[0]} 色，边框以内的底面是 {colours[1]} 色，物件本身没有{name.removeprefix('纯')}")
    bits.append(f"放在{name} {code} 背景上，四周留出宽阔的空白，没有文字，没有发光，没有投影，完全正面，左右对称，边缘清晰锐利，高品质游戏素材")
    return "，".join(bits)


def screen_prompt(description: str, look: str, *, from_reference: bool = False) -> str:
    bits = [_PIXEL_ZH] if look == "pixel" else []
    if from_reference:
        bits.append("参考图中界面的风格，设计一个新的界面")
    bits.append("正面平视的二维游戏界面设计稿，无透视")
    if description.strip():
        bits.append(description.strip())
    bits.append("左右对称，高品质游戏界面" if look == "pixel" else "边缘清晰锐利，左右对称，高品质游戏界面")
    return "，".join(bits)


def icon_prompt(item: str, description: str) -> str:
    bits = [f"pixel art game item icon of {item}", "single object, centered"]
    if description.strip():
        bits.append(description.strip())
    bits.append("on a flat solid light gray background, thick dark outline, no shadow, no text")
    return ", ".join(bits)


def icon_prompt_zh(item: str, description: str) -> str:
    bits = [f"pixel art，像素画，游戏物品图标，单个{item}，完整居中，四周留出空白"]
    if description.strip():
        bits.append(description.strip())
    bits.append("放在平整的浅灰色纯色背景上，粗深色描边，没有投影，没有文字")
    return "，".join(bits)


# --- Pixel grid ---


def grid_lock(rgb: np.ndarray, cell: int) -> tuple[float, int, int]:
    """How far colour changes keep to one phase of a `cell`-sized grid (1 = no grid), and that phase (y, x)."""
    scores, phases = [], []
    for axis in (0, 1):
        energy = np.abs(np.diff(rgb.astype(np.float32), axis=axis)).max(axis=2).sum(axis=1 - axis)
        usable = len(energy) // cell * cell
        by_phase = energy[:usable].reshape(-1, cell).sum(axis=0) if usable else np.zeros(cell)
        pairs = by_phase + np.roll(by_phase, 1)
        scores.append(float(pairs.max() / pairs.mean()) if pairs.mean() > 0 else 1.0)
        phases.append(int((by_phase.argmax() + 1) % cell))
    return min(scores), phases[0], phases[1]


GRID_LOCKED = 1.5


def sample_grid(rgb: np.ndarray, cell: int, phase_y: int = 0, phase_x: int = 0) -> np.ndarray:
    """One value per drawn pixel: the median of each cell's middle, away from the soft cell borders."""
    height, width = rgb.shape[:2]
    margin = cell // 4
    ys = np.arange(phase_y % cell, height - cell + 1, cell)
    xs = np.arange(phase_x % cell, width - cell + 1, cell)
    inner = np.arange(margin, cell - margin)
    cells = rgb[(ys[:, None] + inner).ravel()][:, (xs[:, None] + inner).ravel()]
    k = len(inner)
    cells = cells.reshape(len(ys), k, len(xs), k, -1).transpose(0, 2, 1, 3, 4).reshape(len(ys), len(xs), k * k, -1)
    return np.median(cells, axis=2).astype(rgb.dtype)


def quantize(rgb: np.ndarray, colors: int) -> np.ndarray:
    """A palette of at most `colors` entries, (n, 3) uint8.

    Colours count by how far apart they look, hardly by area: a small red button must not turn brown because
    most of the picture is grey.
    """
    flat = rgb.reshape(-1, 3).astype(np.uint8)
    exact, exact_counts = np.unique(flat, axis=0, return_counts=True)
    if len(exact) <= colors:
        return exact
    _, inverse = np.unique(exact >> 3, axis=0, return_inverse=True)
    inverse = inverse.ravel()
    counts = np.bincount(inverse, weights=exact_counts)
    shades = np.stack([np.bincount(inverse, weights=exact[:, c] * exact_counts) for c in range(3)], axis=1) / counts[:, None]
    # Single stray pixels are drawing noise, not colours of the design.
    if (counts > 2).sum() > colors:
        shades, counts = shades[counts > 2], counts[counts > 2]
    if len(shades) <= colors:
        return np.unique((shades + 0.5).astype(np.uint8), axis=0)
    lab = _lab(shades)
    samples = np.repeat(lab, np.clip(np.cbrt(counts), 1, 12).astype(int), axis=0).astype(np.float32)
    cv2.setRNGSeed(1)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.1)
    _, _, centres = cv2.kmeans(samples, colors, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    back = cv2.cvtColor(centres[None].astype(np.float32), cv2.COLOR_Lab2RGB)[0]
    return np.unique((np.clip(back, 0, 1) * 255 + 0.5).astype(np.uint8), axis=0)


def _lab(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor((rgb.reshape(1, -1, 3) / 255.0).astype(np.float32), cv2.COLOR_RGB2Lab)[0]


def to_palette(rgb: np.ndarray, palette: np.ndarray) -> np.ndarray:
    colours, inverse = np.unique(rgb.reshape(-1, 3), axis=0, return_inverse=True)
    targets = _lab(palette)
    nearest = np.concatenate([((part[:, None] - targets[None]) ** 2).sum(axis=2).argmin(axis=1) for part in np.array_split(_lab(colours), len(colours) // 4096 + 1)])
    return palette[nearest][inverse.ravel()].reshape(rgb.shape).astype(np.uint8)


# --- Cutting out ---


def key_out(rgb: np.ndarray, *, hard: bool = False) -> np.ndarray:
    """Cuts a part off its flat green or magenta backdrop.

    Opacity comes from how much of a pixel is the backdrop's hue, not from colour distance: dark metal is close
    to dark green in distance but has none of the hue, and a drop shadow on the backdrop is all backdrop.
    """
    a = rgb.astype(np.float32) / 255.0
    rim = 1 if hard else 6
    border = np.concatenate([a[:rim].reshape(-1, 3), a[-rim:].reshape(-1, 3), a[:, :rim].reshape(-1, 3), a[:, -rim:].reshape(-1, 3)])
    key = np.median(border, axis=0)
    high = key > (key.max() + key.min()) / 2
    strength = float(key[high].min() - key[~high].max()) if high.any() and (~high).any() else 0.0
    if strength < 0.2:
        raise ValueError("The part was not drawn on a flat green or magenta backdrop")
    level = np.maximum(a[..., high].min(axis=2), 0.12)
    amount = np.clip((a[..., high].min(axis=2) - a[..., ~high].max(axis=2)) / level / (strength / key[high].min()), 0, 1)
    alpha = 1 - np.clip((amount - 0.12) / 0.68, 0, 1)

    # Only backdrop that reaches the border goes; the same hue inside the piece belongs to it.
    _, labels = cv2.connectedComponents((alpha < 0.98).astype(np.uint8), connectivity=4)
    outside = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    alpha = np.where(np.isin(labels, outside[outside > 0]), alpha, 1.0)
    count, labels, stats, _ = cv2.connectedComponentsWithStats((alpha > 0.5).astype(np.uint8), connectivity=8)
    if count < 2:
        raise ValueError("Nothing was left after removing the backdrop")
    areas = stats[1:, cv2.CC_STAT_AREA]
    keep = np.isin(labels, 1 + np.nonzero(areas > 0.02 * areas.max())[0]).astype(np.uint8)
    reach = 1 if hard else 7
    alpha = np.where(cv2.dilate(keep, np.ones((reach, reach), np.uint8)) > 0, alpha, 0.0)
    if hard:
        alpha = (alpha >= 0.5).astype(np.float32)

    # Tint of the backdrop near the edge is taken down to the piece's own colour.
    near = cv2.dilate((alpha < 0.98).astype(np.uint8), np.ones((3, 3) if hard else (7, 7), np.uint8)) > 0
    cap = a[..., ~high].max(axis=2)
    colour = a.copy()
    for channel in np.nonzero(high)[0]:
        colour[..., channel] = np.where(near, np.minimum(colour[..., channel], cap), colour[..., channel])
    core = alpha >= 0.98
    if not hard and core.any():
        # Soft pixels are a mix with the backdrop. Unmixing is unstable when faint, so they take the nearest solid colour.
        _, nearest = cv2.distanceTransformWithLabels((~core).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        solid = np.zeros((nearest.max() + 1, 3), np.float32)
        solid[nearest[core]] = colour[core]
        colour = np.where(core[..., None], colour, solid[nearest])
    piece = np.dstack([colour, alpha]).astype(np.float32)
    ys, xs = np.nonzero(alpha > 0.5)
    piece = piece[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    piece[piece[..., 3] == 0] = 0
    return piece


def cut_flat(rgb: np.ndarray, tolerance: float = 30.0) -> np.ndarray:
    """What to keep of a small picture drawn on one flat colour. Works on drawn pixels, not on a photo-like picture."""
    a = rgb.astype(np.float32)
    backdrop = np.median(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]), axis=0)
    _, labels = cv2.connectedComponents((np.linalg.norm(a - backdrop, axis=2) < tolerance).astype(np.uint8), connectivity=4)
    outside = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    keep = ~np.isin(labels, outside[outside > 0])
    # The middle of a ring is backdrop too, but only when it has exactly that colour: a grey gem merely comes close.
    exact = (np.abs(a - backdrop).max(axis=2) < 7) & keep
    _, labels, stats, _ = cv2.connectedComponentsWithStats(exact.astype(np.uint8), connectivity=4)
    holes = 1 + np.nonzero(stats[1:, cv2.CC_STAT_AREA] >= max(9, len(a) // 6))[0]
    keep &= ~np.isin(labels, holes)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(keep.astype(np.uint8), connectivity=8)
    if count > 2:
        areas = stats[1:, cv2.CC_STAT_AREA]
        keep = np.isin(labels, 1 + np.nonzero(areas >= max(4, 0.01 * areas.max()))[0])
    return keep


def mirror(piece: np.ndarray) -> np.ndarray:
    """Left half reflected onto the right. Top and bottom stay as drawn: light falls from above."""
    width = piece.shape[1]
    out = piece.copy()
    out[:, width - width // 2 :] = piece[:, : width // 2][:, ::-1]
    return out


# --- Nine-slice ---


def _keyed_face(rgb: np.ndarray, piece_alpha: np.ndarray) -> bool:
    """Whether the middle of the piece came out hollow or in the backdrop's colour."""
    a = rgb.astype(np.float32) / 255.0
    key = np.median(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]), axis=0)
    high = key > (key.max() + key.min()) / 2
    tinted = a[..., high].min(axis=2) - a[..., ~high].max(axis=2) > 0.35
    ys, xs = np.nonzero(~tinted)
    if len(ys) == 0:
        return True
    top, left = (ys.min() + ys.max() + 1 - piece_alpha.shape[0]) // 2, (xs.min() + xs.max() + 1 - piece_alpha.shape[1]) // 2
    height, width = piece_alpha.shape
    inner = tinted[max(0, top + height // 4) : top + height - height // 4, max(0, left + width // 4) : left + width - width // 4]
    return float(inner.mean()) > 0.05 or float((piece_alpha[height // 4 : height - height // 4, width // 4 : width - width // 4] < 0.5).mean()) > 0.05


def _activity(piece: np.ndarray, hard: bool) -> np.ndarray:
    """How much each column differs from its neighbours. Ornaments score high, slow lighting near zero."""
    p = np.dstack([piece[..., :3] * piece[..., 3:], piece[..., 3]]).astype(np.float32)
    height, n = p.shape[:2]

    def change(q: np.ndarray, step: int, rank: int) -> np.ndarray:
        moved = np.ones((height, n), np.float32)
        moved[:, step:-step] = np.abs(q[:, 2 * step :] - q[:, : -2 * step]).max(axis=2)
        rank = min(rank, height)
        return np.partition(moved, -rank, axis=0)[-rank]

    if hard:
        # Nicks and scratches in a drawn frame are a few pixels of colour; an ornament also moves the outline.
        soft = cv2.blur(p, (3, 1), borderType=cv2.BORDER_REPLICATE)
        line = np.maximum(change(soft[..., :3], 2, min(8, max(3, height // 8))), change(p[..., 3:], 2, 2))
        reach = 1
    else:
        reach = max(3, n // 150)
        line = change(cv2.GaussianBlur(p, (0, 0), max(1.5, n / 400), borderType=cv2.BORDER_REFLECT), reach, 8)
    return np.array([line[max(0, i - reach) : i + reach + 1].max() for i in range(n)])


def plain_run(piece: np.ndarray, *, hard: bool = False) -> tuple[int, int] | None:
    """Columns that may be repeated: the plain run through the middle, or the widest one left of a middle ornament."""
    calm = _activity(piece, hard) <= (0.2 if hard else 0.16)
    n = len(calm)
    middle = n // 2
    if calm[middle]:
        left = right = middle
        while left > 0 and calm[left - 1]:
            left -= 1
        while right < n - 1 and calm[right + 1]:
            right += 1
        left = max(left, n - 1 - right)
        return left, n - left
    best = (0, 0)
    start = None
    for i in range(middle + 1):
        if i < middle and calm[i]:
            start = i if start is None else start
        elif start is not None:
            best = max(best, (i - start, start))
            start = None
    if best[0] < max(3 if hard else 8, n * 0.03):
        return None
    return best[1], best[1] + best[0]


def _collapse(piece: np.ndarray, run: tuple[int, int], *, hard: bool) -> tuple[np.ndarray, int]:
    """Replaces everything between the corners by one repeated line; returns the corner width too."""
    n = piece.shape[1]
    left, right = run
    line = np.median(np.concatenate([piece[:, left:right], piece[:, n - right : n - left]], axis=1), axis=1, keepdims=True)
    if hard:
        # A real column, not a mix of several, so that dithering and hard edges survive.
        columns = piece[:, left:right]
        line = columns[:, [int(np.abs(columns - line).sum(axis=(0, 2)).argmin())]]
        corner, centre = left, 2
    else:
        corner, centre = left + min(n // 16, (right - left) // 2), 16
    a, b = piece[:, :corner].copy(), piece[:, n - corner :].copy()
    blend = corner - left
    if blend > 0:
        # Lighting along an edge must arrive at the repeated line without a visible step.
        t = np.linspace(0, 1, blend, dtype=np.float32)[None, :, None]
        t = t * t * (3 - 2 * t)
        a[:, -blend:] = a[:, -blend:] * (1 - t) + line * t
        back = t[:, ::-1]
        b[:, :blend] = b[:, :blend] * (1 - back) + line * back
    return np.concatenate([a, np.repeat(line, centre, axis=1), b], axis=1), corner


def nine_slice(piece: np.ndarray, axes: str, *, hard: bool = False) -> tuple[np.ndarray, dict[str, int], list[str]]:
    """Shrinks the piece to its corners and one repeatable middle.

    Returns the piece, its margins, and the axes that turned out to have no plain run to repeat.
    """
    out = piece
    margins = {"left": 0, "right": 0, "top": 0, "bottom": 0}
    missing: list[str] = []
    if "x" in axes:
        run = plain_run(piece, hard=hard)
        if run is None:
            missing.append("x")
        else:
            out, corner = _collapse(out, run, hard=hard)
            margins["left"] = margins["right"] = corner
    if "y" in axes:
        run = plain_run(piece.transpose(1, 0, 2), hard=hard)
        if run is None:
            missing.append("y")
        else:
            turned, corner = _collapse(out.transpose(1, 0, 2), run, hard=hard)
            out = turned.transpose(1, 0, 2)
            margins["top"] = margins["bottom"] = corner
    return out, margins, missing


def stretch(piece: np.ndarray, margins: dict[str, int], width: int, height: int) -> np.ndarray:
    """Rebuilds a sliced piece at another size, as a game engine does. An axis without margins keeps its size."""

    def lines(size: int, start: int, end: int, wanted: int) -> np.ndarray:
        if start + end == 0:
            return np.arange(size)
        middle = max(1, wanted - start - end)
        return np.concatenate([np.arange(start), np.full(middle, start + (size - start - end) // 2), np.arange(size - end, size)])

    rows = lines(piece.shape[0], margins["top"], margins["bottom"], height)
    columns = lines(piece.shape[1], margins["left"], margins["right"], width)
    return piece[rows][:, columns]


# --- States ---


def with_state(piece: np.ndarray, state: str) -> np.ndarray:
    """The same piece in another state. Only colours change, so size and outline stay identical."""
    rgb, alpha = piece[..., :3], piece[..., 3:]
    grey = (rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    if state == "hover":
        rgb = np.power(rgb, 0.82) * 1.16 + 0.015
    elif state == "pressed":
        rgb = rgb * 0.74
    elif state == "disabled":
        rgb = (grey + (rgb - grey) * 0.12) * 0.55 + 0.06
    elif state != "normal":
        raise ValueError(f"Unknown state: {state}")
    return np.concatenate([np.clip(rgb, 0, 1) * (alpha > 0), alpha], axis=2)


# --- Files ---


def to_image(piece: np.ndarray) -> Image.Image:
    return Image.fromarray((np.clip(piece, 0, 1) * 255 + 0.5).astype(np.uint8), mode="RGBA")


def load_piece(path: Path | str) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGBA"), np.float32) / 255.0


def cut_part(image_path: Path | str, part_id: str, look: str) -> dict[str, Any]:
    """One drawing to one sliced piece, before colours are shared across the kit."""
    part, hard = PARTS[part_id], look == "pixel"
    with Image.open(image_path) as im:
        rgb = np.asarray(im.convert("RGB"))
    warnings: list[str] = []
    if hard:
        lock, phase_y, phase_x = grid_lock(rgb, PIXEL_CELL)
        if lock < GRID_LOCKED:
            warnings.append(f"{part_id}: the drawing does not keep to its pixel grid ({lock:.1f})")
            phase_y = phase_x = 0
        rgb = sample_grid(rgb, PIXEL_CELL, phase_y, phase_x)
    touches = key_out(rgb, hard=hard)
    if touches.shape[0] >= rgb.shape[0] or touches.shape[1] >= rgb.shape[1]:
        warnings.append(f"{part_id}: the piece runs off the picture, so it may be cut off")
    piece = mirror(touches)
    sliced, margins, missing = nine_slice(piece, part.stretch, hard=hard)
    axes = "".join(a for a in part.stretch if a not in missing)
    if missing:
        warnings.append(f"{part_id}: no plain edge to repeat along {' and '.join(missing)}, so it keeps that size")
    return {"piece": sliced, "margins": margins, "stretch": axes, "fixed_axes": missing, "off_grid": hard and lock < GRID_LOCKED, "keyed_face": _keyed_face(rgb, touches[..., 3]), "drawn_size": [piece.shape[1], piece.shape[0]], "warnings": warnings}


def write_kit(
    cuts: dict[str, dict[str, Any]],
    output_dir: Path | str,
    *,
    look: str,
    base_dir: Path | str | None = None,
    max_colors: int = KIT_COLORS,
    description: str = "",
) -> dict[str, Any]:
    """Writes the pieces, their states, an overview and the manifest. Parts not in `cuts` are taken over from `base_dir`."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    base: dict[str, Any] = {"parts": {}, "palette": []}
    if base_dir:
        base = json.loads((Path(base_dir) / MANIFEST).read_text(encoding="utf-8"))
        if base["look"] != look:
            raise ValueError("A part can only be redone in the look of its kit")

    palette = np.array([[int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in base["palette"]], np.uint8).reshape(-1, 3)
    if look == "pixel" and len(palette) == 0:
        solid = [(cut["piece"][cut["piece"][..., 3] > 0][:, :3] * 255 + 0.5).astype(np.uint8) for cut in cuts.values()]
        # Every part counts the same; otherwise the large panel would take most of the palette.
        most = max(len(c) for c in solid)
        palette = quantize(np.concatenate([np.resize(c, (most, 3)) for c in solid]), max_colors)

    parts: dict[str, Any] = {}
    for part_id in PARTS:
        if part_id not in cuts:
            if part_id in base["parts"]:
                entry = base["parts"][part_id]
                for name in {entry["file"], *entry["states"].values()}:
                    shutil.copy2(Path(base_dir or ".") / name, out / name)
                parts[part_id] = entry
            continue
        cut = cuts[part_id]
        piece = cut["piece"]
        if look == "pixel":
            colours = to_palette((piece[..., :3] * 255 + 0.5).astype(np.uint8), palette) / 255.0
            piece = np.dstack([colours * (piece[..., 3:] > 0), piece[..., 3]]).astype(np.float32)
        files: dict[str, str] = {}
        for state in STATES if PARTS[part_id].has_states else ("normal",):
            name = f"{part_id}.png" if state == "normal" else f"{part_id}_{state}.png"
            to_image(with_state(piece, state)).save(out / name)
            files[state] = name
        parts[part_id] = {
            "file": files["normal"],
            "states": files,
            "size": [piece.shape[1], piece.shape[0]],
            "stretch": cut["stretch"],
            "margins": cut["margins"],
            "drawn_size": cut["drawn_size"],
            "warnings": cut["warnings"],
            "keyed_face": cut["keyed_face"],
        }
    manifest = {
        "schema_version": 1,
        "generator": "silent-cartographer",
        "look": look,
        "description": description,
        "states": list(STATES),
        "palette": [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in palette] if look == "pixel" else [],
        "overview": OVERVIEW,
        "parts": parts,
    }
    overview(out, manifest).save(out / OVERVIEW)
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def overview(folder: Path, manifest: dict[str, Any]) -> Image.Image:
    """All pieces and states at the size they were drawn, on transparency."""
    pixel = manifest["look"] == "pixel"
    gap = 8 if pixel else 48
    pieces: list[Image.Image] = []
    for entry in manifest["parts"].values():
        width, height = entry["drawn_size"]
        pieces += [to_image(stretch(load_piece(folder / name), entry["margins"], width, height)) for name in entry["states"].values()]
    limit = max(max(im.width for im in pieces) * 2 + gap, 320 if pixel else 2560)
    lines: list[list[Image.Image]] = [[]]
    for im in pieces:
        if lines[-1] and sum(x.width + gap for x in lines[-1]) + im.width > limit:
            lines.append([])
        lines[-1].append(im)
    total_w = max(sum(im.width + gap for im in line) for line in lines) + gap
    total_h = sum(max(im.height for im in line) + gap for line in lines) + gap
    sheet = Image.new("RGBA", (total_w, total_h))
    y = gap
    for line in lines:
        x = gap
        for im in line:
            sheet.paste(im, (x, y))
            x += im.width + gap
        y += max(im.height for im in line) + gap
    return sheet.resize((sheet.width * 4, sheet.height * 4), Image.Resampling.NEAREST) if pixel else sheet


def write_icons(sprites: list[tuple[str, Path]], output_dir: Path | str, *, grid: int) -> dict[str, Any]:
    """Collects finished sprites as one set: numbered files, an overview and a manifest that names them."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    icons, images = [], []
    for i, (item, path) in enumerate(sprites, 1):
        name = f"icon_{i:02d}.png"
        shutil.copy2(path, out / name)
        with Image.open(path) as im:
            images.append(im.convert("RGBA"))
        icons.append({"item": item, "file": name})
    columns = min(6, max(1, int(np.ceil(np.sqrt(len(images))))))
    gap = grid // 8
    rows = -(-len(images) // columns)
    sheet = Image.new("RGBA", (columns * (grid + gap) + gap, rows * (grid + gap) + gap))
    for i, im in enumerate(images):
        sheet.paste(im, (gap + i % columns * (grid + gap), gap + i // columns * (grid + gap)))
    sheet.resize((sheet.width * 4, sheet.height * 4), Image.Resampling.NEAREST).save(out / OVERVIEW)
    manifest = {"schema_version": 1, "generator": "silent-cartographer", "look": "pixel", "size": [grid, grid], "overview": OVERVIEW, "icons": icons}
    (out / ICONS_MANIFEST).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def snap_screen(image_path: Path | str, output_dir: Path | str, *, max_colors: int = SCREEN_COLORS) -> dict[str, Any]:
    """Cleans a pixel-look screen: one colour per drawn pixel, a limited palette, and a copy at its true small size."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    with Image.open(image_path) as im:
        rgb = np.asarray(im.convert("RGB"))
    lock, phase_y, phase_x = grid_lock(rgb, PIXEL_CELL)
    if lock < GRID_LOCKED:
        return {"locked": False, "lock": round(lock, 2), "path": str(image_path)}
    small = sample_grid(rgb, PIXEL_CELL, phase_y, phase_x)
    small = to_palette(small, quantize(small, max_colors))
    true_size = Image.fromarray(small)
    true_path, path = out / "screen_true_size.png", out / "screen.png"
    true_size.save(true_path)
    true_size.resize((true_size.width * PIXEL_CELL, true_size.height * PIXEL_CELL), Image.Resampling.NEAREST).save(path)
    return {
        "locked": True,
        "lock": round(lock, 2),
        "path": str(path),
        "true_size_path": str(true_path),
        "true_size": list(true_size.size),
        "color_count": int(len(np.unique(small.reshape(-1, 3), axis=0))),
    }


def check_kit(folder: Path | str) -> dict[str, Any]:
    """Measures what a game needs from the written files: outlines, corners, backdrop left over, hard edges."""
    root = Path(folder)
    manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    issues: list[str] = []
    warnings: list[str] = []
    fringe = soft = 0
    for part_id, entry in manifest["parts"].items():
        warnings.extend(entry["warnings"])
        if entry.get("keyed_face"):
            issues.append(f"{part_id}: the face is hollow or has the colour of the backdrop")
        normal = load_piece(root / entry["file"])
        for state, name in entry["states"].items():
            other = load_piece(root / name)
            if other.shape != normal.shape or not np.array_equal(other[..., 3], normal[..., 3]):
                issues.append(f"{part_id}: state {state} does not have the outline of the normal state")
        m = entry["margins"]
        grown = stretch(normal, m, normal.shape[1] * 3, normal.shape[0] * 2)
        top, left = m["top"] or normal.shape[0], m["left"] or normal.shape[1]
        if not np.array_equal(grown[:top, :left], normal[:top, :left]):
            issues.append(f"{part_id}: corners change when the piece is stretched")
        # The purest backdrop hues only: green or magenta that belongs to the design is never this saturated at the rim.
        edge = cv2.dilate((normal[..., 3] < 0.98).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        r, g, b = (normal[..., i] for i in range(3))
        fringe += int((edge & (normal[..., 3] > 0.1) & ((g - np.maximum(r, b) > 0.35) | (np.minimum(r, b) - g > 0.35))).sum())
        soft += int(((normal[..., 3] > 0) & (normal[..., 3] < 1)).sum())
    if fringe:
        issues.append(f"{fringe} edge pixels still show the backdrop colour")
    if manifest["look"] == "pixel" and soft:
        issues.append(f"{soft} semi-transparent pixels in a pixel-look kit")
    return {"issues": issues, "warnings": warnings, "parts": len(manifest["parts"]), "backdrop_pixels": fringe, "semi_transparent_pixels": soft}


# --- Demo drawings (no GPU) ---


def demo_part(part_id: str, width: int, height: int, look: str, key: str, colours: tuple[tuple[int, int, int], ...]) -> Image.Image:
    """A plain drawing of a part on its backdrop, so that the demo runs through the real cutting code."""
    unit = PIXEL_CELL if look == "pixel" else 1
    w, h = width // unit, height // unit
    scale = w / 156 if look == "pixel" else width / 156
    metal, face, _ = colours
    u = max(1, round(scale))
    img = Image.new("RGB", (w, h), key)
    draw = ImageDraw.Draw(img)
    half_w = int(w * 0.36)
    half_h = {"panel": 0.36, "slot": 0.3, "close": 0.24, "title": 0.12, "button": 0.16, "tab": 0.13, "bar": 0.07}[part_id] * h
    if part_id in ("slot", "close"):
        half_w = int(half_h)
    box = [w // 2 - half_w, int(h // 2 - half_h), w // 2 + half_w, int(h // 2 + half_h)]
    dark = tuple(c // 3 for c in face)
    draw.rectangle(box, fill=metal)
    draw.rectangle([box[0] + 3 * u, box[1] + 3 * u, box[2] - 3 * u, box[3] - 3 * u], fill=face if part_id in ("button", "close") else dark)
    size = 6 * u
    for x in (box[0], box[2] - size):
        for y in (box[1], box[3] - size):
            draw.rectangle([x, y, x + size, y + size], fill=tuple(min(255, c + 50) for c in metal))
            draw.rectangle([x + 2 * u, y + 2 * u, x + size - 2 * u, y + size - 2 * u], fill=dark)
    if part_id == "close":
        reach = int(half_h * 0.45)
        for sign in (1, -1):
            draw.line([w // 2 - reach, h // 2 - reach * sign, w // 2 + reach, h // 2 + reach * sign], fill=metal, width=3 * u)
    return img.resize((w * unit, h * unit), Image.Resampling.NEAREST) if unit > 1 else img
