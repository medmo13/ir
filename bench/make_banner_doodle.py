#!/usr/bin/env python3
"""Render Infrarouge (`ir`) README hero banner (`assets/banner.png`, 1600x540).

Combines Blood visual design (#100f0f matte carbon, #dc1f3a feTurbulence wet-ink
droplet & crimson stamps, Anton + OpenMono) with Imperfect Doodles principles
(strict single-stroke wobbly contours, generous empty space, sleeping doodle cat
on the 1.57 ms benchmark receipt). Reads exact values from bench/final_ir_results.json.
"""
from __future__ import annotations

import json
import random
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FINAL_JSON = ROOT / "bench" / "final_ir_results.json"
OUT_PNG = ROOT / "assets" / "banner.png"


def wobbly_rect_path(x: float, y: float, w: float, h: float, r: float = 10.0, seed: int = 1, amp: float = 1.9) -> str:
    rng = random.Random(seed)
    jx = lambda a=amp: rng.uniform(-a, a)
    jy = lambda a=amp: rng.uniform(-a, a)
    tl = max(3.0, r + rng.uniform(-2.5, 2.5))
    tr = max(3.0, r + rng.uniform(-2.5, 2.5))
    br = max(3.0, r + rng.uniform(-2.5, 2.5))
    bl = max(3.0, r + rng.uniform(-2.5, 2.5))
    p0 = (x + tl + jx(1.0), y + jy(1.1))
    p1 = (x + w * 0.52 + jx(1.4), y + jy(1.6))
    p2 = (x + w - tr + jx(1.0), y + jy(1.2))
    c_tr = (x + w + jx(1.1), y + jy(1.1), x + w + jx(1.1), y + tr + jy(1.0))
    p3 = (x + w + jx(1.5), y + h * 0.48 + jy(1.4))
    p4 = (x + w + jx(1.1), y + h - br + jy(1.0))
    c_br = (x + w + jx(1.1), y + h + jy(1.1), x + w - br + jx(1.0), y + h + jy(1.1))
    p5 = (x + w * 0.47 + jx(1.5), y + h + jy(1.6))
    p6 = (x + bl + jx(1.0), y + h + jy(1.1))
    c_bl = (x + jx(1.1), y + h + jy(1.1), x + jx(1.1), y + h - bl + jy(1.0))
    p7 = (x + jx(1.5), y + h * 0.53 + jy(1.4))
    p8 = (x + jx(1.0), y + tl + jy(1.0))
    c_tl = (x + jx(1.0), y + jy(1.0), p0[0] + rng.uniform(-0.8, 1.2), p0[1] + rng.uniform(-0.6, 0.8))
    return (
        f"M {p0[0]:.1f},{p0[1]:.1f} Q {p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f} "
        f"Q {c_tr[0]:.1f},{c_tr[1]:.1f} {c_tr[2]:.1f},{c_tr[3]:.1f} "
        f"Q {p3[0]:.1f},{p3[1]:.1f} {p4[0]:.1f},{p4[1]:.1f} "
        f"Q {c_br[0]:.1f},{c_br[1]:.1f} {c_br[2]:.1f},{c_br[3]:.1f} "
        f"Q {p5[0]:.1f},{p5[1]:.1f} {p6[0]:.1f},{p6[1]:.1f} "
        f"Q {c_bl[0]:.1f},{c_bl[1]:.1f} {c_bl[2]:.1f},{c_bl[3]:.1f} "
        f"Q {p7[0]:.1f},{p7[1]:.1f} {p8[0]:.1f},{p8[1]:.1f} "
        f"Q {c_tl[0]:.1f},{c_tl[1]:.1f} {c_tl[2]:.1f},{c_tl[3]:.1f}"
    )


def wobbly_line_path(x0: float, y0: float, x1: float, y1: float, seed: int = 1, segs: int = 5, amp: float = 1.8) -> str:
    rng = random.Random(seed)
    pts = []
    for i in range(segs + 1):
        t = i / segs
        px = x0 + (x1 - x0) * t + (0 if i in (0, segs) else rng.uniform(-amp, amp))
        py = y0 + (y1 - y0) * t + rng.uniform(-amp, amp)
        pts.append((px, py))
    d = f"M {pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(1, len(pts)):
        mx = (pts[i - 1][0] + pts[i][0]) * 0.5
        my = (pts[i - 1][1] + pts[i][1]) * 0.5 + rng.uniform(-amp * 0.5, amp * 0.5)
        d += f" Q {mx:.1f},{my:.1f} {pts[i][0]:.1f},{pts[i][1]:.1f}"
    return d


