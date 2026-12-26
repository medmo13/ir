#!/usr/bin/env python3
"""Generate flagship GitHub & X.com launch assets for Infrarouge (`ir`).

Reads exact measured numbers from:
  - bench/final_ir_results.json
  - bench/phase2_results.json

Outputs under assets/:
  - banner.png            (1600x520, GitHub README hero)
  - x_benchmark_card.png  (1600x900, X.com benchmark card)
  - ir_demo.mp4           (1280x720, 30 fps H.264 yuv420p, ~12.5 s)
  - ir_demo.gif           (960x540, 15 fps optimized palette GIF)
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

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

# Palette: obsidian + infrarouge crimson/ember
BG = (11, 15, 23)            # #0b0f17
PANEL = (17, 24, 39)         # #111827
PANEL_ALT = (22, 30, 46)     # #161e2e
BORDER = (45, 55, 76)        # #2d374c
TEXT = (241, 245, 249)       # #f1f5f9
MUTED = (148, 163, 184)      # #94a3b8
DIM = (100, 116, 139)        # #64748b
IR_RED = (255, 69, 88)       # #ff4558
IR_DEEP = (220, 38, 68)      # #dc2644
IR_EMBER = (251, 113, 133)   # #fb7185
IR_AMBER = (245, 158, 11)    # #f59e0b
UV_VIOLET = (139, 92, 246)   # #8b5cf6
TEAL = (45, 212, 191)        # #2dd4bf
SLATE = (100, 116, 139)      # #64748b
BAR_BG = (30, 41, 59)        # #1e293b


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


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
    g = np.exp(-d2 * 1.8) * alpha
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


def lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def draw_spectrum_bar(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int) -> None:
    stops = [
        (0.00, (124, 58, 237)),   # UV violet
        (0.24, (59, 130, 246)),   # blue
        (0.46, (34, 197, 94)),    # green
        (0.66, (245, 158, 11)),   # amber
        (0.84, (239, 68, 68)),    # red
        (1.00, (185, 28, 68)),    # deep IR
    ]
    width = max(1, x1 - x0)
    for dx in range(width):
        t = dx / max(1, width - 1)
        for i in range(len(stops) - 1):
            t0, c0 = stops[i]
            t1, c1 = stops[i + 1]
            if t0 <= t <= t1:
                lt = (t - t0) / max(1e-6, t1 - t0)
                col = lerp_rgb(c0, c1, lt)
                draw.line([(x0 + dx, y0), (x0 + dx, y1)], fill=col, width=1)
                break


def draw_wave(
    draw: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    cy: float,
    amp: float,
    color: tuple[int, int, int],
    width: int,
    freq_start: float = 0.042,
    freq_end: float = 0.011,
) -> None:
    """Draw a chirped electromagnetic wave (short UV waves -> long IR waves)."""
    pts: list[tuple[float, float]] = []
    phase = 0.0
    n = x1 - x0
    for i in range(n + 1):
        t = i / max(1, n)
        freq = freq_start + (freq_end - freq_start) * t
        phase += freq
        env = math.sin(math.pi * min(1.0, max(0.0, t))) ** 0.45
        y = cy + amp * env * math.sin(phase)
        pts.append((x0 + i, y))
    draw.line(pts, fill=color, width=width, joint="curve")


def draw_pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    label: str,
    val: str,
    accent: tuple[int, int, int],
    f_val: ImageFont.FreeTypeFont,
    f_lbl: ImageFont.FreeTypeFont,
    pad_x: int = 24,
    h: int = 70,
) -> int:
    bv = draw.textbbox((0, 0), val, font=f_val)
    bl = draw.textbbox((0, 0), label, font=f_lbl)
    vw, lw = bv[2] - bv[0], bl[2] - bl[0]
    w = pad_x * 2 + vw + 14 + lw
    draw.rounded_rectangle([x, y, x + w, y + h], radius=16, fill=(19, 26, 40), outline=(56, 68, 92), width=2)
    draw.rounded_rectangle([x, y + 18, x + 5, y + h - 18], radius=3, fill=accent)
    draw.text((x + pad_x, y + (h - (bv[3] - bv[1])) // 2 - bv[1] - 1), val, font=f_val, fill=TEXT)
    draw.text((x + pad_x + vw + 14, y + (h - (bl[3] - bl[1])) // 2 - bl[1] + 1), label, font=f_lbl, fill=MUTED)
    return w


def build_banner(d: dict, p2: dict) -> None:
    S = 2  # 2x supersampling
    W, H = 1600 * S, 520 * S
    img = Image.new("RGB", (W, H), BG)
    img = add_radial_glow(img, W * 0.80, H * 0.42, W * 0.28, H * 0.55, (195, 30, 62), 0.34)
    img = add_radial_glow(img, W * 0.14, H * 0.18, W * 0.26, H * 0.48, (99, 52, 200), 0.16)
    img = add_radial_glow(img, W * 0.48, H * 0.88, W * 0.32, H * 0.42, (215, 58, 42), 0.16)

    draw = ImageDraw.Draw(img)
    add_subtle_grid(draw, W, H, 80 * S, (18, 25, 38))

    # Top thin spectrum hairline
    draw_spectrum_bar(draw, 0, 0, W, 6 * S)

    # Chirped UV -> IR wave graphic on the right
    wave_layer = Image.new("RGB", (W, H), (0, 0, 0))
    wd = ImageDraw.Draw(wave_layer)
    draw_wave(wd, int(W * 0.59), int(W * 0.96), H * 0.43, 86 * S, (255, 65, 88), 5 * S, 0.028, 0.0074)
    draw_wave(wd, int(W * 0.59), int(W * 0.96), H * 0.43, 54 * S, (251, 146, 60), 3 * S, 0.023, 0.0064)
    wave_blur = wave_layer.filter(ImageFilter.GaussianBlur(radius=14 * S))
    arr = np.clip(
        np.asarray(img, np.float32) + np.asarray(wave_blur, np.float32) * 0.75 + np.asarray(wave_layer, np.float32) * 0.90,
        0, 255
    ).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    draw = ImageDraw.Draw(img)

    # Left-side label eyebrow
    f_eye = font(FONT_MONO_BOLD, 19 * S)
    f_logo = font(FONT_DISPLAY, 134 * S)
    f_name = font(FONT_DISPLAY, 58 * S)
    f_tag = font(FONT_MEDIUM, 28 * S)
    f_sub = font(FONT_REGULAR, 23 * S)
    f_spec = font(FONT_MONO, 15 * S)
    f_pval = font(FONT_MONO_BOLD, 21 * S)
    f_plbl = font(FONT_MEDIUM, 18 * S)

    inst = d["install_29w_966py_ms"]
    lk = d["lock_check"]
    bin_mb = d["binary_bytes"]["ir"] / (1024 * 1024)
    uv_sp = inst["uv_compile_bytecode"] / inst["ir_irpack_merged"]
    openat_sp = p2["cold_import_966mods"]["std_venv"]["syscalls"]["openat"] / p2["cold_import_966mods"]["irpack_merged"]["syscalls"]["openat"]
    undo_ms = d["differentiators"]["ir_undo_us"] / 1000.0

    lx = 92 * S
    # Eyebrow chip
    eye_txt = "BLOOD v0.0.22  ·  LINUX x86-64  ·  v0.0.16"
    eb = draw.textbbox((0, 0), eye_txt, font=f_eye)
    draw.rounded_rectangle(
        [lx, 54 * S, lx + (eb[2] - eb[0]) + 56 * S, 96 * S],
        radius=21 * S,
        fill=(28, 18, 28),
        outline=(120, 42, 62),
        width=2,
    )
    draw.ellipse([lx + 16 * S, 70 * S, lx + 26 * S, 80 * S], fill=IR_RED)
    draw.text((lx + 38 * S, 64 * S), eye_txt, font=f_eye, fill=IR_EMBER)

    # Top-right URL (aligned with eyebrow chip, zero overlap with badges)
    f_url = font(FONT_MONO_BOLD, 20 * S)
    url = "github.com/medmo13/ir"
    ub = draw.textbbox((0, 0), url, font=f_url)
    draw.text((W - 84 * S - (ub[2] - ub[0]), 63 * S), url, font=f_url, fill=MUTED)

    # Wordmark: ir  /  Infrarouge
    draw.text((lx - 4 * S, 108 * S), "ir", font=f_logo, fill=TEXT)
    ir_bb = draw.textbbox((lx - 4 * S, 108 * S), "ir", font=f_logo)
    div_x = ir_bb[2] + 30 * S
    draw.rounded_rectangle([div_x, 146 * S, div_x + 5 * S, 240 * S], radius=3 * S, fill=IR_RED)
    draw.text((div_x + 30 * S, 142 * S), "Infrarouge", font=f_name, fill=TEXT)
    draw.text((div_x + 32 * S, 214 * S), "uv is ultraviolet  ·  ir is infrarouge", font=f_tag, fill=IR_EMBER)

    # Subtitle
    draw.text(
        (lx, 284 * S),
        f"A {bin_mb:.2f} MiB Python package & environment manager written in Blood.",
        font=f_sub,
        fill=MUTED,
    )
    draw.text(
        (lx, 319 * S),
        "Hybrid IRPACK01 mmap  ·  File-level BLAKE3 CAS  ·  libc.so.6 only on Linux",
        font=f_sub,
        fill=DIM,
    )

    # Wave wavelength markers (clear of subtitle text)
    draw.text((int(W * 0.60), int(H * 0.635)), "UV  300 nm", font=f_spec, fill=(167, 139, 250))
    draw.text((int(W * 0.88), int(H * 0.635)), "IR  1500 nm", font=f_spec, fill=IR_EMBER)

    # Bottom row: 5 measured badges
    badges = [
        (f"{bin_mb:.2f} MiB", "binary", UV_VIOLET),
        (f"{uv_sp:.1f}×", "vs uv install", IR_RED),
        (f"{lk['speedup']:.0f}×", "faster lock check", IR_AMBER),
        (f"{openat_sp:.1f}×", "fewer openat", TEAL),
        (f"{undo_ms:.2f} ms", "offline undo", IR_EMBER),
    ]
    bx = lx
    by = 398 * S
    for val, lbl, acc in badges:
        w = draw_pill(draw, bx, by, lbl, val, acc, f_pval, f_plbl, pad_x=22 * S, h=66 * S)
        bx += w + 18 * S

    out = img.resize((1600, 520), Image.Resampling.LANCZOS)
    out.save(ASSETS / "banner.png", optimize=True)


def build_x_card(d: dict, p2: dict) -> None:
    S = 2
    W, H = 1600 * S, 900 * S
    img = Image.new("RGB", (W, H), BG)
    img = add_radial_glow(img, W * 0.85, H * 0.14, W * 0.25, H * 0.35, (200, 34, 66), 0.22)
    img = add_radial_glow(img, W * 0.12, H * 0.90, W * 0.24, H * 0.35, (110, 56, 205), 0.14)
    draw = ImageDraw.Draw(img)
    add_subtle_grid(draw, W, H, 80 * S, (16, 22, 34))
    draw_spectrum_bar(draw, 0, 0, W, 6 * S)

    f_eye = font(FONT_MONO_BOLD, 18 * S)
    f_title = font(FONT_DISPLAY, 50 * S)
    f_sub = font(FONT_REGULAR, 23 * S)
    f_h2 = font(FONT_BOLD, 24 * S)
    f_row = font(FONT_MEDIUM, 21 * S)
    f_row_b = font(FONT_BOLD, 21 * S)
    f_mono = font(FONT_MONO_BOLD, 21 * S)
    f_mono_sm = font(FONT_MONO, 17 * S)
    f_kpi = font(FONT_DISPLAY, 48 * S)
    f_kpi_lbl = font(FONT_BOLD, 19 * S)
    f_kpi_sub = font(FONT_REGULAR, 16 * S)
    f_foot = font(FONT_MONO, 17 * S)

    # Header
    lx = 76 * S
    draw.text((lx, 46 * S), "INFRAROUGE  ·  MEASURED BENCHMARKS", font=f_eye, fill=IR_EMBER)
    draw.text((lx, 76 * S), "ir vs uv vs pip — 29 wheels, 966 Python files", font=f_title, fill=TEXT)
    draw.text(
        (lx, 138 * S),
        "Warm cache install with PEP 552 .pyc bytecode compilation · isolated tmpfs/ext4 · median wall time",
        font=f_sub,
        fill=MUTED,
    )

    # Top-right tag
    tag_txt = "v0.0.16  ·  Blood 0.0.22"
    tb = draw.textbbox((0, 0), tag_txt, font=f_eye)
    tx1 = W - 76 * S
    tx0 = tx1 - (tb[2] - tb[0]) - 36 * S
    draw.rounded_rectangle([tx0, 56 * S, tx1, 98 * S], radius=21 * S, fill=(28, 18, 28), outline=(120, 42, 62), width=2)
    draw.text((tx0 + 18 * S, 66 * S), tag_txt, font=f_eye, fill=IR_EMBER)

    # Left main panel: Install ladder
    px0, py0, px1, py1 = 76 * S, 198 * S, 868 * S, 676 * S
    draw.rounded_rectangle([px0, py0, px1, py1], radius=24 * S, fill=PANEL, outline=BORDER, width=2)
    draw.text((px0 + 36 * S, py0 + 30 * S), "Warm install (29 wheels / 966 .py files, with .pyc)", font=f_h2, fill=TEXT)
    draw.text((px0 + 36 * S, py0 + 64 * S), "Lower is faster  ·  source: bench/final_ir_results.json", font=f_mono_sm, fill=DIM)

    inst = d["install_29w_966py_ms"]
    pip_ms = inst["pip"]
    uv_ms = inst["uv_compile_bytecode"]
    ir_hl = inst["ir_hardlink_compile_bytecode"]
    ir_pk = inst["ir_irpack_merged"]

    rows = [
        ("pip install", pip_ms, "baseline", SLATE, False),
        ("uv --compile-bytecode", uv_ms, f"{pip_ms/uv_ms:.1f}× vs pip", IR_AMBER, False),
        ("ir hardlink + ir-pycd", ir_hl, f"{uv_ms/ir_hl:.1f}× vs uv", IR_EMBER, True),
        ("ir IRPACK01 merged", ir_pk, f"{uv_ms/ir_pk:.1f}× vs uv · {pip_ms/ir_pk:.1f}× vs pip", IR_RED, True),
    ]
    bar_x0 = px0 + 36 * S
    bar_w = (px1 - px0) - 72 * S
    ry = py0 + 120 * S
    max_ms = pip_ms * 1.03

    for label, ms, badge, color, bold in rows:
        draw.text((bar_x0, ry), label, font=f_row_b if bold else f_row, fill=TEXT if bold else MUTED)
        val_txt = f"{ms:.1f} ms"
        vb = draw.textbbox((0, 0), val_txt, font=f_mono)
        draw.text((bar_x0 + bar_w - (vb[2] - vb[0]), ry), val_txt, font=f_mono, fill=TEXT if bold else MUTED)

        by = ry + 34 * S
        bh = 34 * S
        draw.rounded_rectangle([bar_x0, by, bar_x0 + bar_w, by + bh], radius=10 * S, fill=BAR_BG)
        fw = max(14 * S, int(bar_w * (ms / max_ms)))
        draw.rounded_rectangle([bar_x0, by, bar_x0 + fw, by + bh], radius=10 * S, fill=color)
        # Put speedup tag neatly beside bar (or inside if long)
        if bold and fw < bar_w * 0.45:
            draw.text((bar_x0 + fw + 14 * S, by + 6 * S), badge, font=f_mono_sm, fill=IR_EMBER if color == IR_RED else TEXT)
        elif not bold and fw < bar_w * 0.65:
            draw.text((bar_x0 + fw + 14 * S, by + 6 * S), badge, font=f_mono_sm, fill=MUTED)
        else:
            bb = draw.textbbox((0, 0), badge, font=f_mono_sm)
            draw.text((bar_x0 + fw - (bb[2] - bb[0]) - 14 * S, by + 6 * S), badge, font=f_mono_sm, fill=(241, 245, 249))
        ry += 86 * S

    # Secondary strip: Venv + Cold Import
    strip_y0, strip_y1 = 702 * S, 816 * S
    draw.rounded_rectangle([px0, strip_y0, px1, strip_y1], radius=20 * S, fill=PANEL, outline=BORDER, width=2)
    venv_uv = p2["venv"]["uv_venv"]["median_ms"]
    venv_ir = p2["venv"]["ir_venv"]["median_ms"]
    imp_std = d["cold_import_966_ms"]["std_venv"]
    imp_ir = d["cold_import_966_ms"]["irpack_merged"]
    v1_sz = p2["patch_dedup_10w"]["uv_cache_v1_plus_v2_bytes"] / (1024 * 1024)
    v2_sz = p2["patch_dedup_10w"]["ir_blobs_v1_plus_v2_bytes"] / (1024 * 1024)
    cols = [
        ("ir venv creation", f"{venv_ir:.2f} ms vs {venv_uv:.1f} ms uv", f"{venv_uv/venv_ir:.1f}× faster", TEAL),
        ("Cold 966-mod import", f"{imp_ir:.1f} ms vs {imp_std:.1f} ms", f"{imp_std/imp_ir:.2f}× faster", IR_EMBER),
        ("Patch upgrade cache", f"{v2_sz:.2f} MiB vs {v1_sz:.2f} MiB", f"{v1_sz/v2_sz:.2f}× smaller", UV_VIOLET),
    ]
    cw = (px1 - px0) // 3
    for idx, (lbl, detail, hi, col) in enumerate(cols):
        cx = px0 + idx * cw
        if idx > 0:
            draw.line([(cx, strip_y0 + 20 * S), (cx, strip_y1 - 20 * S)], fill=BORDER, width=2)
        draw.text((cx + 28 * S, strip_y0 + 18 * S), lbl, font=f_mono_sm, fill=DIM)
        draw.text((cx + 28 * S, strip_y0 + 42 * S), hi, font=font(FONT_BOLD, 26 * S), fill=col)
        draw.text((cx + 28 * S, strip_y0 + 76 * S), detail, font=f_mono_sm, fill=MUTED)

    # Right 2x2 KPI cards
    bin_ir = d["binary_bytes"]["ir"] / (1024 * 1024)
    bin_uv = d["binary_bytes"]["uv"] / (1024 * 1024)
    lk = d["lock_check"]
    open_std = p2["cold_import_966mods"]["std_venv"]["syscalls"]["openat"]
    open_ir = p2["cold_import_966mods"]["irpack_merged"]["syscalls"]["openat"]
    undo_ms = d["differentiators"]["ir_undo_us"] / 1000.0
    doc_ms = d["differentiators"]["ir_doctor_us"] / 1000.0

    kpis = [
        (f"{bin_ir:.2f} MiB", "Native binary size", f"vs {bin_uv:.1f} MiB uv ({bin_uv/bin_ir:.1f}× smaller)\nlinks libc.so.6 only on Linux", UV_VIOLET),
        (f"{lk['ir_check_ms']:.2f} ms", "Lock check (hermes)", f"vs {lk['uv_check_ms']:.1f} ms uv ({lk['speedup']:.0f}× faster)\n35.7 KB mmap .ir/lock.bin", IR_AMBER),
        (f"{open_std/open_ir:.1f}×", "Fewer openat calls", f"{open_std:,} → {open_ir} (966-mod import)\nnewfstatat 3,223 → 83 (38.8×)", TEAL),
        (f"{undo_ms:.2f} ms", "Offline ir undo", f"Atomic generation rollback\n+ {doc_ms:.2f} ms ELF/PE/Mach-O scan", IR_RED),
    ]
    gx0 = 898 * S
    card_w = 300 * S
    card_h = 296 * S
    gap = 26 * S
    for i, (big, title, sub, acc) in enumerate(kpis):
        col_i = i % 2
        row_i = i // 2
        cx0 = gx0 + col_i * (card_w + gap)
        cy0 = 198 * S + row_i * (card_h + gap)
        draw.rounded_rectangle([cx0, cy0, cx0 + card_w, cy0 + card_h], radius=24 * S, fill=PANEL, outline=BORDER, width=2)
        draw.rounded_rectangle([cx0 + 28 * S, cy0 + 28 * S, cx0 + 78 * S, cy0 + 35 * S], radius=4 * S, fill=acc)
        draw.text((cx0 + 28 * S, cy0 + 62 * S), big, font=f_kpi, fill=TEXT)
        draw.text((cx0 + 28 * S, cy0 + 138 * S), title, font=f_kpi_lbl, fill=acc)
        draw.multiline_text((cx0 + 28 * S, cy0 + 180 * S), sub, font=f_kpi_sub, fill=MUTED, spacing=9 * S)

    # Footer
    draw.line([(76 * S, 842 * S), (W - 76 * S, 842 * S)], fill=(30, 41, 59), width=2)
    draw.text(
        (76 * S, 855 * S),
        "Linux x86-64 ext4 · Python 3.14.4 · Blood v0.0.22 (pre-alpha) · uv 0.11.19 · TLS/SHA-256 via host libcurl/libcrypto",
        font=f_foot,
        fill=DIM,
    )
    url = "github.com/medmo13/ir"
    ub = draw.textbbox((0, 0), url, font=font(FONT_MONO_BOLD, 18 * S))
    draw.text((W - 76 * S - (ub[2] - ub[0]), 854 * S), url, font=font(FONT_MONO_BOLD, 18 * S), fill=TEXT)

    out = img.resize((1600, 900), Image.Resampling.LANCZOS)
    out.save(ASSETS / "x_benchmark_card.png", optimize=True)


def build_demo_video_and_gif(d: dict, p2: dict) -> None:
    """Render 12.5s 1280x720@30fps MP4 + 960x540@15fps GIF directly via ffmpeg."""
    W, H = 1280, 720
    FPS = 30
    DUR = 12.5
    TOTAL_FRAMES = int(FPS * DUR)

    inst = d["install_29w_966py_ms"]
    pip_ms = inst["pip"]
    uv_ms = inst["uv_compile_bytecode"]
    ir_hl = inst["ir_hardlink_compile_bytecode"]
    ir_pk = inst["ir_irpack_merged"]
    lk = d["lock_check"]
    open_std = p2["cold_import_966mods"]["std_venv"]["syscalls"]["openat"]
    open_ir = p2["cold_import_966mods"]["irpack_merged"]["syscalls"]["openat"]
    bin_mb = d["binary_bytes"]["ir"] / (1024 * 1024)
    uv_mb = d["binary_bytes"]["uv"] / (1024 * 1024)
    undo_ms = d["differentiators"]["ir_undo_us"] / 1000.0

    # Pre-render static background once
    bg = Image.new("RGB", (W, H), BG)
    bg = add_radial_glow(bg, W * 0.82, H * 0.16, W * 0.30, H * 0.42, (195, 30, 62), 0.24)
    bg = add_radial_glow(bg, W * 0.12, H * 0.88, W * 0.28, H * 0.42, (98, 52, 200), 0.14)
    bd = ImageDraw.Draw(bg)
    add_subtle_grid(bd, W, H, 64, (15, 21, 33))
    draw_spectrum_bar(bd, 0, 0, W, 5)

    # Window chrome
    win_x0, win_y0, win_x1, win_y1 = 68, 78, 1212, 650
    bd.rounded_rectangle([win_x0, win_y0, win_x1, win_y1], radius=18, fill=(14, 19, 29), outline=BORDER, width=2)
    bd.rounded_rectangle([win_x0, win_y0, win_x1, win_y0 + 44], radius=18, fill=(22, 30, 44))
    bd.rectangle([win_x0, win_y0 + 26, win_x1, win_y0 + 44], fill=(22, 30, 44))
    bd.line([(win_x0, win_y0 + 44), (win_x1, win_y0 + 44)], fill=BORDER, width=1)
    for idx, col in enumerate([(239, 68, 68), (245, 158, 11), (34, 197, 94)]):
        cx = win_x0 + 24 + idx * 22
        bd.ellipse([cx - 6, win_y0 + 16, cx + 6, win_y0 + 28], fill=col)

    f_win = font(FONT_MONO_BOLD, 15)
    f_hdr = font(FONT_DISPLAY, 28)
    f_hdr_sub = font(FONT_MONO, 15)
    f_term = font(FONT_MONO, 20)
    f_term_b = font(FONT_MONO_BOLD, 20)
    f_lbl = font(FONT_BOLD, 20)
    f_sm = font(FONT_MONO, 16)
    f_big = font(FONT_DISPLAY, 64)
    f_mid = font(FONT_BOLD, 26)
    f_foot = font(FONT_MONO, 14)

    bd.text((win_x0 + 100, win_y0 + 13), "infrarouge — zsh  (linux x86-64 · ext4 · python 3.14.4)", font=f_win, fill=MUTED)
    bd.text((68, 28), "ir  ·  Infrarouge", font=f_hdr, fill=TEXT)
    rt = "github.com/medmo13/ir"
    rb = bd.textbbox((0, 0), rt, font=f_hdr_sub)
    bd.text((1212 - (rb[2] - rb[0]), 38), rt, font=f_hdr_sub, fill=IR_EMBER)
    bd.text((68, 672), "Measured numbers from bench/final_ir_results.json · Blood v0.0.22 (pre-alpha) · uv 0.11.19", font=f_foot, fill=DIM)

    mp4_path = ASSETS / "ir_demo.mp4"
    gif_path = ASSETS / "ir_demo.gif"

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    def ease_out(t: float) -> float:
        t = min(1.0, max(0.0, t))
        return 1.0 - (1.0 - t) ** 3

    for fidx in range(TOTAL_FRAMES):
        t = fidx / FPS
        frame = bg.copy()
        dr = ImageDraw.Draw(frame)

        # Scene 1 (0.0 -> 3.0s): Intro + ./ir --version + ldd ./ir
        if t < 3.0:
            y = win_y0 + 82
            dr.text((win_x0 + 44, y), "uv is ultraviolet.  ir is infrarouge.", font=font(FONT_DISPLAY, 38), fill=TEXT)
            dr.text((win_x0 + 44, y + 58), f"A {bin_mb:.2f} MiB Python package & environment manager written in Blood.", font=font(FONT_REGULAR, 22), fill=MUTED)

            cmds = [
                (0.45, "$ ./ir --version", "ir 0.0.16 (Infrarouge — Blood 0.0.22)", IR_EMBER),
                (1.15, "$ ls -lh ./ir  # vs uv 57.4 MiB", f"{bin_mb:.2f} MiB  ({uv_mb/bin_mb:.1f}× smaller than uv)", UV_VIOLET),
                (1.85, "$ ldd ./ir", "libc.so.6 only  (libcurl / libcrypto / libzstd dlopen'd lazily)", TEAL),
            ]
            cy = y + 132
            for start, cmd, out_txt, col in cmds:
                if t < start:
                    continue
                chars = int(min(len(cmd), (t - start) * 52))
                dr.text((win_x0 + 44, cy), cmd[:chars], font=f_term_b, fill=TEXT)
                if t > start + len(cmd) / 52.0 + 0.08:
                    dr.text((win_x0 + 68, cy + 32), "→  " + out_txt, font=f_term, fill=col)
                cy += 94

            # Cursor blink
            if int(t * 2.5) % 2 == 0 and t < 2.9:
                dr.rectangle([win_x0 + 44, cy + 4, win_x0 + 56, cy + 26], fill=IR_RED)

        # Scene 2 (3.0 -> 8.2s): Animated live race — 29 wheels / 966 .py files
        elif t < 8.2:
            lt = t - 3.0
            dr.text((win_x0 + 44, win_y0 + 70), "LIVE RACE  ·  Warm install: 29 wheels / 966 .py files (+ .pyc)", font=f_lbl, fill=TEXT)
            dr.text((win_x0 + 44, win_y0 + 102), "Scaled 10× slow-motion wall time  ·  1× = real measured ms", font=f_sm, fill=DIM)

            sim_ms = min(360.0, max(0.0, (lt - 0.35) * 95.0))
            bx0 = win_x0 + 44
            bw = 700
            bars = [
                ("ir IRPACK01 merged", ir_pk, IR_RED, f"{uv_ms/ir_pk:.1f}× vs uv"),
                ("ir hardlink + ir-pycd", ir_hl, IR_EMBER, f"{uv_ms/ir_hl:.1f}× vs uv"),
                ("uv --compile-bytecode", uv_ms, IR_AMBER, f"{pip_ms/uv_ms:.1f}× vs pip"),
                ("pip install", pip_ms, SLATE, "baseline"),
            ]
            ry = win_y0 + 160
            for label, target_ms, col, badge in bars:
                prog = min(1.0, sim_ms / target_ms)
                done = sim_ms >= target_ms
                cur_ms = min(target_ms, sim_ms)
                dr.text((bx0, ry), label, font=f_lbl, fill=TEXT if done else MUTED)
                status = f"{target_ms:5.1f} ms  ·  {badge}" if done else f"{cur_ms:5.1f} ms"
                dr.text((bx0 + bw + 28, ry + 33), status, font=f_term_b if done else f_term, fill=col if done else MUTED)
                dr.rounded_rectangle([bx0, ry + 30, bx0 + bw, ry + 64], radius=10, fill=BAR_BG)
                fw = max(12, int(bw * (target_ms / 360.0) * prog))
                dr.rounded_rectangle([bx0, ry + 30, bx0 + fw, ry + 64], radius=10, fill=col)
                ry += 98

        # Scene 3 (8.2 -> 10.7s): Lock check + syscall drop + offline undo
        elif t < 10.7:
            lt = t - 8.2
            p = ease_out(lt / 0.55)
            dr.text((win_x0 + 44, win_y0 + 70), "BEYOND INSTALL SPEED  ·  Verified host measurements", font=f_lbl, fill=TEXT)
            cards = [
                (f"{lk['speedup']:.0f}×", "Lock check", f"hermes-agent\n{lk['ir_check_ms']:.2f} ms vs {lk['uv_check_ms']:.1f} ms uv", IR_AMBER),
                (f"{open_std/open_ir:.1f}×", "Fewer openat", f"966-mod cold import\n{open_std:,} → {open_ir} syscalls", TEAL),
                (f"{undo_ms:.2f} ms", "Offline ir undo", "Atomic generation rollback\nSimFs crash-cut tested", IR_RED),
            ]
            cx0 = win_x0 + 44
            cw = 330
            cy0 = win_y0 + 148 + int((1.0 - p) * 28)
            for idx, (val, ttl, sub, acc) in enumerate(cards):
                x = cx0 + idx * (cw + 32)
                dr.rounded_rectangle([x, cy0, x + cw, cy0 + 258], radius=18, fill=PANEL, outline=BORDER, width=2)
                dr.rounded_rectangle([x + 24, cy0 + 24, x + 76, cy0 + 30], radius=3, fill=acc)
                dr.text((x + 24, cy0 + 52), val, font=f_big, fill=TEXT)
                dr.text((x + 24, cy0 + 136), ttl, font=f_mid, fill=acc)
                dr.multiline_text((x + 24, cy0 + 180), sub, font=font(FONT_REGULAR, 16), fill=MUTED, spacing=6)

            dr.text(
                (win_x0 + 44, win_y0 + 446),
                "Also built in:  ir doctor (0.85 ms)  ·  ir audit  ·  ir oci build (4 layers, reproducible)  ·  ir mcp serve",
                font=f_sm,
                fill=MUTED,
            )

        # Scene 4 (10.7 -> 12.5s): Outro card
        else:
            p = ease_out((t - 10.7) / 0.45)
            dr.text((win_x0 + 44, win_y0 + 135), "ir", font=font(FONT_DISPLAY, 130), fill=TEXT)
            dr.rounded_rectangle([win_x0 + 168, win_y0 + 170, win_x0 + 174, win_y0 + 266], radius=3, fill=IR_RED)
            dr.text((win_x0 + 206, win_y0 + 166), "Infrarouge", font=font(FONT_DISPLAY, 64), fill=TEXT)
            dr.text((win_x0 + 208, win_y0 + 244), "uv is ultraviolet  ·  ir is infrarouge", font=font(FONT_MEDIUM, 28), fill=IR_EMBER)

            bar_w = int(860 * p)
            draw_spectrum_bar(dr, win_x0 + 44, win_y0 + 332, win_x0 + 44 + max(4, bar_w), win_y0 + 340)

            dr.text((win_x0 + 44, win_y0 + 372), "github.com/medmo13/ir", font=font(FONT_MONO_BOLD, 34), fill=TEXT)
            dr.text((win_x0 + 44, win_y0 + 424), "MIT License  ·  Written in Blood v0.0.22  ·  Built with zero hidden TLS/crypto shortcuts", font=font(FONT_REGULAR, 19), fill=MUTED)

        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg mp4 failed ({rc}): {stderr}")

    # Palette-optimized GIF from MP4
    gif_cmd = [
        "ffmpeg", "-y", "-i", str(mp4_path),
        "-vf", "fps=12,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3",
        "-loop", "0",
        str(gif_path),
    ]
    res = subprocess.run(gif_cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg gif failed: {res.stderr}")


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    d = json.loads(FINAL_JSON.read_text())
    p2 = json.loads(P2_JSON.read_text())
    build_banner(d, p2)
    print("wrote", ASSETS / "banner.png")
    build_x_card(d, p2)
    print("wrote", ASSETS / "x_benchmark_card.png")
    build_demo_video_and_gif(d, p2)
    print("wrote", ASSETS / "ir_demo.mp4")
    print("wrote", ASSETS / "ir_demo.gif")


if __name__ == "__main__":
    main()
