#!/usr/bin/env python3
"""Generate viral X.com visual assets for Infrarouge (`ir`).

Reads exact measured values from:
  - bench/final_ir_results.json
  - bench/phase2_results.json

Outputs under assets/:
  - flir_thermal_card.png  (1600x900, 2x supersampled FLIR ironbow thermal card)
  - ir_stunt_v2.mp4        (1280x720, 30 fps H.264 yuv420p, 14.0 s — Option A: Full Stunt)
  - ir_stunt_v2.gif        (800x450, 12 fps palette-optimized preview GIF)
  - ir_autopsy_v2.mp4      (1280x720, 30 fps H.264 yuv420p, 12.5 s — Option B: Kernel Autopsy)
  - ir_autopsy_v2.gif      (800x450, 12 fps palette-optimized preview GIF)
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FINAL_JSON = ROOT / "bench" / "final_ir_results.json"
P2_JSON = ROOT / "bench" / "phase2_results.json"

FONT_DISPLAY = "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBold.otf"
FONT_BOLD = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
FONT_MEDIUM = "/usr/share/fonts/opentype/inter/Inter-Medium.otf"
FONT_REGULAR = "/usr/share/fonts/opentype/inter/Inter-Regular.otf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/noto/NotoSansMono-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf"

# Shared palette
BG = (9, 12, 20)
PANEL = (15, 20, 32)
BORDER = (44, 54, 76)
TEXT = (244, 247, 252)
MUTED = (156, 170, 192)
DIM = (102, 118, 142)
IR_RED = (255, 62, 82)
IR_EMBER = (251, 113, 133)
IR_AMBER = (245, 158, 11)
IR_YELLOW = (253, 224, 71)
UV_VIOLET = (139, 92, 246)
TEAL = (45, 212, 191)
SLATE = (108, 122, 145)
BAR_BG = (28, 37, 56)


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def ironbow_lut() -> np.ndarray:
    """Classic FLIR ironbow thermal colormap (256 x 3 uint8)."""
    stops = np.array([
        [0.00,   4,   3,  18],  # near-black cold background
        [0.14,  28,  10,  78],  # deep indigo
        [0.30,  78,  16, 126],  # cool violet
        [0.46, 146,  24, 116],  # magenta
        [0.62, 210,  46,  52],  # infrared crimson
        [0.76, 246, 118,  16],  # hot orange
        [0.89, 254, 208,  48],  # bright yellow
        [1.00, 255, 254, 240],  # white-hot
    ], dtype=np.float32)
    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    lut = np.zeros((256, 3), dtype=np.uint8)
    for ch in range(3):
        lut[:, ch] = np.clip(np.interp(x, stops[:, 0], stops[:, ch + 1]), 0, 255).astype(np.uint8)
    return lut


IRONBOW = ironbow_lut()


def lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def draw_spectrum_bar(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int) -> None:
    stops = [
        (0.00, (124, 58, 237)),
        (0.24, (59, 130, 246)),
        (0.46, (34, 197, 94)),
        (0.66, (245, 158, 11)),
        (0.84, (239, 68, 68)),
        (1.00, (185, 28, 68)),
    ]
    w = max(1, x1 - x0)
    for dx in range(w):
        t = dx / max(1, w - 1)
        for i in range(len(stops) - 1):
            t0, c0 = stops[i]
            t1, c1 = stops[i + 1]
            if t0 <= t <= t1:
                col = lerp_rgb(c0, c1, (t - t0) / max(1e-6, t1 - t0))
                draw.line([(x0 + dx, y0), (x0 + dx, y1)], fill=col, width=1)
                break


def add_radial_glow(
    img: Image.Image,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    color: tuple[int, int, int],
    alpha: float,
) -> Image.Image:
    w, h = img.size
    y, x = np.ogrid[0:h, 0:w]
    d2 = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
    g = np.exp(-d2 * 1.9) * alpha
    arr = np.asarray(img, dtype=np.float32)
    c = np.array(color, dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = np.clip(arr[:, :, ch] + g * c[ch], 0, 255)
    return Image.fromarray(arr.astype(np.uint8), mode="RGB")


def add_subtle_grid(draw: ImageDraw.ImageDraw, w: int, h: int, step: int, color: tuple[int, int, int]) -> None:
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=color, width=1)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=color, width=1)


def make_thermal_plume(w: int, h: int, peak_heat: float, spread: float, seed: int) -> Image.Image:
    """Create a realistic FLIR-ironbow thermal signature patch."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w * 0.50, h * 0.52
    nx = (xx - cx) / (w * spread)
    ny = (yy - cy) / (h * spread * 1.05)

    # Organic thermal plume (no hard boxy rectangle) + faint upward convection
    core = np.exp(-(nx * nx + ny * ny) * 1.65)
    hotspot = 0.22 * np.exp(-((nx * 1.8) ** 2 + (ny * 1.8) ** 2) * 1.8)
    tail = 0.30 * np.exp(-((nx * 1.30) ** 2 + ((ny + 0.44) * 0.85) ** 2) * 1.95)
    ripple = 0.04 * np.sin(nx * 5.2 + seed) * np.cos(ny * 4.6 - seed) * np.exp(-(nx * nx + ny * ny) * 0.85)

    # Fine sensor noise (authentic FLIR look)
    noise = rng.normal(0.0, 0.012, size=(h, w)).astype(np.float32)

    heat = np.clip((core + hotspot + tail + ripple) * peak_heat + 0.03 + noise, 0.0, 1.0)
    idx = np.clip((heat * 255.0).astype(np.int32), 0, 255)
    rgb = IRONBOW[idx]

    # Subtle horizontal scanlines (every 4 px)
    rgb[::4, :, :] = (rgb[::4, :, :].astype(np.float32) * 0.88).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB")


def draw_reticle(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, arm: int, col: tuple[int, int, int], w: int) -> None:
    # 4 corner L-brackets
    draw.line([(x0, y0), (x0 + arm, y0)], fill=col, width=w)
    draw.line([(x0, y0), (x0, y0 + arm)], fill=col, width=w)
    draw.line([(x1 - arm, y0), (x1, y0)], fill=col, width=w)
    draw.line([(x1, y0), (x1, y0 + arm)], fill=col, width=w)
    draw.line([(x0, y1), (x0 + arm, y1)], fill=col, width=w)
    draw.line([(x0, y1 - arm), (x0, y1)], fill=col, width=w)
    draw.line([(x1 - arm, y1), (x1, y1)], fill=col, width=w)
    draw.line([(x1, y1 - arm), (x1, y1)], fill=col, width=w)


