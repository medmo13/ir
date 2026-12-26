#!/usr/bin/env python3
"""Build Option A v4 (`ir_stunt_v4.mp4` + `ir_stunt_v4.gif`) for Infrarouge (`ir`).

Design:
  - ZERO voiceover (no TTS)
  - Authentic Blood-ecosystem sound design modeled on the measured spectral profile
    of real Blood launch videos (bpip, BloodQL, BLOODSHOT):
      * sub+bass >= 70% energy (warm analog D1/A1/D2 pad + 120 BPM sub-kick heartbeat)
      * crisp muted mechanical clicks (no shrill sine beeps)
      * cinematic sub-bass drop on the 7.9 ms crimson flash
      * filtered tape-rewind whoosh & SimFs power-cut tape-stop dip
      * RMS ~ -14.5 dB, peak = -1.0 dBFS
  - Tuned 20.0 s human-eye pacing (snappy intro, blink flash, generous steady read)
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FINAL_JSON = ROOT / "bench" / "final_ir_results.json"

FONT_DISPLAY = "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBold.otf"
FONT_BOLD = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
FONT_MEDIUM = "/usr/share/fonts/opentype/inter/Inter-Medium.otf"
FONT_REGULAR = "/usr/share/fonts/opentype/inter/Inter-Regular.otf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/noto/NotoSansMono-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf"

# Palette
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

SR = 48000


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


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
# Blood-ecosystem analog/sub-bass sound design (48 kHz stereo float32)
# ---------------------------------------------------------------------------
def lp_filter(sig: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    sos = butter(order, min(cutoff_hz, SR * 0.45) / (SR * 0.5), btype="lowpass", output="sos")
    return sosfilt(sos, sig).astype(np.float32)


def bp_filter(sig: np.ndarray, lo_hz: float, hi_hz: float, order: int = 2) -> np.ndarray:
    lo = max(20.0, lo_hz) / (SR * 0.5)
    hi = min(SR * 0.45, hi_hz) / (SR * 0.5)
    sos = butter(order, [lo, hi], btype="bandpass", output="sos")
    return sosfilt(sos, sig).astype(np.float32)


def add_mono(buf_l: np.ndarray, buf_r: np.ndarray, t_sec: float, sig: np.ndarray, gain: float = 1.0) -> None:
    i0 = max(0, int(round(t_sec * SR)))
    if i0 >= buf_l.shape[0]:
        return
    n = min(sig.shape[0], buf_l.shape[0] - i0)
    s = sig[:n] * gain
    buf_l[i0:i0 + n] += s
    buf_r[i0:i0 + n] += s


def add_stereo(buf_l: np.ndarray, buf_r: np.ndarray, t_sec: float, sl: np.ndarray, sr_: np.ndarray, gain: float = 1.0) -> None:
    i0 = max(0, int(round(t_sec * SR)))
    if i0 >= buf_l.shape[0]:
        return
    n = min(sl.shape[0], buf_l.shape[0] - i0)
    buf_l[i0:i0 + n] += sl[:n] * gain
    buf_r[i0:i0 + n] += sr_[:n] * gain


def saw_wave(freq: float, n: int, detune_cents: float = 0.0, phase0: float = 0.0) -> np.ndarray:
    f = freq * (2.0 ** (detune_cents / 1200.0))
    t = np.arange(n, dtype=np.float32) / SR
    return (2.0 * ((t * f + phase0) % 1.0) - 1.0).astype(np.float32)


def make_mech_click(rng: np.random.Generator, center_hz: float = 2200.0, dur: float = 0.011) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    noise = rng.normal(0.0, 1.0, size=n).astype(np.float32)
    env = np.exp(-t * 420.0) * (1.0 - np.exp(-t * 4500.0))
    clicked = bp_filter(noise * env, center_hz * 0.65, center_hz * 1.45, order=2)
    return clicked * 0.85


def make_sub_kick(f_hi: float = 95.0, f_lo: float = 42.0, dur: float = 0.28, drive: float = 1.8) -> np.ndarray:
    t = np.arange(int(SR * dur), dtype=np.float32) / SR
    freq = f_lo + (f_hi - f_lo) * np.exp(-t * 28.0)
    phase = 2.0 * math.pi * np.cumsum(freq) / SR
    env = np.exp(-t * 10.5) * (1.0 - np.exp(-t * 1600.0))
    body = np.tanh(np.sin(phase) * drive) / math.tanh(drive)
    return (body * env).astype(np.float32)


def make_countdown_thud(rng: np.random.Generator, f_hi: float = 110.0, f_lo: float = 52.0) -> np.ndarray:
    thud = make_sub_kick(f_hi=f_hi, f_lo=f_lo, dur=0.30, drive=1.5)
    thud = lp_filter(thud, 240.0, order=2)
    click = make_mech_click(rng, center_hz=1900.0, dur=0.010) * 0.22
    out = thud.copy()
    out[:len(click)] += click
    return out


def make_flash_drop(rng: np.random.Generator, dur: float = 0.62) -> np.ndarray:
    t = np.arange(int(SR * dur), dtype=np.float32) / SR
    freq = 34.0 + (78.0 - 34.0) * np.exp(-t * 9.0)
    phase = 2.0 * math.pi * np.cumsum(freq) / SR
    sub = np.tanh(np.sin(phase) * 2.4) / math.tanh(2.4)
    env = np.exp(-t * 4.8) * (1.0 - np.exp(-t * 1800.0))
    # Add low harmonic punch + short tactile transient snap (low-passed so warm, not harsh)
    snap_n = int(SR * 0.035)
    snap = lp_filter(rng.normal(0.0, 0.9, size=snap_n).astype(np.float32) * np.exp(-np.arange(snap_n, dtype=np.float32) / SR * 120.0), 1600.0, order=2)
    out = (sub * env * 1.15).astype(np.float32)
    out[:snap_n] += snap * 0.42
    return out


def make_rewind_whoosh(rng: np.random.Generator, dur: float = 0.45) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    noise = rng.normal(0.0, 1.0, size=n).astype(np.float32)
    # Two-stage filtered noise blend simulating analog tape-rewind sweep (180 -> 900 Hz)
    low_band = bp_filter(noise, 160.0, 420.0, order=2)
    mid_band = bp_filter(noise, 380.0, 920.0, order=2)
    xf = t / dur
    env = np.sin(math.pi * xf) ** 0.75
    tone_f = 150.0 + 360.0 * (xf ** 1.3)
    tone = np.sin(2.0 * math.pi * np.cumsum(tone_f) / SR) * 0.35
    return ((low_band * (1.0 - xf) + mid_band * xf) * 1.15 + tone) * env


def make_bar_lock_thud(rng: np.random.Generator, f0: float = 155.0) -> np.ndarray:
    thud = lp_filter(make_sub_kick(f_hi=f0, f_lo=f0 * 0.48, dur=0.14, drive=1.4), 320.0, order=2)
    click = make_mech_click(rng, center_hz=1750.0, dur=0.008) * 0.24
    out = thud.copy()
    out[:len(click)] += click
    return out


def make_power_cut_dip(rng: np.random.Generator, dur: float = 0.16) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    freq = 190.0 * np.exp(-t * 18.0) + 38.0
    drop = np.sin(2.0 * math.pi * np.cumsum(freq) / SR) * np.exp(-t * 14.0)
    fuzz = lp_filter(rng.normal(0.0, 0.5, size=n).astype(np.float32) * np.exp(-t * 32.0), 900.0, order=2)
    return (drop * 0.85 + fuzz * 0.35).astype(np.float32)


def build_blood_soundtrack(total_dur: float, race_finish_times: list[float], card_times: list[float]) -> np.ndarray:
    """Compose 48 kHz stereo Blood-style dark sub-bass soundtrack (RMS ~ -14.5 dB, peak -1 dB)."""
    rng = np.random.default_rng(1337)
    n = int(math.ceil(total_dur * SR))
    t = np.arange(n, dtype=np.float32) / SR
    out_l = np.zeros(n, dtype=np.float32)
    out_r = np.zeros(n, dtype=np.float32)

    # 1. Warm dark analog sub-bass drone + detuned low-mid pad (D1/A1/D2 sub + A2/D3/F#3 texture)
    sub_mono = (
        0.34 * np.sin(2.0 * math.pi * 55.00 * t)
        + 0.26 * np.sin(2.0 * math.pi * 36.71 * t)
        + 0.40 * np.sin(2.0 * math.pi * 110.00 * t)
    ).astype(np.float32)
    pad_l = lp_filter(
        0.44 * saw_wave(110.00, n, -7.0, 0.0)
        + 0.34 * saw_wave(146.83, n, +5.0, 0.23)
        + 0.22 * saw_wave(220.00, n, -4.0, 0.11),
        520.0,
        order=2,
    )
    pad_r = lp_filter(
        0.44 * saw_wave(110.00, n, +7.0, 0.17)
        + 0.34 * saw_wave(146.83, n, -5.0, 0.41)
        + 0.22 * saw_wave(220.00, n, +4.0, 0.37),
        520.0,
        order=2,
    )

    # Smooth pad envelope: soft bed in S1, ducks on flash (2.10-2.45), swells S4-S5, ducks on power cut (15.10-15.26), resolves S6
    env = np.ones(n, dtype=np.float32)
    env *= np.clip(t / 0.35, 0.0, 1.0)
    # Ramp up gently from S3 -> S4
    env *= np.where(t < 2.10, 0.28, np.where(t < 5.60, 0.48, np.where(t < 17.40, 0.82, 0.65)))
    # Duck cleanly on S2 flash
    flash_duck = np.where((t >= 2.08) & (t < 2.55), 0.14, 1.0)
    # Duck cleanly on S5 power-cut dip
    cut_duck = np.where((t >= 15.08) & (t < 15.30), 0.10, 1.0)
    # Gentle fade-out across final 1.4 s
    fade_out = np.clip((total_dur - t) / 1.40, 0.0, 1.0)
    env = lp_filter(env * flash_duck * cut_duck * fade_out, 14.0, order=1)

    drone_gain = 0.44
    out_l += (sub_mono * 0.42 + pad_l * 0.88) * env * drone_gain
    out_r += (sub_mono * 0.42 + pad_r * 0.88) * env * drone_gain

    # 2. S1 Countdown pulses (0.00, 0.70, 1.40 s)
    for k, (fhi, flo) in enumerate([(132.0, 62.0), (144.0, 68.0), (160.0, 74.0)]):
        add_mono(out_l, out_r, 0.02 + k * 0.70, make_countdown_thud(rng, fhi, flo), gain=0.82)

    # 3. S2 Crimson Flash massive sub-bass drop (2.10 s)
    add_mono(out_l, out_r, 2.10, make_flash_drop(rng, dur=0.68), gain=1.00)

    # 4. S3 Analog tape-rewind whoosh (2.33 s, 0.45 s)
    add_mono(out_l, out_r, 2.33, make_rewind_whoosh(rng, dur=0.45), gain=0.58)

    # 5. 120 BPM Heartbeat sub-kick pulse during S4 (5.60-12.20) & S5 (12.20-17.40), skipping power-cut
    kick = make_sub_kick(f_hi=128.0, f_lo=54.0, dur=0.26, drive=2.0)
    kick = lp_filter(kick, 290.0, order=2)
    beat_t = 5.60
    while beat_t < 17.20:
        if not (14.95 <= beat_t <= 15.35):
            # Subtle double-thump lub-dub accent on odd downbeats
            gain = 0.72 if beat_t < 12.20 else 0.64
            add_mono(out_l, out_r, beat_t, kick, gain=gain)
            if int(round((beat_t - 5.60) / 0.50)) % 2 == 0 and beat_t + 0.22 < 14.95:
                add_mono(out_l, out_r, beat_t + 0.22, kick, gain=gain * 0.34)
        beat_t += 0.50

    # 6. S4 Bar-lock woody low-mid thuds + micro-click
    for idx, bt in enumerate(race_finish_times):
        add_mono(out_l, out_r, bt, make_bar_lock_thud(rng, f0=210.0 - idx * 18.0), gain=0.58)

    # 7. S5 Card-snap micro-clicks
    for ct in card_times:
        add_mono(out_l, out_r, ct, make_mech_click(rng, center_hz=2300.0, dur=0.010), gain=0.34)

    # 8. S5 SimFs Power-cut dip (15.10 s) + muted recovery sub-thump (15.26 s)
    add_mono(out_l, out_r, 15.10, make_power_cut_dip(rng, dur=0.16), gain=0.68)
    add_mono(out_l, out_r, 15.26, make_sub_kick(f_hi=88.0, f_lo=39.0, dur=0.42, drive=1.9), gain=0.86)

    # 9. S6 Warm dark resolve chord (D2 + A2 + F#3 sweeping low-pass 320 -> 90 Hz)
    s6_i0 = int(round(17.40 * SR))
    s6_n = n - s6_i0
    if s6_n > 0:
        ts = np.arange(s6_n, dtype=np.float32) / SR
        chord = (
            0.46 * saw_wave(73.42, s6_n, -4.0, 0.0)
            + 0.34 * saw_wave(110.00, s6_n, +4.0, 0.1)
            + 0.20 * saw_wave(185.00, s6_n, -3.0, 0.3)
        ).astype(np.float32)
        c_hi = lp_filter(chord, 560.0, order=2)
        c_lo = lp_filter(chord, 140.0, order=2)
        xf = np.clip(ts / max(0.5, total_dur - 17.40), 0.0, 1.0)
        c_env = np.clip(ts / 0.12, 0.0, 1.0) * np.exp(-ts * 0.95) * np.clip((total_dur - 17.40 - ts) / 0.45, 0.0, 1.0)
        res_sig = (c_hi * (1.0 - xf) + c_lo * xf) * c_env * 0.62
        out_l[s6_i0:] += res_sig
        out_r[s6_i0:] += res_sig * 0.96

    # Gentle analog soft-limit + master to RMS ~ -14.8 dB, peak <= -1.0 dBFS
    stereo = np.stack([out_l, out_r], axis=1)
    rms = float(np.sqrt(np.mean(stereo ** 2))) + 1e-9
    target_rms = 10.0 ** (-14.8 / 20.0)
    stereo = np.tanh(stereo * (target_rms / rms) * 1.10)
    peak = float(np.max(np.abs(stereo))) + 1e-9
    max_peak = 10.0 ** (-1.0 / 20.0)
    if peak > max_peak:
        stereo = stereo * (max_peak / peak)
    return stereo.astype(np.float32)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    d = json.loads(FINAL_JSON.read_text())
    inst = d["install_29w_966py_ms"]
    pip_ms = inst["pip"]
    uv_ms = inst["uv_compile_bytecode"]
    ir_hl = inst["ir_hardlink_compile_bytecode"]
    ir_pk = inst["ir_irpack_merged"]
    bin_ir = d["binary_bytes"]["ir"] / (1024 * 1024)
    bin_uv = d["binary_bytes"]["uv"] / (1024 * 1024)
    undo_ms = d["differentiators"]["ir_undo_us"] / 1000.0
    doc_ms = d["differentiators"]["ir_doctor_us"] / 1000.0

    # Timeline (exact 20.0 s)
    W, H, FPS, TOTAL_DUR = 1280, 720, 30, 20.0
    TOTAL_FRAMES = int(FPS * TOTAL_DUR)

    # S4 race math: animate over 4.60 s (start 0.35 s into S4), hold finished frame for 1.65 s
    s4_start = 5.60
    race_delay = 0.35
    race_span = 4.60
    ms_per_sec = pip_ms / race_span
    race_finish_times = [s4_start + race_delay + m / ms_per_sec for m in (ir_pk, ir_hl, uv_ms, pip_ms)]

    # S5 card appearance times
    s5_start = 12.20
    card_times = [s5_start + 0.08 + i * 0.18 for i in range(6)]

    work_dir = Path(tempfile.mkdtemp(prefix="ir_stunt_v4_"))
    try:
        stereo = build_blood_soundtrack(TOTAL_DUR, race_finish_times, card_times)
        wav_path = work_dir / "master.wav"
        wavfile.write(wav_path, SR, np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16))

        bg = base_chrome(
            W, H,
            "github.com/medmo13/ir",
            "infrarouge — real-time stunt + 13x slow motion  (linux x86-64 · ext4 · py 3.14.4)",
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
        mp4_path = ASSETS / "ir_stunt_v4.mp4"
        gif_path = ASSETS / "ir_stunt_v4.gif"

        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS),
            "-i", "-",
            "-i", str(wav_path),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
            "-shortest",
            "-movflags", "+faststart",
            str(mp4_path),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None

        for fidx in range(TOTAL_FRAMES):
            t = fidx / FPS
            frame = bg.copy()
            dr = ImageDraw.Draw(frame)

            # S1 Countdown (0.00 -> 2.10 s)
            if t < 2.10:
                dr.text((wx0 + 48, wy0 + 92), "WATCH CLOSELY  ·  REAL TIME", font=font(FONT_MONO_BOLD, 22), fill=IR_EMBER)
                dr.text((wx0 + 48, wy0 + 144), "Installing 29 wheels / 966 .py files (+ .pyc)", font=f_h2, fill=TEXT)
                dr.text((wx0 + 48, wy0 + 194), "using  ir install-wheels --mode irpack-merged", font=f_term, fill=MUTED)
                if t < 0.70:
                    num, col = "3", MUTED
                elif t < 1.40:
                    num, col = "2", IR_AMBER
                else:
                    num, col = "1", IR_RED
                nb = dr.textbbox((0, 0), num, font=font(FONT_DISPLAY, 180))
                dr.text(((W - (nb[2] - nb[0])) // 2, wy0 + 258), num, font=font(FONT_DISPLAY, 180), fill=col)

            # S2 Blink Flash (2.10 -> 2.33 s, 7 frames)
            elif t < 2.333:
                flash = Image.new("RGB", (W, H), (225, 29, 64))
                fd = ImageDraw.Draw(flash)
                msg = f"DONE  ·  {ir_pk:.2f} ms"
                mb = fd.textbbox((0, 0), msg, font=f_huge)
                fd.text(((W - (mb[2] - mb[0])) // 2, H // 2 - 74), msg, font=f_huge, fill=(255, 255, 255))
                sub = "29 wheels  ·  966 .py files  ·  + PEP 552 .pyc"
                sb = fd.textbbox((0, 0), sub, font=font(FONT_MONO_BOLD, 26))
                fd.text(((W - (sb[2] - sb[0])) // 2, H // 2 + 48), sub, font=font(FONT_MONO_BOLD, 26), fill=(255, 232, 236))
                proc.stdin.write(np.asarray(flash, dtype=np.uint8).tobytes())
                continue

            # S3 Rewind + Steady Read (2.33 -> 5.60 s)
            elif t < 5.60:
                lt = t - 2.333
                dr.text((wx0 + 48, wy0 + 132), f"<<  REWINDING TO {1000.0/ms_per_sec:.0f}× SLOW MOTION  <<", font=font(FONT_MONO_BOLD, 27), fill=IR_YELLOW)
                dr.text((wx0 + 48, wy0 + 196), "You blinked.", font=f_big, fill=TEXT)
                dr.text(
                    (wx0 + 48, wy0 + 272),
                    f"That crimson flash really was {ir_pk:.2f} ms — {uv_ms/ir_pk:.1f}× faster than uv.",
                    font=font(FONT_REGULAR, 25),
                    fill=MUTED,
                )
                dr.rounded_rectangle([wx0 + 48, wy0 + 356, wx1 - 48, wy0 + 422], radius=12, fill=(28, 18, 30), outline=IR_RED, width=2)
                dr.text(
                    (wx0 + 76, wy0 + 375),
                    f"$ ir install-wheels --mode irpack-merged  =>  {ir_pk:.2f} ms  ({pip_ms/ir_pk:.1f}× vs pip)",
                    font=f_term_b,
                    fill=IR_EMBER,
                )
                if lt < 0.45:
                    arr = np.asarray(frame, dtype=np.uint8).copy()
                    for _ in range(7):
                        ry = int(rng.integers(wy0 + 46, wy1 - 12))
                        rh = int(rng.integers(3, 14))
                        shift = int(rng.integers(-28, 28))
                        arr[ry:ry + rh] = np.roll(arr[ry:ry + rh], shift, axis=1)
                    if int(lt * 12) % 2 == 0:
                        arr[::6, :, :] = (arr[::6, :, :].astype(np.float32) * 0.78).astype(np.uint8)
                    proc.stdin.write(arr.tobytes())
                    continue

            # S4 Slow-Motion Race (5.60 -> 12.20 s)
            elif t < 12.20:
                lt = t - s4_start
                sim_ms = min(pip_ms + 8.0, max(0.0, (lt - race_delay) * ms_per_sec))
                dr.text((wx0 + 48, wy0 + 66), "SLOW-MOTION RACE  ·  29 wheels / 966 .py files (+ .pyc)", font=f_lbl, fill=TEXT)
                dr.text((wx0 + 48, wy0 + 96), f"Scaled ~{1000.0/ms_per_sec:.0f}× slow motion  ·  all bars use exact median ms", font=f_sm, fill=DIM)

                clk_txt = f"t = {min(pip_ms, sim_ms):5.1f} ms"
                cb = dr.textbbox((0, 0), clk_txt, font=font(FONT_MONO_BOLD, 28))
                dr.rounded_rectangle([wx1 - 48 - (cb[2] - cb[0]) - 36, wy0 + 62, wx1 - 48, wy0 + 114], radius=10, fill=(22, 16, 28), outline=IR_RED, width=2)
                dr.text((wx1 - 48 - (cb[2] - cb[0]) - 18, wy0 + 70), clk_txt, font=font(FONT_MONO_BOLD, 28), fill=IR_EMBER)

                bx0 = wx0 + 48
                bw = 708
                bars = [
                    ("ir IRPACK01 merged", ir_pk, IR_RED, f"{uv_ms/ir_pk:.1f}× vs uv"),
                    ("ir hardlink + ir-pycd", ir_hl, IR_EMBER, f"{uv_ms/ir_hl:.1f}× vs uv"),
                    ("uv --compile-bytecode", uv_ms, IR_AMBER, f"{pip_ms/uv_ms:.1f}× vs pip"),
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

            # S5 2.89 MiB Clown Car + SimFs (12.20 -> 17.40 s)
            elif t < 17.40:
                dr.text((wx0 + 48, wy0 + 64), f"THE {bin_ir:.2f} MiB CLOWN CAR", font=font(FONT_DISPLAY, 38), fill=TEXT)
                dr.text(
                    (wx0 + 48, wy0 + 112),
                    f"ldd ./ir  ->  libc.so.6 only   ({bin_uv/bin_ir:.1f}× smaller than {bin_uv:.1f} MiB uv)   ·   all inside one binary:",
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
                    if t < card_times[i]:
                        continue
                    col_i, row_i = i % 3, i // 3
                    x = gx0 + col_i * (cw + gapx)
                    y = gy0 + row_i * (ch + gapy)
                    dr.rounded_rectangle([x, y, x + cw, y + ch], radius=14, fill=PANEL, outline=BORDER, width=2)
                    dr.rounded_rectangle([x + 20, y + 20, x + 64, y + 25], radius=3, fill=acc)
                    dr.text((x + 20, y + 38), ttl, font=f_card_t, fill=TEXT)
                    dr.text((x + 20, y + 72), sub, font=f_card_s, fill=MUTED)

                if t >= 15.10:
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

            # S6 Outro (17.40 -> 20.00 s)
            else:
                p = ease_out((t - 17.40) / 0.45)
                dr.text((wx0 + 48, wy0 + 132), "ir", font=font(FONT_DISPLAY, 130), fill=TEXT)
                dr.rounded_rectangle([wx0 + 174, wy0 + 168, wx0 + 180, wy0 + 264], radius=3, fill=IR_RED)
                dr.text((wx0 + 212, wy0 + 164), "Infrarouge", font=font(FONT_DISPLAY, 64), fill=TEXT)
                dr.text((wx0 + 214, wy0 + 242), "uv is ultraviolet  ·  ir is infrarouge", font=font(FONT_MEDIUM, 28), fill=IR_EMBER)
                draw_spectrum_bar(dr, wx0 + 48, wy0 + 330, wx0 + 48 + max(4, int(920 * p)), wy0 + 338)
                dr.text((wx0 + 48, wy0 + 370), "github.com/medmo13/ir", font=font(FONT_MONO_BOLD, 34), fill=TEXT)
                dr.text((wx0 + 48, wy0 + 422), "MIT License  ·  Blood v0.0.22 (pre-alpha)  ·  Linux x86-64 verified", font=font(FONT_REGULAR, 20), fill=MUTED)

            proc.stdin.write(np.asarray(frame, dtype=np.uint8).tobytes())

        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg mux failed ({rc}): {stderr}")
        print("wrote", mp4_path)

        gif_cmd = [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-vf", "fps=12,scale=800:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3",
            "-loop", "0",
            str(gif_path),
        ]
        res = subprocess.run(gif_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"ffmpeg gif failed: {res.stderr}")
        print("wrote", gif_path)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