def main() -> None:
    W, H = 1600, 540
    d = json.loads(FINAL_JSON.read_text())
    inst = d["install_29w_966py_ms"]
    pip_ms = inst["pip"]
    uv_ms = inst["uv_compile_bytecode"]
    ir_hl = inst["ir_hardlink_compile_bytecode"]
    ir_pk = inst["ir_irpack_merged"]
    bin_ir = d["binary_bytes"]["ir"] / (1024 * 1024)
    bin_uv = d["binary_bytes"]["uv"] / (1024 * 1024)
    lk_ms = d["lock_check"]["ir_check_ms"]
    undo_ms = d["differentiators"]["ir_undo_us"] / 1000.0
    lazy_sp = d["lazy_import_180mods_realistic_ms"]["speedup"]

    receipt_box = wobbly_rect_path(990, 96, 510, 350, r=16, seed=515, amp=2.3)
    win_box = wobbly_rect_path(1014, 338, 456, 54, r=12, seed=888, amp=1.8)

    html = f"""<!doctype html><html><head><meta charset="utf-8">
<style>
  @font-face {{ font-family: 'BloodAnton'; src: url('https://blood-lang.org/fonts/anton.woff2') format('woff2'); }}
  @font-face {{ font-family: 'BloodMono'; src: url('https://blood-lang.org/fonts/openmono-kinky-400.woff2') format('woff2'); }}
  @font-face {{ font-family: 'BloodMonoBold'; src: url('https://blood-lang.org/fonts/openmono-brand-700.woff2') format('woff2'); font-weight: 700; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  .stamp {{ position: relative; display: inline-block; color: #090909; font-weight: 700; padding: 0.02em 0.34em; margin: 0 0.06em; z-index: 1; }}
  .stamp::before {{ content: ""; position: absolute; inset: 0.06em -0.10em; background: #dc1f3a; border-radius: 3px; z-index: -1; filter: url(#bs-stamp-ink); }}
</style>
<svg width="0" height="0" style="position:absolute"><defs>
  <filter id="blood-ink" x="-8%" y="-8%" width="116%" height="116%">
    <feTurbulence type="fractalNoise" baseFrequency="0.012 0.016" numOctaves="2" seed="3" result="n"/>
    <feDisplacementMap in="SourceGraphic" in2="n" scale="5.5" xChannelSelector="R" yChannelSelector="G"/>
  </filter>
  <filter id="bs-stamp-ink" x="-10%" y="-18%" width="120%" height="136%">
    <feTurbulence type="fractalNoise" baseFrequency="0.045 0.09" numOctaves="2" seed="7" result="n"/>
    <feDisplacementMap in="SourceGraphic" in2="n" scale="4.2" xChannelSelector="R" yChannelSelector="G"/>
  </filter>
  <filter id="hand-stroke" x="-5%" y="-5%" width="110%" height="110%">
    <feTurbulence type="fractalNoise" baseFrequency="0.022" numOctaves="2" seed="11" result="n"/>
    <feDisplacementMap in="SourceGraphic" in2="n" scale="1.9" xChannelSelector="R" yChannelSelector="G"/>
  </filter>
</defs></svg></head>
<body style="width:{W}px;height:{H}px;background:#100f0f;color:#ebe7df;overflow:hidden;position:relative;">
  <svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="position:absolute;inset:0">
    <g filter="url(#blood-ink)" transform="translate(96, 98)">
      <path d="M 28 4 A 5 5 0 0 1 36 4 L 60 48 A 32 32 0 1 1 4 48 Z" fill="#dc1f3a"/>
    </g>
    <g filter="url(#hand-stroke)">
      <path d="{receipt_box}" fill="#161514" stroke="#ebe7df" stroke-width="2.4"/>
      <g transform="translate(1275, 36)">
        <path d="M 18 62 C 8 44 20 22 44 24 L 52 10 L 63 23 Q 75 22 84 24 L 95 11 L 101 27 C 122 33 128 52 114 62 Z"
              fill="#100f0f" stroke="#ebe7df" stroke-width="2.4" stroke-linejoin="round"/>
        <path d="M 52 42 Q 58 47 64 42 M 78 42 Q 84 47 90 42" fill="none" stroke="#ebe7df" stroke-width="2.1" stroke-linecap="round"/>
        <text x="128" y="26" fill="#dc1f3a" font-family="Comic Neue, sans-serif" font-size="20" font-weight="700" transform="rotate(8 128 26)">z</text>
        <text x="145" y="14" fill="#dc1f3a" font-family="Comic Neue, sans-serif" font-size="25" font-weight="700" transform="rotate(-6 145 14)">Z</text>
      </g>
      <text x="1028" y="148" fill="#9d988f" font-family="Comic Neue, sans-serif" font-size="21" font-weight="700">29 wheels · 966 .py files (+ .pyc)</text>
      <path d="{wobbly_line_path(1028, 166, 1462, 166, seed=12, amp=1.5)}" stroke="#3b3835" stroke-width="2" fill="none"/>
      <text x="1028" y="214" fill="#8f8a81" font-family="BloodMono, Go Mono, monospace" font-size="19">pip</text>
      <text x="1340" y="214" fill="#8f8a81" font-family="BloodMono, Go Mono, monospace" font-size="19">{pip_ms:.1f} ms</text>
      <text x="1028" y="262" fill="#b5afa6" font-family="BloodMono, Go Mono, monospace" font-size="19">uv 0.11.19</text>
      <text x="1340" y="262" fill="#b5afa6" font-family="BloodMono, Go Mono, monospace" font-size="19">{uv_ms:.1f} ms</text>
      <text x="1028" y="314" fill="#ebe7df" font-family="BloodMonoBold, Go Mono, monospace" font-size="19.5">ir hardlink</text>
      <text x="1352" y="314" fill="#ff7b8b" font-family="BloodMonoBold, Go Mono, monospace" font-size="19.5">{ir_hl:.2f} ms</text>
      <path d="{win_box}" fill="#261116" stroke="#dc1f3a" stroke-width="2.4"/>
      <text x="1030" y="372" fill="#fff" font-family="BloodMonoBold, Go Mono, monospace" font-size="21">ir IRPACK01</text>
      <text x="1346" y="372" fill="#ff5c72" font-family="BloodMonoBold, Go Mono, monospace" font-size="22">{ir_pk:.2f} ms</text>
      <text x="1028" y="424" fill="#9d988f" font-family="Comic Neue, sans-serif" font-size="18.5" font-weight="700">{uv_ms/ir_pk:.1f}× faster than uv · {bin_uv/bin_ir:.1f}× smaller binary</text>
    </g>
  </svg>
  <div style="position:absolute;left:174px;top:84px;display:flex;align-items:baseline;gap:20px;">
    <span style="font-family:'BloodAnton','Inter Display',sans-serif;font-size:96px;line-height:0.95;color:#f5f2eb;">ir</span>
    <span style="font-family:'Comic Neue',sans-serif;font-size:44px;font-weight:700;color:#9d988f;">/ infrarouge</span>
  </div>
  <div style="position:absolute;left:98px;top:228px;max-width:780px;font-family:'BloodMono','Go Mono',monospace;font-size:21px;line-height:1.7;color:#ebe7df;">
    uv is ultraviolet. ir is <span class="stamp">infrarouge</span>.<br/>
    a <span class="stamp">{bin_ir:.2f} MiB</span> python package manager in <span class="stamp">blood</span>.<br/>
    <span style="font-family:'Comic Neue',sans-serif;font-size:22px;color:#9d988f;font-weight:700;">links libc only · {lk_ms:.2f} ms lock check · {undo_ms:.2f} ms undo · --lazy {lazy_sp:.2f}×</span>
  </div>
  <div style="position:absolute;left:98px;bottom:56px;font-family:'BloodMono','Go Mono',monospace;font-size:15.5px;color:#78736b;">
    github.com/medmo13/ir &nbsp;·&nbsp; v0.0.16 &nbsp;·&nbsp; blood v0.0.22 (pre-alpha) &nbsp;·&nbsp; MIT
  </div>
</body></html>"""

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tf:
        tf.write(html)
        html_path = Path(tf.name)
    try:
        subprocess.run(
            [
                "/usr/bin/google-chrome", "--headless=new", "--disable-gpu", "--ozone-platform=headless",
                "--hide-scrollbars", "--force-device-scale-factor=2", f"--window-size={W},{H}",
                f"--screenshot={OUT_PNG}", f"file://{html_path}",
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        im = Image.open(OUT_PNG).convert("RGB")
        if im.size != (W, H):
            im = im.crop((0, 0, min(im.width, W * 2), min(im.height, H * 2))).resize((W, H), Image.Resampling.LANCZOS)
            im.save(OUT_PNG, optimize=True)
        print("wrote", OUT_PNG, OUT_PNG.stat().st_size)
    finally:
        html_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