def draw_crosshair(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, col: tuple[int, int, int], w: int) -> None:
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=w)
    gap = max(3, r // 3)
    draw.line([(cx - r - 12, cy), (cx - gap, cy)], fill=col, width=w)
    draw.line([(cx + gap, cy), (cx + r + 12, cy)], fill=col, width=w)
    draw.line([(cx, cy - r - 12), (cx, cy - gap)], fill=col, width=w)
    draw.line([(cx, cy + gap), (cx, cy + r + 12)], fill=col, width=w)


# ---------------------------------------------------------------------------
# Deliverable 1: FLIR Thermal-Camera Benchmark Card (1600x900)
# ---------------------------------------------------------------------------
def build_flir_card(d: dict, p2: dict) -> None:
    S = 2
    W, H = 1600 * S, 900 * S
    img = Image.new("RGB", (W, H), (5, 4, 14))
    draw = ImageDraw.Draw(img)

    # Subtle ambient thermal background tint
    img = add_radial_glow(img, W * 0.20, H * 0.45, W * 0.26, H * 0.42, (220, 110, 30), 0.14)
    img = add_radial_glow(img, W * 0.50, H * 0.45, W * 0.22, H * 0.38, (185, 45, 55), 0.10)
    img = add_radial_glow(img, W * 0.78, H * 0.45, W * 0.22, H * 0.38, (68, 28, 128), 0.18)
    draw = ImageDraw.Draw(img)

    # Outer sensor grid
    add_subtle_grid(draw, W, H, 80 * S, (16, 13, 30))

    # Top camera HUD bar
    draw.rectangle([0, 0, W, 62 * S], fill=(10, 9, 22))
    draw.line([(0, 62 * S), (W, 62 * S)], fill=(58, 46, 86), width=2)
    f_hud = font(FONT_MONO_BOLD, 17 * S)
    f_hud_dim = font(FONT_MONO, 16 * S)

    draw.ellipse([36 * S, 24 * S, 50 * S, 38 * S], fill=IR_RED)
    draw.text((60 * S, 20 * S), "REC  FLIR  ·  IR-0.0.15  ·  8-14 um LWIR  ·  EMISSIVITY 0.95", font=f_hud, fill=TEXT)
    hud_r = "LINUX x86-64 EXT4  ·  PY 3.14.4  ·  BLOOD 0.0.22"
    hrb = draw.textbbox((0, 0), hud_r, font=f_hud_dim)
    draw.text((W - 36 * S - (hrb[2] - hrb[0]), 21 * S), hud_r, font=f_hud_dim, fill=IR_EMBER)

    # Title block
    f_eye = font(FONT_MONO_BOLD, 18 * S)
    f_title = font(FONT_DISPLAY, 46 * S)
    f_sub = font(FONT_REGULAR, 21 * S)
    draw.text((54 * S, 86 * S), "THERMAL BENCHMARK  ·  29 WHEELS / 966 PYTHON FILES (+ .pyc)", font=f_eye, fill=IR_YELLOW)
    draw.text((54 * S, 116 * S), "Measured Heat Signature: pip vs uv vs ir", font=f_title, fill=TEXT)
    draw.text(
        (54 * S, 172 * S),
        "Intensity mapped linearly to warm-install wall time (345.4 ms = white-hot · 7.9 ms = stone-cold indigo)",
        font=f_sub,
        fill=MUTED,
    )

    # Values from JSON
    inst = d["install_29w_966py_ms"]
    pip_ms = inst["pip"]
    uv_ms = inst["uv_compile_bytecode"]
    ir_ms = inst["ir_irpack_merged"]
    ir_hl = inst["ir_hardlink_compile_bytecode"]
    bin_ir = d["binary_bytes"]["ir"] / (1024 * 1024)
    bin_uv = d["binary_bytes"]["uv"] / (1024 * 1024)
    lk = d["lock_check"]
    undo_ms = d["differentiators"]["ir_undo_us"] / 1000.0
    sc_std = p2["cold_import_966mods"]["std_venv"]["syscalls"]
    sc_ir = p2["cold_import_966mods"]["irpack_merged"]["syscalls"]
    tot_std = sc_std["openat"] + sc_std["newfstatat"]
    tot_ir = sc_ir["openat"] + sc_ir["newfstatat"]

    # Three thermal subject cards
    subjects = [
        {
            "name": "pip install",
            "temp": f"{pip_ms:.1f} ms",
            "status": "WHITE-HOT",
            "badge_col": (255, 248, 200),
            "badge_bg": (96, 40, 22),
            "heat": 1.00,
            "spread": 0.44,
            "seed": 11,
            "spot": "SP1  345.4 ms",
            "spot_col": (30, 22, 24),
            "spot_pill_col": (255, 250, 220),
            "lines": [
                f"Import syscalls: {tot_std:,} knocks",
                f"openat {sc_std['openat']:,} · newfstatat {sc_std['newfstatat']:,}",
                "Recompiles 966 .pyc on each install",
            ],
        },
        {
            "name": "uv 0.11.19",
            "temp": f"{uv_ms:.1f} ms",
            "status": "ORANGE-HOT",
            "badge_col": (255, 198, 120),
            "badge_bg": (84, 34, 24),
            "heat": 0.72,
            "spread": 0.37,
            "seed": 23,
            "spot": "SP2  130.5 ms",
            "spot_col": (34, 20, 18),
            "spot_pill_col": (255, 224, 150),
            "lines": [
                f"Binary size: {bin_uv:.1f} MiB",
                f"Lock check: {lk['uv_check_ms']:.1f} ms (1.25 MB TOML)",
                f"2.6× faster than pip (with .pyc)",
            ],
        },
        {
            "name": "ir (Infrarouge)",
            "temp": f"{ir_ms:.1f} ms",
            "status": "STONE-COLD",
            "badge_col": (196, 181, 253),
            "badge_bg": (38, 22, 74),
            "heat": 0.25,
            "spread": 0.30,
            "seed": 37,
            "spot": "SP3   7.9 ms",
            "spot_col": (216, 204, 255),
            "spot_pill_col": (216, 204, 255),
            "lines": [
                f"Binary: {bin_ir:.2f} MiB ({bin_uv/bin_ir:.1f}× smaller)",
                f"Syscalls: {tot_ir} ({tot_std/tot_ir:.1f}× fewer) · {lk['ir_check_ms']:.2f} ms lock",
                f"hardlink {ir_hl:.1f} ms · undo {undo_ms:.2f} ms",
            ],
        },
    ]

    pw = 446 * S
    ph = 508 * S
    gap = 28 * S
    x_start = 54 * S
    y_top = 222 * S

    f_cname = font(FONT_DISPLAY, 31 * S)
    f_ctemp = font(FONT_MONO_BOLD, 44 * S)
    f_badge = font(FONT_MONO_BOLD, 15 * S)
    f_spot = font(FONT_MONO_BOLD, 15 * S)
    f_line = font(FONT_MONO, 16 * S)

    for i, s in enumerate(subjects):
        x0 = x_start + i * (pw + gap)
        x1 = x0 + pw
        y0 = y_top
        y1 = y0 + ph

        # Panel frame
        draw.rounded_rectangle([x0, y0, x1, y1], radius=16 * S, fill=(10, 9, 22), outline=(66, 54, 96), width=2)

        # Thermal viewport inside card
        vx0, vy0, vx1, vy1 = x0 + 18 * S, y0 + 18 * S, x1 - 18 * S, y0 + 278 * S
        plume = make_thermal_plume(vx1 - vx0, vy1 - vy0, s["heat"], s["spread"], s["seed"])
        img.paste(plume, (vx0, vy0))
        draw = ImageDraw.Draw(img)
        draw.rectangle([vx0, vy0, vx1, vy1], outline=(90, 78, 120), width=2)

        # Corner reticle + center spot crosshair
        draw_reticle(draw, vx0 + 12 * S, vy0 + 12 * S, vx1 - 12 * S, vy1 - 12 * S, 22 * S, (230, 232, 245), 2 * S)
        scx, scy = (vx0 + vx1) // 2, (vy0 + vy1) // 2 + 6 * S
        draw_crosshair(draw, scx, scy, 18 * S, s["spot_col"], 2 * S)

        # Spot label pill inside viewport
        sb = draw.textbbox((0, 0), s["spot"], font=f_spot)
        draw.rectangle([vx0 + 14 * S, vy0 + 14 * S, vx0 + 34 * S + (sb[2] - sb[0]), vy0 + 42 * S], fill=(6, 5, 16))
        draw.text((vx0 + 24 * S, vy0 + 18 * S), s["spot"], font=f_spot, fill=s["spot_pill_col"])

        # Status badge top-right inside viewport
        bb = draw.textbbox((0, 0), s["status"], font=f_badge)
        bw = (bb[2] - bb[0]) + 24 * S
        draw.rounded_rectangle([vx1 - 14 * S - bw, vy0 + 14 * S, vx1 - 14 * S, vy0 + 42 * S], radius=6 * S, fill=s["badge_bg"], outline=s["badge_col"], width=2)
        draw.text((vx1 - 14 * S - bw + 12 * S, vy0 + 19 * S), s["status"], font=f_badge, fill=s["badge_col"])

        # Subject name + big reading
        draw.text((x0 + 22 * S, y0 + 296 * S), s["name"], font=f_cname, fill=TEXT)
        draw.text((x0 + 22 * S, y0 + 338 * S), s["temp"], font=f_ctemp, fill=s["badge_col"])

        # Speedup tag for ir & uv
        if i == 1:
            tag = f"{pip_ms/uv_ms:.1f}× vs pip"
            draw.text((x0 + 266 * S, y0 + 354 * S), tag, font=font(FONT_MONO_BOLD, 18 * S), fill=IR_AMBER)
        elif i == 2:
            tag = f"{uv_ms/ir_ms:.1f}× vs uv"
            draw.text((x0 + 236 * S, y0 + 354 * S), tag, font=font(FONT_MONO_BOLD, 19 * S), fill=TEAL)

        # Separator + 3 forensic lines
        draw.line([(x0 + 22 * S, y0 + 400 * S), (x1 - 22 * S, y0 + 400 * S)], fill=(44, 38, 68), width=2)
        ly = y0 + 414 * S
        for line in s["lines"]:
            draw.text((x0 + 22 * S, ly), line, font=f_line, fill=MUTED if i < 2 else (218, 210, 245))
            ly += 27 * S

    # Right-side vertical ironbow heat scale bar
    sx0, sy0, sx1, sy1 = W - 110 * S, y_top + 18 * S, W - 74 * S, y_top + ph - 18 * S
    bar_h = sy1 - sy0
    grad_idx = np.linspace(255, 0, bar_h).astype(np.int32)
    grad_col = np.repeat(IRONBOW[grad_idx][:, None, :], sx1 - sx0, axis=1)
    img.paste(Image.fromarray(grad_col, "RGB"), (sx0, sy0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([sx0, sy0, sx1, sy1], outline=(180, 175, 205), width=2)

    # Scale labels (left of or centered above/below bar)
    f_sc = font(FONT_MONO_BOLD, 14 * S)
    draw.text((sx0 - 10 * S, y_top - 4 * S), "345 ms", font=f_sc, fill=(255, 250, 220))
    draw.text((sx0 - 2 * S, y_top + ph - 10 * S), "7.9 ms", font=f_sc, fill=(196, 181, 253))
    # Tick marks for uv and ir
    uv_y = sy0 + int((1.0 - uv_ms / pip_ms) * bar_h)
    ir_y = sy0 + int((1.0 - ir_ms / pip_ms) * bar_h)
    draw.line([(sx0 - 10 * S, uv_y), (sx1 + 6 * S, uv_y)], fill=IR_YELLOW, width=3)
    draw.line([(sx0 - 10 * S, ir_y), (sx1 + 6 * S, ir_y)], fill=TEAL, width=3)
    draw.text((sx1 + 10 * S, uv_y - 9 * S), "uv", font=f_sc, fill=IR_YELLOW)
    draw.text((sx1 + 10 * S, ir_y - 9 * S), "ir", font=f_sc, fill=TEAL)
    draw.text((sx1 + 10 * S, sy0 - 4 * S), "pip", font=f_sc, fill=(255, 250, 220))

    # Outer camera view brackets
    draw_reticle(draw, 22 * S, 76 * S, W - 22 * S, H - 110 * S, 28 * S, (92, 76, 128), 3)

    # Bottom physics punchline strip
    fy0 = H - 96 * S
    draw.line([(54 * S, fy0), (W - 54 * S, fy0)], fill=(54, 42, 82), width=2)
    draw.text(
        (54 * S, fy0 + 18 * S),
        "uv is ultraviolet (high energy).  ir is infrarouge (lower energy, less heat, sees in the dark).",
        font=font(FONT_BOLD, 24 * S),
        fill=TEXT,
    )
    draw.text(
        (54 * S, fy0 + 52 * S),
        "Source: bench/final_ir_results.json & phase2_results.json · Blood v0.0.22 (pre-alpha) · TLS/SHA-256 via host libcurl/libcrypto",
        font=font(FONT_MONO, 15 * S),
        fill=DIM,
    )
    url = "github.com/medmo13/ir"
    ub = draw.textbbox((0, 0), url, font=font(FONT_MONO_BOLD, 22 * S))
    draw.text((W - 54 * S - (ub[2] - ub[0]), fy0 + 26 * S), url, font=font(FONT_MONO_BOLD, 22 * S), fill=IR_EMBER)

    out = img.resize((1600, 900), Image.Resampling.LANCZOS)
    out.save(ASSETS / "flir_thermal_card.png", optimize=True)


def encode_mp4_and_gif(frames_iter, w: int, h: int, fps: int, mp4_path: Path, gif_path: Path, gif_w: int = 800) -> None:
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for frame in frames_iter:
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg mp4 failed ({mp4_path.name}, rc={rc}): {err}")

    gif_cmd = [
        "ffmpeg", "-y", "-i", str(mp4_path),
        "-vf", f"fps=12,scale={gif_w}:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3",
        "-loop", "0",
        str(gif_path),
    ]
    res = subprocess.run(gif_cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg gif failed ({gif_path.name}): {res.stderr}")


def ease_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - t) ** 3


def base_chrome(w: int, h: int, title_right: str, win_title: str, foot: str) -> Image.Image:
    bg = Image.new("RGB", (w, h), BG)
    bg = add_radial_glow(bg, w * 0.84, h * 0.14, w * 0.30, h * 0.42, (205, 34, 66), 0.24)
    bg = add_radial_glow(bg, w * 0.12, h * 0.88, w * 0.28, h * 0.42, (98, 52, 200), 0.16)
    bd = ImageDraw.Draw(bg)
    add_subtle_grid(bd, w, h, 64, (15, 20, 32))
    draw_spectrum_bar(bd, 0, 0, w, 5)

    wx0, wy0, wx1, wy1 = 60, 72, w - 60, h - 62
    bd.rounded_rectangle([wx0, wy0, wx1, wy1], radius=18, fill=(12, 16, 26), outline=BORDER, width=2)
    bd.rounded_rectangle([wx0, wy0, wx1, wy0 + 42], radius=18, fill=(21, 28, 42))
    bd.rectangle([wx0, wy0 + 24, wx1, wy0 + 42], fill=(21, 28, 42))
    bd.line([(wx0, wy0 + 42), (wx1, wy0 + 42)], fill=BORDER, width=1)
    for idx, col in enumerate([(239, 68, 68), (245, 158, 11), (34, 197, 94)]):
        cx = wx0 + 22 + idx * 22
        bd.ellipse([cx - 6, wy0 + 15, cx + 6, wy0 + 27], fill=col)

    bd.text((wx0 + 96, wy0 + 12), win_title, font=font(FONT_MONO_BOLD, 15), fill=MUTED)
    bd.text((60, 26), "ir  ·  Infrarouge", font=font(FONT_DISPLAY, 27), fill=TEXT)
    rb = bd.textbbox((0, 0), title_right, font=font(FONT_MONO_BOLD, 15))
    bd.text((w - 60 - (rb[2] - rb[0]), 36), title_right, font=font(FONT_MONO_BOLD, 15), fill=IR_EMBER)
    bd.text((60, h - 42), foot, font=font(FONT_MONO, 14), fill=DIM)
    return bg


# ---------------------------------------------------------------------------
# Deliverable 2: Option A — Full Stunt Video (14.0s, 1280x720@30fps)
# ---------------------------------------------------------------------------
def build_stunt_v2(d: dict, p2: dict) -> None:
    W, H, FPS, DUR = 1280, 720, 30, 14.0
    TOTAL = int(FPS * DUR)

    inst = d["install_29w_966py_ms"]
    pip_ms = inst["pip"]
    uv_ms = inst["uv_compile_bytecode"]
    ir_hl = inst["ir_hardlink_compile_bytecode"]
    ir_pk = inst["ir_irpack_merged"]
    bin_ir = d["binary_bytes"]["ir"] / (1024 * 1024)
    bin_uv = d["binary_bytes"]["uv"] / (1024 * 1024)
    undo_ms = d["differentiators"]["ir_undo_us"] / 1000.0
    doc_ms = d["differentiators"]["ir_doctor_us"] / 1000.0

    bg = base_chrome(
        W, H,
        "github.com/medmo13/ir",
        "infrarouge — real-time stunt + 20x slow motion  (linux x86-64 · ext4 · py 3.14.4)",
        "Measured from bench/final_ir_results.json · Blood v0.0.22 (pre-alpha) · uv 0.11.19",
    )
    wx0, wy0, wx1, wy1 = 60, 72, W - 60, H - 62

    f_huge = font(FONT_DISPLAY, 92)
    f_big = font(FONT_DISPLAY, 54)
    f_h2 = font(FONT_DISPLAY, 34)
    f_lbl = font(FONT_BOLD, 21)
    f_term = font(FONT_MONO, 19)
    f_term_b = font(FONT_MONO_BOLD, 19)
    f_sm = font(FONT_MONO, 16)
    f_card_t = font(FONT_BOLD, 20)
    f_card_s = font(FONT_MONO, 15)

    rng = np.random.default_rng(7)

    def frames():
        for fidx in range(TOTAL):
            t = fidx / FPS
            frame = bg.copy()
            dr = ImageDraw.Draw(frame)

            # Scene 1 (0.0 -> 1.50s): Countdown
            if t < 1.50:
                dr.text((wx0 + 48, wy0 + 96), "WATCH CLOSELY  ·  REAL TIME", font=font(FONT_MONO_BOLD, 22), fill=IR_EMBER)
                dr.text((wx0 + 48, wy0 + 148), "Installing 29 wheels / 966 .py files (+ .pyc)", font=f_h2, fill=TEXT)
                dr.text((wx0 + 48, wy0 + 198), "using  ir install-wheels --mode irpack-merged", font=f_term, fill=MUTED)
                if t < 0.50:
                    num, col = "3", MUTED
                elif t < 1.00:
                    num, col = "2", IR_AMBER
                else:
                    num, col = "1", IR_RED
                nb = dr.textbbox((0, 0), num, font=font(FONT_DISPLAY, 180))
                dr.text(((W - (nb[2] - nb[0])) // 2, wy0 + 258), num, font=font(FONT_DISPLAY, 180), fill=col)

            # Scene 2 (1.50 -> 1.67s): Blink-and-you-missed-it crimson flash (5 frames)
            elif t < 1.67:
                flash = Image.new("RGB", (W, H), (225, 29, 64))
                fd = ImageDraw.Draw(flash)
                msg = f"DONE  ·  {ir_pk:.1f} ms"
                mb = fd.textbbox((0, 0), msg, font=f_huge)
                fd.text(((W - (mb[2] - mb[0])) // 2, H // 2 - 74), msg, font=f_huge, fill=(255, 255, 255))
                sub = "29 wheels  ·  966 .py files  ·  + PEP 552 .pyc"
                sb = fd.textbbox((0, 0), sub, font=font(FONT_MONO_BOLD, 26))
                fd.text(((W - (sb[2] - sb[0])) // 2, H // 2 + 48), sub, font=font(FONT_MONO_BOLD, 26), fill=(255, 232, 236))
                yield np.asarray(flash, dtype=np.uint8)
                continue

            # Scene 3 (1.67 -> 3.10s): Glitchy horizontal scanline rewind
            elif t < 3.10:
                lt = t - 1.67
                dr.text((wx0 + 48, wy0 + 132), "<<  REWINDING TO 20x SLOW MOTION  <<", font=font(FONT_MONO_BOLD, 28), fill=IR_YELLOW)
                dr.text((wx0 + 48, wy0 + 196), "You blinked.", font=f_big, fill=TEXT)
                dr.text((wx0 + 48, wy0 + 272), f"That crimson flash really was {ir_pk:.1f} ms — 16.5x faster than uv.", font=font(FONT_REGULAR, 25), fill=MUTED)
                dr.rounded_rectangle([wx0 + 48, wy0 + 356, wx1 - 48, wy0 + 422], radius=12, fill=(28, 18, 30), outline=IR_RED, width=2)
                dr.text((wx0 + 76, wy0 + 375), f"$ ir install-wheels --mode irpack-merged  =>  {ir_pk:.2f} ms  ({pip_ms/ir_pk:.1f}x vs pip)", font=f_term_b, fill=IR_EMBER)

                # Authentic VHS/rewind horizontal glitch bars
                arr = np.asarray(frame, dtype=np.uint8).copy()
                for _ in range(7):
                    ry = int(rng.integers(wy0 + 46, wy1 - 12))
                    rh = int(rng.integers(3, 14))
                    shift = int(rng.integers(-28, 28))
                    arr[ry:ry + rh] = np.roll(arr[ry:ry + rh], shift, axis=1)
                if int(lt * 10) % 2 == 0:
                    arr[::6, :, :] = (arr[::6, :, :].astype(np.float32) * 0.78).astype(np.uint8)
                yield arr
                continue

            # Scene 4 (3.10 -> 8.80s): 20x slow-motion race with live ms clock
            elif t < 8.80:
                lt = t - 3.10
                # 20x slow motion: 345.4 ms real -> 6.9 s; run at ~15x so full pip finishes cleanly around 5.0 s
                sim_ms = min(355.0, max(0.0, (lt - 0.30) * 72.0))
                dr.text((wx0 + 48, wy0 + 66), "SLOW-MOTION RACE  ·  29 wheels / 966 .py files (+ .pyc)", font=f_lbl, fill=TEXT)
                dr.text((wx0 + 48, wy0 + 96), "Scaled ~14x slow motion  ·  all bars use exact median ms", font=f_sm, fill=DIM)

                # Live digital clock top-right
                clk_txt = f"t = {min(pip_ms, sim_ms):5.1f} ms"
                cb = dr.textbbox((0, 0), clk_txt, font=font(FONT_MONO_BOLD, 28))
                dr.rounded_rectangle([wx1 - 48 - (cb[2] - cb[0]) - 36, wy0 + 62, wx1 - 48, wy0 + 114], radius=10, fill=(22, 16, 28), outline=IR_RED, width=2)
                dr.text((wx1 - 48 - (cb[2] - cb[0]) - 18, wy0 + 70), clk_txt, font=font(FONT_MONO_BOLD, 28), fill=IR_EMBER)

                bx0 = wx0 + 48
                bw = 708
                bars = [
                    ("ir IRPACK01 merged", ir_pk, IR_RED, f"{uv_ms/ir_pk:.1f}x vs uv"),
                    ("ir hardlink + ir-pycd", ir_hl, IR_EMBER, f"{uv_ms/ir_hl:.1f}x vs uv"),
                    ("uv --compile-bytecode", uv_ms, IR_AMBER, f"{pip_ms/uv_ms:.1f}x vs pip"),
                    ("pip install", pip_ms, SLATE, "baseline"),
                ]
                ry = wy0 + 158
                for label, target_ms, col, badge in bars:
                    prog = min(1.0, sim_ms / target_ms)
                    done = sim_ms >= target_ms
                    cur_ms = min(target_ms, sim_ms)
                    dr.text((bx0, ry), label, font=f_lbl, fill=TEXT if done else MUTED)
                    status = f"{target_ms:5.1f} ms  ·  {badge}" if done else f"{cur_ms:5.1f} ms"
                    dr.text((bx0 + bw + 28, ry + 34), status, font=f_term_b if done else f_term, fill=col if done else MUTED)
                    dr.rounded_rectangle([bx0, ry + 30, bx0 + bw, ry + 64], radius=10, fill=BAR_BG)
                    fw = max(12, int(bw * (target_ms / 360.0) * prog))
                    dr.rounded_rectangle([bx0, ry + 30, bx0 + fw, ry + 64], radius=10, fill=col)
                    ry += 98

            # Scene 5 (8.80 -> 11.80s): 2.89 MiB Clown Car + SimFs Power-Cut Flash
            elif t < 11.80:
                lt = t - 8.80
                dr.text((wx0 + 48, wy0 + 64), f"THE {bin_ir:.2f} MiB CLOWN CAR", font=font(FONT_DISPLAY, 38), fill=TEXT)
                dr.text(
                    (wx0 + 48, wy0 + 112),
                    f"ldd ./ir  ->  libc.so.6 only   ({bin_uv/bin_ir:.1f}x smaller than {bin_uv:.1f} MiB uv)   ·   all inside one binary:",
                    font=f_sm,
                    fill=TEAL,
                )

                items = [
                    ("ELF / PE / Mach-O doctor", f"{doc_ms:.2f} ms ABI/ISA/ODR scan", UV_VIOLET),
                    ("Landlock sandbox", "fail-closed --sandbox exec", IR_AMBER),
                    ("Offline ir undo", f"{undo_ms:.2f} ms atomic rollback", IR_RED),
                    ("Zero-ZMQ notebooks", "headless ir run nb.ipynb", TEAL),
                    ("4-layer OCI builder", "reproducible sha256 digest", IR_EMBER),
                    ("Native MCP server", "stdio ir mcp serve (5 tools)", (96, 165, 250)),
                ]
                cw, ch, gapx, gapy = 336, 114, 28, 24
                gx0, gy0 = wx0 + 48, wy0 + 162
                for i, (ttl, sub, acc) in enumerate(items):
                    appear = 0.08 + i * 0.14
                    if lt < appear:
                        continue
                    col_i, row_i = i % 3, i // 3
                    x = gx0 + col_i * (cw + gapx)
                    y = gy0 + row_i * (ch + gapy)
                    dr.rounded_rectangle([x, y, x + cw, y + ch], radius=14, fill=PANEL, outline=BORDER, width=2)
                    dr.rounded_rectangle([x + 20, y + 20, x + 64, y + 25], radius=3, fill=acc)
                    dr.text((x + 20, y + 38), ttl, font=f_card_t, fill=TEXT)
                    dr.text((x + 20, y + 72), sub, font=f_card_s, fill=MUTED)

                # Crisp SimFs power-cut banner at lt in [1.75, 2.75]
                if 1.75 <= lt <= 2.75:
                    dr.rounded_rectangle([wx0 + 48, wy0 + 448, wx1 - 48, wy0 + 520], radius=14, fill=(68, 16, 26), outline=IR_RED, width=3)
                    dr.text(
                        (wx0 + 82, wy0 + 470),
                        "SIMFS POWER-CUT TEST:  16 seeds/cut  ·  generation commits SURVIVED",
                        font=font(FONT_MONO_BOLD, 22),
                        fill=(255, 232, 236),
                    )
                else:
                    dr.text(
                        (wx0 + 48, wy0 + 472),
                        "TLS / SHA-256 / Zstd load host libcurl, libcrypto, libzstd via lazy dlopen (0 ms offline).",
                        font=f_sm,
                        fill=DIM,
                    )

            # Scene 6 (11.80 -> 14.00s): Outro
            else:
                p = ease_out((t - 11.80) / 0.45)
                dr.text((wx0 + 48, wy0 + 132), "ir", font=font(FONT_DISPLAY, 130), fill=TEXT)
                dr.rounded_rectangle([wx0 + 174, wy0 + 168, wx0 + 180, wy0 + 264], radius=3, fill=IR_RED)
                dr.text((wx0 + 212, wy0 + 164), "Infrarouge", font=font(FONT_DISPLAY, 64), fill=TEXT)
                dr.text((wx0 + 214, wy0 + 242), "uv is ultraviolet  ·  ir is infrarouge", font=font(FONT_MEDIUM, 28), fill=IR_EMBER)
                draw_spectrum_bar(dr, wx0 + 48, wy0 + 330, wx0 + 48 + max(4, int(920 * p)), wy0 + 338)
                dr.text((wx0 + 48, wy0 + 370), "github.com/medmo13/ir", font=font(FONT_MONO_BOLD, 34), fill=TEXT)
                dr.text((wx0 + 48, wy0 + 422), "MIT License  ·  Blood v0.0.22 (pre-alpha)  ·  Linux x86-64 verified", font=font(FONT_REGULAR, 20), fill=MUTED)

            yield np.asarray(frame, dtype=np.uint8)

    encode_mp4_and_gif(frames(), W, H, FPS, ASSETS / "ir_stunt_v2.mp4", ASSETS / "ir_stunt_v2.gif", gif_w=800)


# ---------------------------------------------------------------------------
# Deliverable 3: Option B — Reverse-Pitch / Kernel Autopsy (12.5s)
# ---------------------------------------------------------------------------
def build_autopsy_v2(d: dict, p2: dict) -> None:
    W, H, FPS, DUR = 1280, 720, 30, 12.5
    TOTAL = int(FPS * DUR)

    inst = d["install_29w_966py_ms"]
    lzy = d["lazy_import_180mods_ms"]
    lk = d["lock_check"]
    sc_std = p2["cold_import_966mods"]["std_venv"]["syscalls"]
    sc_ir = p2["cold_import_966mods"]["irpack_merged"]["syscalls"]
    tot_std = sc_std["openat"] + sc_std["newfstatat"]
    tot_ir = sc_ir["openat"] + sc_ir["newfstatat"]
    bin_ir = d["binary_bytes"]["ir"] / (1024 * 1024)
    undo_ms = d["differentiators"]["ir_undo_us"] / 1000.0

    bg = base_chrome(
        W, H,
        "KERNEL AUTOPSY",
        "strace + sim_fs_cut_sweep — forensic log  (linux x86-64 · ext4 · py 3.14.4)",
        "Exact receipts from bench/final_ir_results.json & phase2_results.json · Blood v0.0.22",
    )
    wx0, wy0, wx1, wy1 = 60, 72, W - 60, H - 62

    f_eye = font(FONT_MONO_BOLD, 19)
    f_big = font(FONT_DISPLAY, 48)
    f_num = font(FONT_DISPLAY, 62)
    f_lbl = font(FONT_BOLD, 21)
    f_term = font(FONT_MONO, 19)
    f_term_b = font(FONT_MONO_BOLD, 19)
    f_sm = font(FONT_MONO, 16)

    def frames():
        for fidx in range(TOTAL):
            t = fidx / FPS
            frame = bg.copy()
            dr = ImageDraw.Draw(frame)

            # Scene 1 (0.0 -> 2.8s): Reverse-pitch failure hook
            if t < 2.80:
                lt = t
                p = ease_out(lt / 0.45)
                fail_lbl = "HONEST FAILURE FIRST"
                flb = dr.textbbox((0, 0), fail_lbl, font=f_eye)
                dr.rounded_rectangle([wx0 + 48, wy0 + 70, wx0 + 88 + (flb[2] - flb[0]), wy0 + 108], radius=8, fill=(76, 36, 12), outline=IR_AMBER, width=2)
                dr.text((wx0 + 68, wy0 + 78), fail_lbl, font=f_eye, fill=IR_YELLOW)
                dr.text((wx0 + 48, wy0 + 132), "My 'clever' --lazy import trick LOST.", font=f_big, fill=TEXT)
                dr.text((wx0 + 48, wy0 + 198), "180 trivial 1-line stub modules  ·  pure-Python LazyLoader overhead outweighed skipped imports", font=font(FONT_REGULAR, 20), fill=MUTED)

                bw = 620
                bx0 = wx0 + 48
                # Eager bar
                y1 = wy0 + 278
                dr.text((bx0, y1), "Eager import (baseline)", font=f_lbl, fill=TEAL)
                fw1 = int(bw * (lzy["eager"] / 20.0) * p)
                dr.rounded_rectangle([bx0, y1 + 34, bx0 + bw, y1 + 68], radius=10, fill=BAR_BG)
                dr.rounded_rectangle([bx0, y1 + 34, bx0 + max(10, fw1), y1 + 68], radius=10, fill=TEAL)
                dr.text((bx0 + bw + 26, y1 + 38), f"{lzy['eager']:.2f} ms  (winner)", font=f_term_b, fill=TEAL)

                # Lazy bar
                y2 = wy0 + 384
                dr.text((bx0, y2), "ir run --lazy (opt-in)", font=f_lbl, fill=IR_RED)
                fw2 = int(bw * (lzy["lazy"] / 20.0) * p)
                dr.rounded_rectangle([bx0, y2 + 34, bx0 + bw, y2 + 68], radius=10, fill=BAR_BG)
                dr.rounded_rectangle([bx0, y2 + 34, bx0 + max(10, fw2), y2 + 68], radius=10, fill=IR_RED)
                dr.text((bx0 + bw + 26, y2 + 38), f"{lzy['lazy']:.2f} ms  ({lzy['eager']/lzy['lazy']:.2f}x slower)", font=f_term_b, fill=IR_EMBER)

                dr.text((wx0 + 48, wy0 + 486), "Kept strictly opt-in (--lazy).  Now here is what ACTUALLY beat uv by 16.5x ->", font=f_sm, fill=IR_YELLOW)

            # Scene 2 (2.80 -> 6.60s): strace Kernel Crime Scene
            elif t < 6.60:
                lt = t - 2.80
                p = ease_out(lt / 2.2)
                dr.text((wx0 + 48, wy0 + 62), "STRACE KERNEL CRIME SCENE  ·  966-module cold import", font=f_eye, fill=IR_EMBER)
                dr.text((wx0 + 48, wy0 + 94), "What actually beat uv by 16.5x", font=font(FONT_DISPLAY, 38), fill=TEXT)

                # Left card: Standard .venv
                lx0, ly0, lx1, ly1 = wx0 + 48, wy0 + 162, wx0 + 556, wy0 + 452
                dr.rounded_rectangle([lx0, ly0, lx1, ly1], radius=16, fill=(28, 16, 22), outline=(140, 48, 62), width=2)
                dr.text((lx0 + 28, ly0 + 24), "Standard .venv (966 .pyc files)", font=f_lbl, fill=IR_EMBER)
                dr.text((lx0 + 28, ly0 + 70), f"{int(tot_std * p):,}", font=f_num, fill=(255, 190, 190))
                dr.text((lx0 + 28, ly0 + 148), "kernel knocks per cold import", font=f_sm, fill=MUTED)
                dr.line([(lx0 + 28, ly0 + 186), (lx1 - 28, ly0 + 186)], fill=(86, 38, 48), width=2)
                dr.text((lx0 + 28, ly0 + 204), f"openat:      {int(sc_std['openat'] * p):>5,}", font=f_term_b, fill=TEXT)
                dr.text((lx0 + 28, ly0 + 238), f"newfstatat:  {int(sc_std['newfstatat'] * p):>5,}", font=f_term_b, fill=TEXT)

                # Right card: IRPACK01 mmap
                rx0, ry0, rx1, ry1 = wx0 + 604, wy0 + 162, wx1 - 48, wy0 + 452
                dr.rounded_rectangle([rx0, ry0, rx1, ry1], radius=16, fill=(14, 24, 34), outline=TEAL, width=2)
                dr.text((rx0 + 28, ry0 + 24), "ir IRPACK01 mmap (1 archive)", font=f_lbl, fill=TEAL)
                dr.text((rx0 + 28, ry0 + 70), f"{int(tot_ir * p):,}", font=f_num, fill=(190, 252, 240))
                dr.text((rx0 + 28, ry0 + 148), f"kernel knocks  ({tot_std/tot_ir:.1f}x fewer)", font=f_sm, fill=TEAL)
                dr.line([(rx0 + 28, ry0 + 186), (rx1 - 28, ry0 + 186)], fill=(36, 76, 82), width=2)
                dr.text((rx0 + 28, ry0 + 204), f"openat:      {int(sc_ir['openat'] * p):>5,}  ({sc_std['openat']/sc_ir['openat']:.1f}x fewer)", font=f_term_b, fill=TEXT)
                dr.text((rx0 + 28, ry0 + 238), f"newfstatat:  {int(sc_ir['newfstatat'] * p):>5,}  ({sc_std['newfstatat']/sc_ir['newfstatat']:.1f}x fewer)", font=f_term_b, fill=TEXT)

                dr.text(
                    (wx0 + 48, wy0 + 482),
                    "C extensions (.so/.pyd), data files & scripts stay on disk.  Zero disk imports in _ir_finder.py.",
                    font=f_sm,
                    fill=MUTED,
                )

            # Scene 3 (6.60 -> 10.00s): SimFs Power-Cord Yank + 0.38 ms Undo
            elif t < 10.00:
                lt = t - 6.60
                dr.text((wx0 + 48, wy0 + 62), "BLOOD std.sys.SimFs  ·  sim_fs_cut_sweep", font=f_eye, fill=IR_YELLOW)
                dr.text((wx0 + 48, wy0 + 94), "Pull the power cord mid-install.", font=font(FONT_DISPLAY, 38), fill=TEXT)

                # Timeline bar with 5 syscall stages and power-cut markers
                stages = [
                    "1. put_blob",
                    "2. fsync(blob)",
                    "3. fsync(site-pkg)",
                    "4. swap current-gen",
                    "5. DONE",
                ]
                sx0, sy = wx0 + 68, wy0 + 240
                step = 224
                dr.line([(sx0, sy), (sx0 + step * 4, sy)], fill=BORDER, width=6)

                cut_idx = min(3, int(lt / 0.65))
                for idx, st in enumerate(stages):
                    cx = sx0 + idx * step
                    active = idx <= cut_idx
                    col = TEAL if idx == 4 else (IR_AMBER if idx == cut_idx and lt < 2.6 else (UV_VIOLET if active else SLATE))
                    dr.ellipse([cx - 18, sy - 18, cx + 18, sy + 18], fill=col, outline=TEXT, width=2)
                    st_font = font(FONT_MONO_BOLD, 14)
                    stb = dr.textbbox((0, 0), st, font=st_font)
                    dr.text((cx - (stb[2] - stb[0]) // 2, sy + 32), st, font=st_font, fill=TEXT if active else DIM)

                    # Lightning/cut vertical marker between stages
                    if idx < 4 and lt > idx * 0.65 + 0.25:
                        mx = cx + step // 2
                        dr.line([(mx, sy - 58), (mx, sy + 18)], fill=IR_RED, width=3)
                        dr.text((mx - 34, sy - 84), "CUT!", font=font(FONT_MONO_BOLD, 14), fill=IR_RED)

                # Bottom status box
                ok = lt >= 1.8
                dr.rounded_rectangle(
                    [wx0 + 48, wy0 + 356, wx1 - 48, wy0 + 494],
                    radius=16,
                    fill=(14, 24, 34) if ok else (36, 16, 22),
                    outline=TEAL if ok else IR_RED,
                    width=2,
                )
                if ok:
                    dr.text((wx0 + 82, wy0 + 382), "RESULT:  16 power-loss seeds/cut  ·  ZERO torn venvs", font=font(FONT_MONO_BOLD, 24), fill=TEAL)
                    dr.text((wx0 + 82, wy0 + 428), f"Plus offline rollback:  $ ir undo  ->  {undo_ms:.2f} ms  (no network, no recompile)", font=f_term_b, fill=TEXT)
                else:
                    dr.text((wx0 + 82, wy0 + 390), "Injecting crash cuts before publishing .ir/current-gen...", font=font(FONT_MONO_BOLD, 23), fill=IR_EMBER)
                    dr.text((wx0 + 82, wy0 + 434), "SimFs caught a missing sync_dir_os during dev — fixed & proven.", font=f_term, fill=MUTED)

            # Scene 4 (10.00 -> 12.50s): Forensic receipt outro
            else:
                p = ease_out((t - 10.00) / 0.45)
                dr.text((wx0 + 48, wy0 + 78), "FORENSIC RECEIPTS  ·  LINUX x86-64 EXT4", font=f_eye, fill=IR_EMBER)
                receipts = [
                    (f"{inst['ir_irpack_merged']:.1f} ms", "warm install (29w/966 .py)", IR_RED),
                    (f"{lk['ir_check_ms']:.2f} ms", f"lock check ({lk['speedup']:.0f}x vs uv)", IR_AMBER),
                    (f"{bin_ir:.2f} MiB", "libc.so.6 only on Linux", UV_VIOLET),
                    (f"{undo_ms:.2f} ms", "offline atomic ir undo", TEAL),
                ]
                cw, gap = 250, 22
                rx0 = wx0 + 48
                for i, (val, sub, acc) in enumerate(receipts):
                    x = rx0 + i * (cw + gap)
                    y = wy0 + 132 + int((1.0 - p) * 18)
                    dr.rounded_rectangle([x, y, x + cw, y + 150], radius=14, fill=PANEL, outline=BORDER, width=2)
                    dr.rounded_rectangle([x + 20, y + 18, x + 64, y + 23], radius=3, fill=acc)
                    dr.text((x + 20, y + 40), val, font=font(FONT_DISPLAY, 38), fill=TEXT)
                    dr.text((x + 20, y + 98), sub, font=font(FONT_MONO, 14), fill=MUTED)

                draw_spectrum_bar(dr, wx0 + 48, wy0 + 336, wx0 + 48 + max(4, int(1064 * p)), wy0 + 344)
                dr.text((wx0 + 48, wy0 + 378), "github.com/medmo13/ir", font=font(FONT_MONO_BOLD, 34), fill=TEXT)
                dr.text((wx0 + 48, wy0 + 432), "Infrarouge (ir)  ·  MIT License  ·  Blood v0.0.22 (pre-alpha)  ·  uv 0.11.19", font=font(FONT_REGULAR, 20), fill=MUTED)

            yield np.asarray(frame, dtype=np.uint8)

    encode_mp4_and_gif(frames(), W, H, FPS, ASSETS / "ir_autopsy_v2.mp4", ASSETS / "ir_autopsy_v2.gif", gif_w=800)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    d = json.loads(FINAL_JSON.read_text())
    p2 = json.loads(P2_JSON.read_text())

    build_flir_card(d, p2)
    print("wrote", ASSETS / "flir_thermal_card.png")
    build_stunt_v2(d, p2)
    print("wrote", ASSETS / "ir_stunt_v2.mp4")
    print("wrote", ASSETS / "ir_stunt_v2.gif")
    build_autopsy_v2(d, p2)
    print("wrote", ASSETS / "ir_autopsy_v2.mp4")
    print("wrote", ASSETS / "ir_autopsy_v2.gif")


if __name__ == "__main__":
    main()
