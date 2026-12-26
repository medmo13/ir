# Infrarouge (`ir`) Benchmarks

All measurements reported in the README, banner, benchmark card, and demo video come directly from the JSON files committed in [`../bench/`](../bench/).

## Test Environment

| Component | Version / Setting |
| --- | --- |
| **OS / Filesystem** | Linux x86-64, `ext4` (isolated temp workspace; never touches `~/.cache/uv/`) |
| **Python** | CPython `3.14.4` |
| **Compiler** | Blood `v0.0.22` (pre-alpha) |
| **Baselines** | `uv 0.11.19 (x86_64-unknown-linux-gnu)`, `pip`, `python3 -m venv` |
| **Corpus** | 29 wheels, 966 `.py` files (319,009 B unpacked), including a CPython 3.14 C extension (`.so`), package data, and console scripts; plus a 10-wheel patch pair (`v1.0.0 → v1.0.1`, 94% identical files) |
| **Runtime libs** | `libcurl.so.4` (`8.18.0`), `libcrypto.so.3` (`3.5.5`), `libzstd.so.1` (`1.5.7`), loaded lazily via `dlopen` (`ldd ./ir` lists `libc.so.6` only) |

## Primary Results (`ir 0.0.15` — `bench/final_ir_results.json`)

| Metric | Value | Comparison |
| --- | ---: | --- |
| Binary size (`./ir`) | 3,034,424 B (2.89 MiB) | `uv`: 60,184,464 B (57.4 MiB) → **19.8× smaller** |
| Warm install (`pip`) | 345.39 ms | Baseline |
| Warm install (`uv --compile-bytecode`) | 130.513 ms | 2.6× vs `pip` |
| Warm install (`ir hardlink --compile-bytecode`) | 20.121 ms | **6.5× vs `uv`**, 17.2× vs `pip` |
| Warm install (`ir irpack-merged`) | 7.916 ms | **16.5× vs `uv`**, **43.6× vs `pip`** |
| `hermes-agent` `lock --check` (`uv`) | 48.641 ms | `uv.lock`: 1,251,371 B |
| `hermes-agent` `lock --check` (`ir`) | 1.215 ms | `.ir/lock.bin`: 35,674 B (**40.03× faster**, **35.1× smaller**) |
| Cold 966-module import (`.venv`) | 37.433 ms | Baseline |
| Cold 966-module import (`IRPACK01`) | 23.518 ms | **1.59× faster** |
| Opt-in `--lazy` 180-mod stub import | 18.541 ms | Eager: 16.919 ms (`0.91×`; honestly kept opt-in) |
| Offline `ir undo` | 378 µs (0.38 ms) | Atomic generation rollback |
| `ir doctor` (1 ELF binary) | 846 µs (0.85 ms) | ABI/ISA/OpenMP ODR scan |
| `ir audit` | 1 alert detected | Synthetic malicious fixture |
| `ir bundle --target aws-lambda` | 8,819 µs (8.82 ms) | 143,420 B zip, 30 files pruned (82,394 B) |
| `ir oci build` | 7,700 µs (7.70 ms) | 4 layers, reproducible (`sha256:2142299a…148eeb`) |
| Loopback PEP 691 HTTP fetch | Pass | Tampered wheel rejected; offline run never loads `libcurl` |
| Headless `ir run nb.ipynb` | Pass | Zero-ZMQ execution |
| `ir mcp serve` stdio | Pass | 5 MCP tools |
| `ir run --sandbox` (Landlock) | `blocked-by-kernel` | Write outside `--allow-write` denied |

## Secondary Results (`ir 0.0.11` — `bench/phase2_results.json`)

| Metric | Baseline | `uv 0.11.19` | `ir 0.0.11` | Notes |
| --- | ---: | ---: | ---: | --- |
| `venv` creation (median) | 35.528 ms (`python3 -m venv`) | 17.401 ms | **2.556 ms** | **6.8× faster than `uv`** |
| `strace` warm `ir` install | — | — | `0` `copy_file_range`, `2,079` `link`, `1` `execve` | Zero child Python spawns |
| `strace` 966-mod `openat` | 1,023 (`.venv`) | — | **37** (`IRPACK01`) | **27.6× fewer** |
| `strace` 966-mod `newfstatat` | 3,223 (`.venv`) | — | **83** (`IRPACK01`) | **38.8× fewer** |
| 10-wheel patch cache (`v1.0.0 → v1.0.1`) | — | 2,592,573 B | **1,317,818 B** | **1.97× smaller**, `+24,754 B` delta, `290/300` `.pyc` hits |

## Reproduce Locally

```sh
python3 bench/run_phase2_bench.py
python3 bench/run_full_ir_bench.py
python3 bench/plot_final.py
python3 bench/make_launch_assets.py
```

Both benchmark scripts run inside isolated `/tmp/ir_*` directories and remove temporary files on exit.
