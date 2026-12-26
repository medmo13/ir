#!/usr/bin/env python3
"""Render publication-grade 2x2 final benchmark summary for Infrarouge (ir 0.0.16)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

FINAL_JSON = Path("/home/mohammed/Codes/ir/bench/final_ir_results.json")
P2_JSON = Path("/home/mohammed/Codes/ir/bench/phase2_results.json")
OUT_PNG = Path("/home/mohammed/Codes/ir/bench/ir_final_benchmarks.png")

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.3,
    "axes.titlesize": 10.4,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.3,
    "axes.edgecolor": "#cbd5e1",
    "axes.linewidth": 0.9,
    "grid.color": "#e2e8f0",
    "grid.linewidth": 0.7,
    "figure.facecolor": "white",
    "axes.facecolor": "#fbfdff",
})


def main() -> None:
    d = json.loads(FINAL_JSON.read_text())
    p2 = json.loads(P2_JSON.read_text()) if P2_JSON.exists() else {}

    inst = d["install_29w_966py_ms"]
    lk = d.get("lock_check", {})
    imp = d["cold_import_966_ms"]
    lzy = d["lazy_import_180mods_ms"]
    diff = d["differentiators"]

    c_pip = "#94a3b8"
    c_uv = "#f59e0b"
    c_ir = "#b91c1c"
    c_teal = "#0f766e"
    c_navy = "#1e3a8a"

    fig, axes = plt.subplots(2, 2, figsize=(12.4, 7.8), dpi=220)
    plt.subplots_adjust(left=0.14, right=0.96, top=0.92, bottom=0.10, wspace=0.33, hspace=0.40)

    # (a) Warm install of 29 wheels (966 Python files, with bytecode)
    ax = axes[0, 0]
    labels_a = [
        "pip\n(with .pyc)",
        "uv 0.11.19\n(--compile-bytecode)",
        "ir 0.0.16 hardlink\n(--compile-bytecode)",
        "ir 0.0.16\nIRPACK01 merged",
    ]
    vals_a = [
        inst["pip"],
        inst["uv_compile_bytecode"],
        inst["ir_hardlink_compile_bytecode"],
        inst["ir_irpack_merged"],
    ]
    cols_a = [c_pip, c_uv, c_ir, c_teal]
    y_a = np.arange(len(labels_a))
    bars_a = ax.barh(y_a, vals_a, color=cols_a, height=0.58, zorder=3)
    ax.set_yticks(y_a)
    ax.set_yticklabels(labels_a, fontsize=8.4)
    ax.invert_yaxis()
    ax.set_xlabel("Median wall time (ms)")
    ax.set_title("(a) Warm install of 29 wheels (966 Python files)", loc="left", pad=8)
    ax.set_xlim(0, max(vals_a) * 1.33)
    ax.grid(axis="x", zorder=0)
    uv_bc = inst["uv_compile_bytecode"]
    for i, (bar, v) in enumerate(zip(bars_a, vals_a)):
        extra = ""
        if i in (2, 3):
            extra = f"  ({uv_bc / v:.1f}x vs uv)"
        ax.text(v + max(vals_a) * 0.015, bar.get_y() + bar.get_height() / 2,
                f"{v:.1f} ms{extra}", va="center", ha="left", fontsize=8.1,
                color="#1e293b", fontweight="bold" if i >= 2 else "normal")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (b) Real lockfile check latency & binary size vs uv 0.11.19
    ax = axes[0, 1]
    ir_mb = d["binary_bytes"]["ir"] / (1024 * 1024)
    uv_mb = d["binary_bytes"]["uv"] / (1024 * 1024)
    if lk:
        cats_b = ["hermes-agent\nlock --check (ms)", "Native binary\nsize (MiB)"]
        uv_vals = [lk["uv_check_ms"], uv_mb]
        ir_vals = [lk["ir_check_ms"], ir_mb]
        # Normalize each pair to uv = 100% so both metrics read cleanly on one axis
        ir_pct = [100.0 * ir_vals[0] / uv_vals[0], 100.0 * ir_vals[1] / uv_vals[1]]
        x_b = np.arange(2)
        w = 0.34
        b1 = ax.bar(x_b - w / 2, [100.0, 100.0], width=w, color=c_uv, label="uv 0.11.19 (baseline = 100%)", zorder=3)
        b2 = ax.bar(x_b + w / 2, ir_pct, width=w, color=c_ir, label="ir 0.0.16 (libc.so.6 only)", zorder=3)
        ax.set_xticks(x_b)
        ax.set_xticklabels(cats_b, fontsize=8.5)
        ax.set_ylabel("Relative to uv 0.11.19 (%)")
        ax.set_ylim(0, 130)
        ax.grid(axis="y", zorder=0)
        ax.text(b1[0].get_x() + b1[0].get_width() / 2, 103, f"{lk['uv_check_ms']:.1f} ms", ha="center", va="bottom", fontsize=8.2, color="#1e293b")
        ax.text(b2[0].get_x() + b2[0].get_width() / 2, ir_pct[0] + 3, f"{lk['ir_check_ms']:.1f} ms\n({lk['speedup']:.1f}x faster)", ha="center", va="bottom", fontsize=8.0, color=c_ir, fontweight="bold")
        ax.text(b1[1].get_x() + b1[1].get_width() / 2, 103, f"{uv_mb:.1f} MiB", ha="center", va="bottom", fontsize=8.2, color="#1e293b")
        ax.text(b2[1].get_x() + b2[1].get_width() / 2, ir_pct[1] + 3, f"{ir_mb:.2f} MiB\n({uv_mb / ir_mb:.1f}x smaller)", ha="center", va="bottom", fontsize=8.0, color=c_ir, fontweight="bold")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0.99), frameon=False, fontsize=7.8, ncol=1)
        ax.set_title("(b) Lockfile check & binary footprint vs uv", loc="left", pad=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (c) Python 3.14.4 import latency (full 966 mods & selective 180 mods)
    ax = axes[1, 0]
    rlzy = d.get("lazy_import_180mods_realistic_ms")
    if rlzy:
        cats_c = ["Full import\n(966 mods)", "180 stub mods\n(use 1)", "180 class mods\n(use 1)"]
        base_c = [imp["std_venv"], lzy["eager"], rlzy["eager"]]
        opt_c = [imp["irpack_merged"], lzy["lazy"], rlzy["lazy"]]
    else:
        cats_c = ["Full import\n(966 modules)", "Selective import\n(180 mods, use 1)"]
        base_c = [imp["std_venv"], lzy["eager"]]
        opt_c = [imp["irpack_merged"], lzy["lazy"]]
    x_c = np.arange(len(cats_c))
    w = 0.34
    b1 = ax.bar(x_c - w / 2, base_c, width=w, color=c_pip, label="Standard / eager import", zorder=3)
    b2 = ax.bar(x_c + w / 2, opt_c, width=w, color=c_teal, label="IRPACK01 / --lazy", zorder=3)
    ax.set_xticks(x_c)
    ax.set_xticklabels(cats_c, fontsize=8.3)
    ax.set_ylabel("Median wall time (ms)")
    ax.set_title("(c) Python 3.14.4 import latency", loc="left", pad=8)
    ax.set_ylim(0, max(base_c) * 1.56)
    ax.grid(axis="y", zorder=0)
    for bar, v in zip(b1, base_c):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.9, f"{v:.1f} ms", ha="center", va="bottom", fontsize=7.8, color="#334155")
    for bar, v, bv in zip(b2, opt_c, base_c):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.9, f"{v:.1f} ms\n({bv / v:.2f}x)", ha="center", va="bottom", fontsize=7.8, color=c_teal, fontweight="bold")
    if p2 and "cold_import_966mods" in p2:
        oa_std = p2["cold_import_966mods"]["std_venv"]["syscalls"]["openat"]
        oa_pk = p2["cold_import_966mods"]["irpack_merged"]["syscalls"]["openat"]
        ax.text(0.02, 0.97, f"966-mod openat: {oa_std:,} -> {oa_pk:,} ({oa_std / oa_pk:.1f}x fewer)",
                transform=ax.transAxes, ha="left", va="top", fontsize=7.6,
                bbox={"boxstyle": "round,pad=0.30", "facecolor": "#f0fdfa", "edgecolor": "#99f6e4"})
    ax.legend(loc="upper right", bbox_to_anchor=(0.99, 0.98), frameon=False, fontsize=7.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (d) Built-in differentiators latency (ir 0.0.15)
    ax = axes[1, 1]
    labels_d = [
        "ir doctor\n(ELF/PE/Mach-O/ODR)",
        "ir undo\n(offline rollback)",
        "ir oci build\n(4-layer zstd PAX)",
        "ir bundle\n(aws-lambda zip)",
    ]
    vals_d = [
        diff["ir_doctor_us"] / 1000.0,
        diff["ir_undo_us"] / 1000.0,
        diff["ir_oci_elapsed_us"] / 1000.0,
        # Include note on pruned files in label
        max(0.05, 0.0),
    ]
    # Measure lambda zip latency proxy or show actual elapsed if present; handle cleanly:
    if "ir_bundle_elapsed_us" in diff:
        vals_d[3] = diff["ir_bundle_elapsed_us"] / 1000.0
        y_d = np.arange(len(labels_d))
        cols_d = [c_navy, c_ir, c_teal, "#475569"]
    else:
        labels_d = labels_d[:3]
        vals_d = vals_d[:3]
        y_d = np.arange(len(labels_d))
        cols_d = [c_navy, c_ir, c_teal]
    bars_d = ax.barh(y_d, vals_d, color=cols_d, height=0.55, zorder=3)
    ax.set_yticks(y_d)
    ax.set_yticklabels(labels_d, fontsize=8.4)
    ax.invert_yaxis()
    ax.set_xlabel("In-process latency (ms)")
    ax.set_title("(d) Built-in differentiators (ir 0.0.16)", loc="left", pad=8)
    ax.set_xlim(0, max(vals_d) * 1.48)
    ax.grid(axis="x", zorder=0)
    notes_d = [
        f"{vals_d[0]:.2f} ms  ({diff['ir_doctor_scanned']} bin)",
        f"{vals_d[1]:.2f} ms  (offline CAS)",
        f"{vals_d[2]:.1f} ms  (repro SHA-256)",
    ]
    if len(vals_d) == 4:
        notes_d.append(f"{vals_d[3]:.1f} ms  ({diff['ir_bundle_pruned_files']} pruned)")
    for bar, v, note in zip(bars_d, vals_d, notes_d):
        ax.text(v + max(vals_d) * 0.02, bar.get_y() + bar.get_height() / 2,
                note, va="center", ha="left", fontsize=8.0, color="#1e293b", fontweight="bold")
    ax.text(0.98, 0.95,
            f"All verified PASS: PEP 691 HTTP, tamper reject,\n"
            f"Lambda zip ({diff['ir_bundle_pruned_files']} pruned), headless .ipynb, MCP stdio",
            transform=ax.transAxes, ha="right", va="top", fontsize=7.4,
            bbox={"boxstyle": "round,pad=0.32", "facecolor": "#f1f5f9", "edgecolor": "#cbd5e1"})
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.text(
        0.5, 0.02,
        f"Linux x86-64 ext4, CPython {d['versions']['python']}  |  ir 0.0.16: {ir_mb:.2f} MiB (libc.so.6 only, 0 offline dlopen)  |  Sandbox: {diff['ir_sandbox_status']}",
        ha="center", va="center", fontsize=8.1, color="#475569",
    )

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=220)
    print(f"Saved {OUT_PNG}")


if __name__ == "__main__":
    main()
