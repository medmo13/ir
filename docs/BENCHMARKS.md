# Infrarouge (`ir`) Benchmarks

All measurements reported in the README, hill-climb synthesis ([`../notes/HILL_CLIMB_0.0.16.md`](../notes/HILL_CLIMB_0.0.16.md)), and benchmark plots come directly from the JSON files committed in [`../bench/`](../bench/). Prior `0.0.15` outside-judge baselines are preserved side-by-side in [`../bench/baseline_0_0_15_results.json`](../bench/baseline_0_0_15_results.json) and [`../bench/baseline_0_0_15_phase2_results.json`](../bench/baseline_0_0_15_phase2_results.json).

## Test Environment

| Component | Version / Setting |
| --- | --- |
| **OS / Filesystem** | Linux x86-64, `ext4` (isolated temp workspace; never touches `~/.cache/uv/`; P-core affinity `0..11` applied identically across `pip`, `uv`, `python3`, and `ir`) |
| **Python** | CPython `3.14.4` |
| **Compiler** | Blood `v0.0.22` (pre-alpha) |
| **Baselines** | `uv 0.11.19 (x86_64-unknown-linux-gnu)`, `pip`, `python3 -m venv`, `ir 0.0.15` |
| **Corpus** | 29 wheels, 966 `.py` files (319,273 B unpacked), including a CPython 3.14 C extension (`.so`), package data, and console scripts; a 180-module realistic 25-class/module tree; and a 10-wheel patch pair (`v1.0.0 → v1.0.1`, 94% identical files) |
| **Runtime libs** | `libcurl.so.4`, `libcrypto.so.3`, `libzstd.so.1`, loaded lazily via `dlopen` (`ldd ./ir` lists `libc.so.6` only) |

## Primary Results (`ir 0.0.16` — `bench/final_ir_results.json`)

| Metric | `ir 0.0.15` | `ir 0.0.16` | Comparison vs `uv 0.11.19` / Baseline |
| --- | ---: | ---: | --- |
| Binary size (`./ir`) | 3,034,424 B (2.89 MiB) | **2,850,104 B (2.72 MiB)** | `uv`: 60,184,464 B (57.40 MiB) → **21.1× smaller** |
| Warm install (`pip`) | 345.39 ms | **318.772 ms** | Baseline |
| Warm install (`uv --compile-bytecode`) | 130.513 ms | **138.906 ms** | 2.3× vs `pip` |
| Warm install (`ir hardlink --compile-bytecode`) | 20.121 ms | **2.924 ms** | **47.5× vs `uv`**, **109.0× vs `pip`**, **6.88× vs `0.0.15`** |
| Warm install (`ir irpack-merged`) | 7.916 ms | **1.569 ms** | **88.5× vs `uv`**, **203.2× vs `pip`**, **5.05× vs `0.0.15`** |
| `hermes-agent` `lock --compile-sidecar` (`ir`) | 7.738 ms | **1.734 ms** | `1,251,371 B` `uv.lock` → `35,674 B` `.ir/lock.bin` (**4.46× vs `0.0.15`**) |
| `hermes-agent` `lock --check` (`uv`) | 48.641 ms | **26.199 ms** | `uv.lock`: 1,251,371 B |
| `hermes-agent` `lock --check` (`ir`) | 1.215 ms | **0.636 ms** | `.ir/lock.bin`: 35,674 B (**41.19× faster**, **35.1× smaller**, **1.91× vs `0.0.15`**) |
| Cold 966-module import (`.venv`) | 37.433 ms | **43.011 ms** | Baseline (`1,023 openat`, `3,223 newfstatat`) |
| Cold 966-module import (`IRPACK01`) | 23.518 ms | **19.790 ms** | **2.17× faster** (`36 openat`, `79 newfstatat`) |
| Opt-in `--lazy` 180-mod 1-line stub import | 18.541 ms (`0.91×`) | **8.833 ms** | Eager: `9.880 ms` (**1.12× faster**, **2.10× vs `0.0.15`**) |
| Opt-in `--lazy` 180-mod 25-class import | — | **12.048 ms** | Eager: `45.977 ms` (**3.82× faster**) |
| Offline `ir undo` | 378 µs | **109 µs (0.11 ms)** | **3.47× faster** atomic generation rollback |
| `ir doctor` (1 ELF binary) | 846 µs | **388 µs (0.39 ms)** | **2.18× faster** ABI/ISA/OpenMP ODR scan |
| `ir audit` | 1 alert | **1 alert** | Synthetic vulnerability fixture detected |
| `ir bundle --target aws-lambda` | 8,819 µs | **4,133 µs (4.13 ms)** | **2.13× faster** (`143,420 B` zip, 30 files / 82,394 B pruned) |
| `ir oci build` | 7,700 µs | **2,594 µs (2.59 ms)** | **2.97× faster** (4 layers, reproducible `sha256:39af5cc0…c9653e`) |
| Loopback PEP 691 HTTP fetch | Pass | **Pass** | Tampered wheel rejected (`HashMismatch`); offline `net_loaded = false` |
| Headless `ir run nb.ipynb` | Pass | **Pass** | Zero-ZMQ execution |
| `ir mcp serve` stdio | Pass | **Pass** | JSON-RPC `initialize` + `tools/list` roundtrip |
| `ir run --sandbox` (Landlock) | `blocked-by-kernel` | **`blocked-by-kernel`** | Write outside `--allow-write` denied by Linux kernel |

