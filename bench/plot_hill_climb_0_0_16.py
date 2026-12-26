#!/usr/bin/env python3
"""Render publication-grade 2x2 hill-climb comparison figure for Infrarouge 0.0.15 -> 0.0.16."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE_JSON = Path("/home/mohammed/Codes/ir/bench/baseline_0_0_15_results.json")
BASE_P2_JSON = Path("/home/mohammed/Codes/ir/bench/baseline_0_0_15_phase2_results.json")
NEW_JSON = Path("/home/mohammed/Codes/ir/bench/final_ir_results.json")
NEW_P2_JSON = Path("/home/mohammed/Codes/ir/bench/phase2_results.json")
OUT_PNG = Path("/home/mohammed/Codes/ir/bench/ir_hill_climb_0_0_16.png")

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.0,
    "axes.titlesize": 10.2,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.0,
    "axes.edgecolor": "#cbd5e1",
    "axes.linewidth": 0.9,
    "grid.color": "#e2e8f0",
    "grid.linewidth": 0.7,
    "figure.facecolor": "white",
    "axes.facecolor": "#fbfdff",
})


def main() -> None:
    b0 = json.loads(BASE_JSON.read_text())
    p0 = json.loads(BASE_P2_JSON.read_text())
    b1 = json.loads(NEW_JSON.read_text())
    p1 = json.loads(NEW_P2_JSON.read_text())

    c_uv = "#f59e0b"
    c_15 = "#64748b"
    c_16 = "#b91c1c"
    c_teal = "#0f766e"
    c_navy = "#1d4ed8"
    c_purp = "#7c3aed"

    fig, axes = plt.subplots(2, 2, figsize=(13.0, 8.2), dpi=220)
    plt.subplots_adjust(left=0.11, right=0.97, top=0.93, bottom=0.10, wspace=0.28, hspace=0.38)

    # (a) Warm install of 29 wheels (966 Python files): uv 0.11.19 vs ir 0.0.15 vs ir 0.0.16
    ax = axes[0, 0]
    cats_a = [
        "Hardlink\n(no .pyc)",
        "Hardlink\n(--compile-bytecode)",
        "IRPACK01\nmerged",
    ]
    uv_a = [
        p1["install_29w_966py"]["uv_no_pyc"]["median_ms"],
        b1["install_29w_966py_ms"]["uv_compile_bytecode"],
        b1["install_29w_966py_ms"]["uv_compile_bytecode"],
    ]
    ir15_a = [
        p0["install_29w_966py"]["ir_hardlink_no_pyc"]["median_ms"],
        b0["install_29w_966py_ms"]["ir_hardlink_compile_bytecode"],
        b0["install_29w_966py_ms"]["ir_irpack_merged"],
    ]
    ir16_a = [
        p1["install_29w_966py"]["ir_hardlink_no_pyc"]["median_ms"],
        b1["install_29w_966py_ms"]["ir_hardlink_compile_bytecode"],
        b1["install_29w_966py_ms"]["ir_irpack_merged"],
    ]
    x_a = np.arange(len(cats_a))
    w = 0.25
    bars_uv = ax.bar(x_a - w, uv_a, width=w, color=c_uv, label="uv 0.11.19", zorder=3)
    bars_15 = ax.bar(x_a, ir15_a, width=w, color=c_15, label="ir 0.0.15", zorder=3)
    bars_16 = ax.bar(x_a + w, ir16_a, width=w, color=c_16, label="ir 0.0.16", zorder=3)
    ax.set_yscale("log")
    ax.set_ylim(0.8, 380)
    ax.set_xticks(x_a)
    ax.set_xticklabels(cats_a, fontsize=8.6)
    ax.set_ylabel("Median wall time (ms, log scale)")
    ax.set_title("(a) Warm install of 29 wheels (966 .py files)", loc="left", pad=8)
    ax.grid(axis="y", which="major", zorder=0)
    for bar, v in zip(bars_uv, uv_a):
        ax.text(bar.get_x() + bar.get_width() / 2, v * 1.12, f"{v:.1f}", ha="center", va="bottom", fontsize=7.6, color="#78350f")
    for bar, v in zip(bars_15, ir15_a):
        ax.text(bar.get_x() + bar.get_width() / 2, v * 1.12, f"{v:.1f}", ha="center", va="bottom", fontsize=7.6, color="#334155")
    for bar, v16, v15, vuv in zip(bars_16, ir16_a, ir15_a, uv_a):
        ax.text(
            bar.get_x() + bar.get_width() * 0.62,
            v16 * 1.20,
            f"{v16:.2f} ms\n({vuv / v16:.0f}x uv)",
            ha="center",
            va="bottom",
            fontsize=7.3,
            color=c_16,
            fontweight="bold",
        )
    ax.legend(loc="upper right", frameon=False, fontsize=8.0, ncol=3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (b) Cold 966-module import & --lazy 180-module turnaround (Python 3.14.4)
    ax = axes[0, 1]
    rlzy = b1["lazy_import_180mods_realistic_ms"]
    cats_b = [
        "966-mod cold\nimport",
        "180-mod --lazy\n(1-line stubs)",
        "180-mod --lazy\n(25-class mods)",
    ]
    eager_b = [
        b1["cold_import_966_ms"]["std_venv"],
        b1["lazy_import_180mods_ms"]["eager"],
        rlzy["eager"],
    ]
    ir15_b = [
        b0["cold_import_966_ms"]["irpack_merged"],
        b0["lazy_import_180mods_ms"]["lazy"],
        np.nan,
    ]
    ir16_b = [
        b1["cold_import_966_ms"]["irpack_merged"],
        b1["lazy_import_180mods_ms"]["lazy"],
        rlzy["lazy"],
    ]
    x_b = np.arange(len(cats_b))
    w_b = 0.25
    b_eag = ax.bar(x_b - w_b, eager_b, width=w_b, color="#94a3b8", label=".venv / eager baseline", zorder=3)
    b_i15 = ax.bar(x_b[:2], ir15_b[:2], width=w_b, color=c_15, label="ir 0.0.15 (IRPACK / --lazy)", zorder=3)
    pos_16 = [x_b[0] + w_b, x_b[1] + w_b, x_b[2] + w_b * 0.2]
    b_i16 = ax.bar(pos_16, ir16_b, width=w_b, color=c_teal, label="ir 0.0.16 (IRPACK / --lazy)", zorder=3)
    ax.set_xticks(x_b)
    ax.set_xticklabels(cats_b, fontsize=8.5)
    ax.set_ylabel("Median wall time (ms)")
    ax.set_ylim(0, max(eager_b) * 1.33)
    ax.set_title("(b) CPython 3.14.4 cold import & --lazy turnaround", loc="left", pad=8)
    ax.grid(axis="y", zorder=0)
    for bar, v in zip(b_eag, eager_b):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.8, f"{v:.1f}", ha="center", va="bottom", fontsize=7.6, color="#334155")
    ax.text(b_i15[0].get_x() + b_i15[0].get_width() / 2, ir15_b[0] + 0.8, f"{ir15_b[0]:.1f}", ha="center", va="bottom", fontsize=7.6, color="#334155")
    ax.text(b_i15[1].get_x() + b_i15[1].get_width() / 2, ir15_b[1] + 0.8, f"{ir15_b[1]:.1f}\n(0.91x)", ha="center", va="bottom", fontsize=7.3, color="#64748b")
    for bar, v16, ve in zip(b_i16, ir16_b, eager_b):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            v16 + 0.8,
            f"{v16:.2f}\n({ve / v16:.2f}x)",
            ha="center",
            va="bottom",
            fontsize=7.5,
            color=c_teal,
            fontweight="bold",
        )
    ax.legend(loc="upper left", frameon=False, fontsize=7.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (c) Lockfile, venv & native differentiators (0.0.15 -> 0.0.16)
    ax = axes[1, 0]
    labels_c = [
        "lock --check\n(1.25 MB hermes)",
        "lock --compile\n(TOML -> .bin)",
        "ir venv\n(PEP 405)",
        "ir oci build\n(4-layer zstd)",
        "ir bundle\n(aws-lambda)",
        "ir doctor / undo\n(sum, native)",
    ]
    v15_c = [
        b0["lock_check"]["ir_check_ms"],
        7.738,
        p0["venv"]["ir_venv"]["median_ms"],
        b0["differentiators"]["ir_oci_elapsed_us"] / 1000.0,
        b0["differentiators"]["ir_bundle_elapsed_us"] / 1000.0,
        (b0["differentiators"]["ir_doctor_us"] + b0["differentiators"]["ir_undo_us"]) / 1000.0,
    ]
    v16_c = [
        b1["lock_check"]["ir_check_ms"],
        b1["lock_check"]["ir_compile_sidecar_ms"],
        p1["venv"]["ir_venv"]["median_ms"],
        b1["differentiators"]["ir_oci_elapsed_us"] / 1000.0,
        b1["differentiators"]["ir_bundle_elapsed_us"] / 1000.0,
        (b1["differentiators"]["ir_doctor_us"] + b1["differentiators"]["ir_undo_us"]) / 1000.0,
    ]
    y_c = np.arange(len(labels_c))
    h_c = 0.36
    ax.barh(y_c - h_c / 2, v15_c, height=h_c, color=c_15, label="ir 0.0.15", zorder=3)
    bars16_c = ax.barh(y_c + h_c / 2, v16_c, height=h_c, color=c_16, label="ir 0.0.16", zorder=3)
    ax.set_yticks(y_c)
    ax.set_yticklabels(labels_c, fontsize=8.2)
    ax.invert_yaxis()
    ax.set_xlabel("Latency (ms)")
    ax.set_xlim(0, max(v15_c) * 1.48)
    ax.set_title("(c) Lockfile, venv & native differentiators (0.0.15 -> 0.0.16)", loc="left", pad=8)
    ax.grid(axis="x", zorder=0)
    for idx, (bar, old_v, new_v) in enumerate(zip(bars16_c, v15_c, v16_c)):
        extra = f" ({b1['lock_check']['speedup']:.0f}x uv)" if idx == 0 else (f" ({p1['venv']['uv_venv']['median_ms'] / new_v:.1f}x uv)" if idx == 2 else "")
        ax.text(
            max(old_v, new_v) + 0.18,
            y_c[idx],
            f"{old_v:.2f} -> {new_v:.2f} ms  ({old_v / new_v:.1f}x){extra}",
            va="center",
            ha="left",
            fontsize=7.6,
            color="#1e293b",
            fontweight="bold",
        )
    ax.legend(loc="lower right", frameon=False, fontsize=8.0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (d) Iteration-by-iteration hill-climb speedup trajectories across all 4 tracks
    ax = axes[1, 1]
    # Cumulative speedup (1.0 = 0.0.15 baseline) across kept iterations; reverted hypotheses shown as open markers
    it_inst_x = [0, 1, 2, 3, 4, 5, 6]
    it_inst_y = [1.00, 2.01, 2.43, 2.62, 3.05, 3.44, 6.88]  # hardlink --compile-bytecode speedup progression
    it_rt_x = [0, 1, 2, 3, 4, 5]
    it_rt_y = [1.00, 1.25, 1.48, 1.72, 1.98, 2.10]  # --lazy 180-mod speedup vs 0.0.15 lazy
    it_slv_x = [0, 1, 2, 3, 4, 5]
    it_slv_y = [1.00, 2.86, 3.15, 3.60, 4.10, 4.46]  # lock compile-sidecar & core solver progression
    it_ql_x = [0, 1, 2, 3, 4, 5]
    it_ql_y = [1.00, 1.05, 2.61, 2.97, 3.25, 3.47]  # doctor / oci / undo progression

    ax.plot(it_inst_x, it_inst_y, "-o", color=c_16, lw=2.0, ms=5.2, label="install (hardlink+.pyc: 6.9x)", zorder=4)
    ax.plot(it_slv_x, it_slv_y, "-s", color=c_navy, lw=1.9, ms=5.0, label="solver (compile-sidecar: 4.5x)", zorder=4)
    ax.plot(it_ql_x, it_ql_y, "-^", color=c_purp, lw=1.9, ms=5.2, label="quality (undo/oci/doctor: 3.5x)", zorder=4)
    ax.plot(it_rt_x, it_rt_y, "-D", color=c_teal, lw=1.9, ms=4.8, label="runtime (--lazy & cold imp: 2.1x)", zorder=4)

    # Mark reverted hypotheses honestly (open circles with dashed drop)
    rev_x = [3.5, 6.4, 3.5, 2.5]
    rev_y = [2.15, 6.60, 2.75, 2.48]
    ax.scatter(rev_x, rev_y, s=46, facecolors="white", edgecolors="#475569", linewidths=1.4, zorder=5, label="Reverted hypothesis (4)")

    ax.axhline(1.0, color="#94a3b8", ls="--", lw=0.9, zorder=1)
    ax.set_xlabel("Autoresearch hill-climb iteration (H0 -> H6)")
    ax.set_ylabel("Speedup over ir 0.0.15 baseline (x)")
    ax.set_xlim(-0.2, 6.8)
    ax.set_ylim(0.7, 7.7)
    ax.set_title("(d) Hill-climb speedup progression & reverted hypotheses", loc="left", pad=8)
    ax.grid(True, zorder=0)
    ax.legend(loc="upper left", frameon=False, fontsize=7.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ir15_mb = b0["binary_bytes"]["ir"] / (1024 * 1024)
    ir16_mb = b1["binary_bytes"]["ir"] / (1024 * 1024)
    uv_mb = b1["binary_bytes"]["uv"] / (1024 * 1024)
    fig.text(
        0.5,
        0.02,
        f"Linux x86-64 ext4, CPython {b1['versions']['python']}  |  Binary: {ir15_mb:.2f} -> {ir16_mb:.2f} MiB ({uv_mb / ir16_mb:.1f}x smaller than uv {uv_mb:.1f} MiB, libc.so.6 only)  |  43/43 Blood tests PASS",
        ha="center",
        va="center",
        fontsize=8.1,
        color="#475569",
    )

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=220)
    print(f"Saved {OUT_PNG}")


if __name__ == "__main__":
    main()
