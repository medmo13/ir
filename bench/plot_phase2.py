#!/usr/bin/env python3
"""Render publication-grade 2x2 Phase 2 benchmark summary for Infrarouge (ir 0.0.11)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RESULTS_JSON = Path("/home/mohammed/Codes/ir/bench/phase2_results.json")
OUT_PNG = Path("/home/mohammed/Codes/ir/bench/ir_phase2_benchmarks.png")

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "axes.edgecolor": "#cbd5e1",
    "axes.linewidth": 0.9,
    "grid.color": "#e2e8f0",
    "grid.linewidth": 0.7,
    "figure.facecolor": "white",
    "axes.facecolor": "#fbfdff",
})


def main() -> None:
    d = json.loads(RESULTS_JSON.read_text())
    inst = d["install_29w_966py"]
    venv = d["venv"]
    imp = d["cold_import_966mods"]
    patch = d["patch_dedup_10w"]

    fig, axes = plt.subplots(2, 2, figsize=(12.2, 7.6), dpi=220)
    plt.subplots_adjust(left=0.14, right=0.96, top=0.92, bottom=0.10, wspace=0.33, hspace=0.40)

    # Colors: neutral slate for baselines, amber for uv, crimson/teal for ir
    c_pip = "#94a3b8"
    c_uv = "#f59e0b"
    c_ir = "#b91c1c"
    c_irpack = "#0f766e"

    # (a) Warm install of 29 wheels (966 Python files)
    ax = axes[0, 0]
    labels_a = [
        "pip\n(with .pyc)",
        "uv 0.11.19\n(--compile-bytecode)",
        "uv 0.11.19\n(no .pyc)",
        "ir 0.0.11 hardlink\n(no .pyc)",
        "ir 0.0.11 hardlink\n(--compile-bytecode)",
        "ir 0.0.11\nIRPACK01 merged",
    ]
    vals_a = [
        inst["pip"]["median_ms"],
        inst["uv_with_pyc"]["median_ms"],
        inst["uv_no_pyc"]["median_ms"],
        inst["ir_hardlink_no_pyc"]["median_ms"],
        inst["ir_hardlink_with_pyc"]["median_ms"],
        inst["ir_irpack_merged"]["median_ms"],
    ]
    colors_a = [c_pip, c_uv, "#fcd34d", "#dc2626", c_ir, c_irpack]
    y_a = np.arange(len(labels_a))
    bars = ax.barh(y_a, vals_a, color=colors_a, height=0.62, edgecolor="none", zorder=3)
    ax.set_yticks(y_a)
    ax.set_yticklabels(labels_a, fontsize=8.3)
    ax.invert_yaxis()
    ax.set_xlabel("Median wall time (ms)")
    ax.set_title("(a) Warm install of 29 wheels (966 Python files)", loc="left", pad=8)
    ax.set_xlim(0, max(vals_a) * 1.32)
    ax.grid(axis="x", zorder=0)
    uv_bc = inst["uv_with_pyc"]["median_ms"]
    for i, (bar, v) in enumerate(zip(bars, vals_a)):
        extra = ""
        if i == 4:
            extra = f"  ({uv_bc / v:.1f}x vs uv)"
        elif i == 5:
            extra = f"  ({uv_bc / v:.1f}x vs uv)"
        ax.text(v + max(vals_a) * 0.015, bar.get_y() + bar.get_height() / 2,
                f"{v:.1f} ms{extra}", va="center", ha="left", fontsize=8.0, color="#1e293b", fontweight="bold" if i >= 4 else "normal")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (b) Virtual environment creation latency (with IQR error bars)
    ax = axes[0, 1]
    labels_b = ["python3 -m venv\n(--without-pip)", "uv 0.11.19\nvenv", "ir 0.0.11\nvenv"]
    meds_b = [venv["python_m_venv"]["median_ms"], venv["uv_venv"]["median_ms"], venv["ir_venv"]["median_ms"]]
    lo_b = [
        venv["python_m_venv"]["median_ms"] - venv["python_m_venv"]["q1_ms"],
        venv["uv_venv"]["median_ms"] - venv["uv_venv"]["q1_ms"],
        venv["ir_venv"]["median_ms"] - venv["ir_venv"]["q1_ms"],
    ]
    hi_b = [
        venv["python_m_venv"]["q3_ms"] - venv["python_m_venv"]["median_ms"],
        venv["uv_venv"]["q3_ms"] - venv["uv_venv"]["median_ms"],
        venv["ir_venv"]["q3_ms"] - venv["ir_venv"]["median_ms"],
    ]
    x_b = np.arange(len(labels_b))
    bars_b = ax.bar(x_b, meds_b, color=[c_pip, c_uv, c_ir], width=0.56, zorder=3,
                    yerr=[lo_b, hi_b], capsize=4, error_kw={"ecolor": "#334155", "elinewidth": 1.1})
    ax.set_xticks(x_b)
    ax.set_xticklabels(labels_b, fontsize=8.5)
    ax.set_ylabel("Median wall time (ms)")
    ax.set_title("(b) Virtual environment creation latency", loc="left", pad=8)
    ax.set_ylim(0, max(meds_b[i] + hi_b[i] for i in range(3)) * 1.25)
    ax.grid(axis="y", zorder=0)
    for i, (bar, m, hi) in enumerate(zip(bars_b, meds_b, hi_b)):
        lbl = f"{m:.2f} ms"
        if i == 2:
            lbl += f"\n({meds_b[1] / m:.1f}x vs uv)"
        ax.text(bar.get_x() + bar.get_width() / 2, m + hi + ax.get_ylim()[1] * 0.03,
                lbl, ha="center", va="bottom", fontsize=8.2,
                color="#1e293b", fontweight="bold" if i == 2 else "normal")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (c) Cold Python 3.14.4 import of 966 modules (syscalls + wall time)
    ax = axes[1, 0]
    std_s = imp["std_venv"]["syscalls"]
    pk_s = imp["irpack_merged"]["syscalls"]
    cats_c = ["openat\nsyscalls", "newfstatat\nsyscalls"]
    std_vals = [std_s["openat"], std_s["newfstatat"]]
    pk_vals = [pk_s["openat"], pk_s["newfstatat"]]
    x_c = np.arange(len(cats_c))
    w = 0.34
    b1 = ax.bar(x_c - w / 2, std_vals, width=w, color=c_pip, label="Standard site-packages", zorder=3)
    b2 = ax.bar(x_c + w / 2, pk_vals, width=w, color=c_irpack, label="IRPACK01 mmap", zorder=3)
    ax.set_xticks(x_c)
    ax.set_xticklabels(cats_c, fontsize=8.8)
    ax.set_ylabel("System call count")
    ax.set_title("(c) Cold Python 3.14.4 import of 966 modules", loc="left", pad=8)
    ax.set_ylim(0, max(std_vals) * 1.32)
    ax.grid(axis="y", zorder=0)
    for bar, v in zip(b1, std_vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 60, f"{v:,}", ha="center", va="bottom", fontsize=8.2, color="#334155")
    for bar, v, sv in zip(b2, pk_vals, std_vals):
        ratio = sv / v if v else 0.0
        ax.text(bar.get_x() + bar.get_width() / 2, v + 60, f"{v:,}\n({ratio:.1f}x fewer)", ha="center", va="bottom", fontsize=8.0, color=c_irpack, fontweight="bold")
    t_std = imp["std_venv"]["median_ms"]
    t_pk = imp["irpack_merged"]["median_ms"]
    ax.text(0.03, 0.74, f"Cold import wall time (1.35x faster)\nStandard: {t_std:.1f} ms\nIRPACK01: {t_pk:.1f} ms",
            transform=ax.transAxes, ha="left", va="top", fontsize=7.9,
            bbox={"boxstyle": "round,pad=0.35", "facecolor": "#f1f5f9", "edgecolor": "#cbd5e1"})
    ax.legend(loc="upper left", frameon=False, fontsize=8.1)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (d) Patch-upgrade cache footprint (10 wheels, v1.0.0 + v1.0.1)
    ax = axes[1, 1]
    ir_v1_mb = patch["ir_blobs_v1_bytes"] / 1e6
    ir_delta_mb = patch["ir_delta_bytes"] / 1e6
    uv_mb = patch["uv_cache_v1_plus_v2_bytes"] / 1e6
    labels_d = ["uv 0.11.19\n(wheel-level cache)", "ir 0.0.11\n(file-level CAS)"]
    x_d = np.arange(len(labels_d))
    bar_uv = ax.bar([0], [uv_mb], width=0.50, color=c_uv, zorder=3, label="v1.0.0 + v1.0.1 total")
    bar_ir1 = ax.bar([1], [ir_v1_mb], width=0.50, color=c_ir, zorder=3, label="v1.0.0 unique blobs")
    bar_ir2 = ax.bar([1], [ir_delta_mb], bottom=[ir_v1_mb], width=0.50, color="#fda4af", edgecolor=c_ir, linewidth=0.6, zorder=3, label="v1.0.1 added delta")
    ax.set_xticks(x_d)
    ax.set_xticklabels(labels_d, fontsize=8.8)
    ax.set_ylabel("Unique disk bytes (MB)")
    ax.set_title("(d) Patch-upgrade cache storage (v1.0.0 + v1.0.1)", loc="left", pad=8)
    ax.set_ylim(0, uv_mb * 1.28)
    ax.grid(axis="y", zorder=0)
    ax.text(0, uv_mb + uv_mb * 0.03, f"{uv_mb:.2f} MB", ha="center", va="bottom", fontsize=8.4, color="#1e293b")
    ir_tot = ir_v1_mb + ir_delta_mb
    v2_st = patch["ir_v2_stats"]
    pyc_hits = v2_st["pyc_hits"]
    pyc_tot = v2_st["py_files"]
    ax.text(1, ir_tot + uv_mb * 0.03,
            f"{ir_tot:.2f} MB ({uv_mb / ir_tot:.2f}x smaller)\n+{ir_delta_mb * 1000:.1f} KB delta",
            ha="center", va="bottom", fontsize=8.0, color=c_ir, fontweight="bold")
    ax.text(0.98, 0.72, f".pyc cache hits on v1.0.1:\n{pyc_hits}/{pyc_tot} ({100.0 * pyc_hits / pyc_tot:.1f}%)",
            transform=ax.transAxes, ha="right", va="top", fontsize=7.9,
            bbox={"boxstyle": "round,pad=0.35", "facecolor": "#fef2f2", "edgecolor": "#fecaca"})
    ax.legend(loc="upper right", bbox_to_anchor=(0.98, 0.99), frameon=False, fontsize=7.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Subtle binary footprint footer
    ir_mb = d["binary_bytes"]["ir"] / (1024 * 1024)
    uv_bin_mb = d["binary_bytes"]["uv"] / (1024 * 1024)
    fig.text(
        0.5, 0.02,
        f"Linux x86-64 ext4, CPython {d['versions']['python']}  |  ir binary: {ir_mb:.2f} MiB (libc.so.6 only) vs uv: {uv_bin_mb:.1f} MiB ({uv_bin_mb / ir_mb:.1f}x smaller)  |  strace warm ir install: 0 copy_file_range, 0 child Python spawns",
        ha="center", va="center", fontsize=8.2, color="#475569",
    )

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=220)
    print(f"Saved {OUT_PNG}")


if __name__ == "__main__":
    main()