## Secondary Results (`ir 0.0.16` — `bench/phase2_results.json`)

| Metric | Baseline | `uv 0.11.19` | `ir 0.0.15` | `ir 0.0.16` | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| `venv` creation (median) | 48.465 ms (`python3 -m venv`) | 5.463 ms | 2.556 ms | **0.716 ms** | **7.63× faster than `uv`**, **3.57× vs `0.0.15`** |
| Warm install (`no .pyc`) | 567.200 ms (`pip`) | 39.842 ms | 17.029 ms | **1.901 ms** | **21.0× faster than `uv`**, **8.96× vs `0.0.15`** |
| Warm install (`--compile-bytecode`) | 567.200 ms (`pip`) | 115.895 ms | 23.314 ms | **2.574 ms** | **45.0× faster than `uv`**, **9.06× vs `0.0.15`** |
| Warm install (`irpack-merged`) | 567.200 ms (`pip`) | 115.895 ms | 6.216 ms | **1.248 ms** | **92.9× faster than `uv`**, **4.98× vs `0.0.15`** |
| `strace` warm `ir` install | — | — | `0` `copy_file_range`, `2,079` `link` | **`0` `copy_file_range`, `2,079` `link+linkat`, `1` `execve`** | Zero child Python spawns |
| `strace` 966-mod `openat` | 1,023 (`.venv`) | — | 37 (`IRPACK01`) | **36 (`IRPACK01`)** | **28.4× fewer** |
| `strace` 966-mod `newfstatat` | 3,223 (`.venv`) | — | 83 (`IRPACK01`) | **79 (`IRPACK01`)** | **40.8× fewer** |
| 10-wheel patch cache (`v1.0.0 → v1.0.1`) | — | 2,592,573 B | 1,317,818 B | **1,317,818 B** | **1.97× smaller**, `+24,754 B` delta, `290/300` `.pyc` hits |

## Self-Profiling Core Telemetry (`./ir bench-core --iters 5000 --json`)

| Metric | Value (`ir 0.0.16`) | Allocations |
| --- | ---: | ---: |
| `irpack_lookup_ns_per_op` | **12.28 ns/op** | `0` |
| `pep440_ns_per_op` | **23.36 ns/op** | `0` |
| `pep503_ns` | **28.56 ns/op** | `0` |
| `pep508_ns_per_op` (`marker_ns`) | **262.65 ns/op** (`0.37 ns/op`) | `0` |
| `lock_verify_100p_ns` | **390.65 ns/op** | `0` |
| `irpack_build_ns_per_op` | **5,295.80 ns/op** | single buffer |
| `lock_decode_ns_per_op` | **6,163.86 ns/op** | `0` |
| `solver_ns_per_op` (`diamond_50p` / `chain_200p` / `botocore_3000v`) | **10,072.54 ns/op** (`8.28` / `22.13` / `46.64 µs`) | `0` in propagation |
| `lock_encode_ns_per_op` (`bottleneck`) | **14,052.72 ns/op** | pre-sized `SecureMap` |

## Reproduce Locally

```sh
python3 bench/run_phase2_bench.py
python3 bench/run_full_ir_bench.py
./ir bench-core --iters 5000 --json
python3 bench/plot_final.py
python3 bench/plot_hill_climb_0_0_16.py
```

Both benchmark scripts run inside isolated `/tmp/ir_*` directories and remove temporary files on exit.
