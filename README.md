<div align="center">
  <img src="assets/banner.png" alt="Infrarouge (ir) — uv is ultraviolet, ir is infrarouge" width="100%" />

  <p>
    <strong>Infrarouge</strong> (<code>ir</code> / <code>irx</code>) is a fast, 2.72&nbsp;MiB Python package and environment manager written in <a href="https://blood-lang.org/">Blood</a>.
    <br />
    <em><code>uv</code> is ultraviolet &middot; <code>ir</code> is infrarouge.</em>
  </p>

  <p>
    <a href="docs/BENCHMARKS.md">Benchmarks</a> &middot;
    <a href="#quick-start">Quick Start</a> &middot;
    <a href="#architecture">Architecture</a> &middot;
    <a href="#security-boundaries">Security</a> &middot;
    <a href="LICENSE">MIT License</a>
  </p>
</div>

> **Status & Honest Caveats:** `ir 0.0.16` is built on **Blood `v0.0.22` (pre-alpha)** and has been verified end-to-end on **Linux x86-64 (`ext4`, Python `3.14.4`)**. External TLS, wheel SHA-256 verification, PEP 376 `RECORD` checks, and OCI digests route strictly through audited host libraries (`libcurl.so.4`, `libcrypto.so.3`, `libzstd.so.1`) loaded lazily via `dlopen` — not through unaudited pure-Blood crypto. Windows, macOS, and HPC (`Lustre`/`GPFS`) code paths are designed in `ir.fs.FsCaps` and stubbed/portable, not yet host-benchmarked.

<div align="center">
  <img src="assets/ir_stunt_v4.gif" alt="Infrarouge (ir) 20-second blink flash and slow-motion install race" width="90%" />
  <br />
  <sub>Full HD with Blood-style sound design: <a href="assets/ir_stunt_v4.mp4"><code>assets/ir_stunt_v4.mp4</code></a></sub>
</div>

---

## Why Infrarouge?

Installing the same Python wheels across virtual environments repeats two expensive steps: unpacking individual files and recompiling `.py` bytecode into `.pyc` on every fresh install. On cold import, CPython then issues thousands of `openat` and `newfstatat` calls walking `site-packages`.

**Infrarouge (`ir`)** fixes those bottlenecks at the storage, bytecode, and import layers while staying a single **2.72&nbsp;MiB** binary that links only **`libc.so.6`** on Linux:

- **Compile once, reuse everywhere (`ir-pycd`):** One warm PEP 552 `.pyc` worker compiles uncached `.py` files once into a machine-wide CAS keyed by `(py_magic, opt, free_threaded, blake3(src))`. Subsequent installs batch-link `.pyc` files via `dfd`-relative `linkat` with zero child Python spawns.
- **Hybrid `IRPACK01` `mmap` archives & zero-disk `--lazy` imports:** Pure-Python bytecode and virtual `.dist-info` live inside a single page-aligned `mmap` archive (`crc32` open-addressing index, intrusive child links, zero disk imports in `_ir_finder.py`). C extensions (`.so`/`.pyd`/`.dylib`), sibling data files, and console scripts stay on disk.
- **File-level BLAKE3 CAS & adaptive VFS (`ir.fs.FsCaps`):** Deduplicates individual files across patch releases (`v1.0.0 → v1.0.1` adds only the changed blobs) and adapts across `ext4` (`linkat`), `Btrfs`/`XFS` (`FICLONE`), `APFS` (`clonefile`), and `NTFS` (`IRPACK01` + link-limit sharding).
- **Zero-copy lockfile sidecar (`.ir/lock.bin`):** Compiles `1.25 MB` `uv.lock` TOML into a `35.7 KB` binary witness in **1.73&nbsp;ms** via SIMD `[u8]` scanning and verifies `O(R + E)` `ir lock --check` in **0.64&nbsp;ms**.
- **Crash-consistency tested:** `std.sys.SimFs` (`sim_fs_cut_sweep`) and an exhaustive BFS state-space model check verify generation commits survive power loss before updating `.ir/current-gen`.
- **Single-binary toolbox:** Built-in offline `ir undo` / `ir generations`, `ir doctor` (ELF64/PE32+/Mach-O 64 ABI/ISA/OpenMP ODR), `ir audit` (homoglyph, typo-squat, `.pth` scan), fail-closed Linux Landlock `ir run --sandbox`, zero-ZMQ `ir run nb.ipynb`, PEP 723 scripts, `ir bundle --target aws-lambda`, deterministic 4-layer `ir oci build`, and stdio `ir mcp serve`.

---

## Measured Benchmarks

<div align="center">
  <img src="assets/flir_thermal_card.png" alt="FLIR thermal benchmark card — pip white-hot, uv orange-hot, ir stone-cold" width="100%" />
</div>

All figures below come directly from [`bench/final_ir_results.json`](bench/final_ir_results.json) and [`bench/phase2_results.json`](bench/phase2_results.json) (Linux x86-64 `ext4`, Python `3.14.4`, `uv 0.11.19`, Blood `v0.0.22`). See [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) and [`notes/HILL_CLIMB_0.0.16.md`](notes/HILL_CLIMB_0.0.16.md) for methodology, `0.0.15 -> 0.0.16` progression, and reproduction.

| Benchmark | Baseline | `uv 0.11.19` | `ir 0.0.16` | Speedup / Reduction |
| --- | ---: | ---: | ---: | ---: |
| **Native binary size** (`libc.so.6` only) | — | 57.40 MiB | **2.72 MiB** | **21.1× smaller** |
| **Warm install** (29 wheels / 966 `.py`, with `.pyc`) | 318.77 ms (`pip`) | 138.91 ms | **2.92 ms** (`hardlink`) | **47.5× vs `uv`**, **109.0× vs `pip`** |
| **Warm install** (29 wheels / 966 `.py`, `IRPACK01`) | 318.77 ms (`pip`) | 138.91 ms | **1.57 ms** (`irpack-merged`) | **88.5× vs `uv`**, **203.2× vs `pip`** |
| **Warm install** (29 wheels / 966 `.py`, no `.pyc`) | 567.20 ms (`pip`) | 39.84 ms | **1.90 ms** (`hardlink`) | **21.0× vs `uv`** |
| **`hermes-agent` `lock --check`** | — | 26.20 ms (`uv.lock` 1.25 MB) | **0.64 ms** (`.ir/lock.bin` 35.7 KB) | **41.2× faster**, **35.1× smaller** |
| **`hermes-agent` `lock --compile-sidecar`** | — | — | **1.73 ms** (`1.25 MB` TOML → `.bin`) | **4.46× faster than `0.0.15`** |
| **`venv` creation** (PEP 405) | 48.47 ms (`python3 -m venv`) | 5.46 ms | **0.72 ms** | **7.6× vs `uv`**, **67.7× vs stdlib** |
| **Cold 966-module import** (wall time) | 43.01 ms (`.venv`) | — | **19.79 ms** (`IRPACK01`) | **2.17× faster** |
| **Cold 966-module import** (`openat` / `newfstatat`) | 1,023 / 3,223 | — | **36 / 79** | **28.4× / 40.8× fewer** |
| **Selective 180-mod `--lazy`** (1-line / 25-class mods) | 9.88 / 45.98 ms (eager) | — | **8.83 / 12.05 ms** (`--lazy`) | **1.12× / 3.82× faster** |
| **10-wheel patch cache** (`v1.0.0 → v1.0.1`) | — | 2.47 MiB | **1.26 MiB** (`290/300` `.pyc` hits) | **1.97× smaller** |
| **Offline `ir undo`** | — | — | **0.11 ms** (`109 µs`) | Atomic generation rollback |
| **`ir doctor`** (1 ELF binary ABI/ISA scan) | — | — | **0.39 ms** (`388 µs`) | No Python startup |
| **`ir bundle --target aws-lambda`** | — | — | **4.13 ms** (`143.4 KB` zip) | Pruned 30 files (82.4 KB) |
| **`ir oci build`** (4 layers, deterministic) | — | — | **2.59 ms** | Reproducible SHA-256 digest |

<div align="center">
  <img src="bench/ir_hill_climb_0_0_16.png" alt="Infrarouge (ir 0.0.15 -> 0.0.16) hill-climb comparison" width="100%" />
</div>

<div align="center">
  <img src="bench/ir_final_benchmarks.png" alt="Infrarouge (ir 0.0.16) 2x2 benchmark summary" width="100%" />
</div>

---

## Quick Start

### Prebuilt binary (Linux x86-64)

```sh
curl -fsSL https://github.com/medmo13/ir/releases/download/v0.0.16/ir-0.0.16-linux-x86_64.tar.gz | tar -xz
ln -sf ir irx && ./ir --version
```

### Build from source (Blood `v0.0.22`)

```sh
git clone https://github.com/medmo13/ir.git
cd ir

export PATH="/path/to/blood/bin:$PATH"
export BLOOD_CC="/path/to/blood-cc"

blood check core/ cli/
blood test core/ cli/ --all-reaching
blood lint core/ cli/
blood build ir.main -o ./ir && ln -sf ir ./irx

./ir --version
# ir 0.0.16 (Infrarouge — Blood 0.0.22)
```

### Common workflows

```sh
# Initialize a project, add wheels, lock, and sync
ir init my-app
ir add requests --project my-app
ir lock --compile-sidecar --project my-app
ir lock --check --frozen --project my-app
ir sync --project my-app --mode auto --compile-bytecode

# Fast virtualenv + IRPACK01 install from local wheels
ir venv .venv
ir install-wheels --venv .venv --mode irpack-merged --compile-bytecode ./wheels/*.whl

# Safe upgrades, inspection, and instant rollback
ir generations --venv .venv
ir undo --venv .venv
ir doctor --venv .venv
ir audit --venv .venv

# Run scripts, notebooks, or sandboxed commands
ir run script.py
ir run --sandbox --allow-write ./out script.py
ir run notebook.ipynb --out executed.ipynb

# Serverless & container outputs (daemonless)
ir bundle --target aws-lambda --venv .venv --budget-mb 250 -o lambda.zip
ir oci build --venv .venv --tag myapp:latest -o oci-out/

# Native stdio MCP server for coding agents
ir mcp serve
```

---

## CLI Overview

| Group | Commands |
| --- | --- |
| **Projects & locks** | `ir init`, `ir add`, `ir remove`, `ir sync`, `ir lock --compile-sidecar \| --check`, `ir cache dir \| clean` |
| **Environments & pip** | `ir venv`, `ir install-wheels`, `ir pip install \| list \| freeze`, `ir fetch`, `ir fs-caps` |
| **Execution** | `ir run [--lazy] [--sandbox] [--allow-write DIR] [--out OUT.ipynb]`, `irx` (symlink entrypoint) |
| **Safety & recovery** | `ir generations`, `ir undo [--to GEN]`, `ir doctor [--deep]`, `ir audit [--osv-db FILE]` |
| **Packaging & agents** | `ir bundle --target aws-lambda`, `ir oci build`, `ir mcp serve` |
| **Core utilities** | `ir pep440 <VER> [SPEC]`, `ir bench-core` |

---

## Architecture

`ir` splits cleanly into a **zero-FFI pure core** and a **thin host CLI**:

- **`core/` (`ir.core`, `caps: []`, zero FFI, WASM-ready):** PEP 503/440/508 parsing, tiered Bitset-CDCL solver, `uv.lock` / `.ir/lock.bin` codec, `IRPACK01` binary codec & zero-disk-import Python finder (`_ir_finder.py`), RFC 9110 `If-Range` / 32&nbsp;KiB Zstd dictionary helpers, ELF64/PE32+/Mach-O 64 doctor, homoglyph/typo-squat/`setup.py`/`.pth` security scanner, and exhaustive BFS crash-safety model tests.
- **`cli/` (`ir` / `irx`):** Adaptive VFS (`cli/native/ir_vfs.c`), file-level BLAKE3 CAS with `SimFs` crash tests, `ir-pycd` warm bytecode daemon, lazy `dlopen` `libcurl` + streaming `libcrypto` SHA-256 (`cli/native/ir_net.c`), fail-closed Linux Landlock sandbox (`cli/native/ir_sandbox.c`), generations/undo, project/pip/notebook runner, Lambda bundler, deterministic 4-layer OCI builder, and stdio MCP server.

---

## Security Boundaries

- **Audited crypto & TLS only:** External HTTPS (`libcurl.so.4`), wheel SHA-256 checks, PEP 376 `RECORD` verification, and OCI image digests (`libcrypto.so.3`) route through host OS libraries loaded lazily via `dlopen` (`0.00 ms` tax when offline).
- **Scoped BLAKE3:** `std.hash.blake3` is used solely for local, non-adversarial CAS deduplication and `.ir/lock.bin` dirty-state fingerprints.
- **Strict hash mode:** `Range: bytes=-65584` delta probes are hard-disabled whenever `--require-hashes` or `--verify-attestations` is enabled.
- **Fail-closed sandboxing:** `ir run --sandbox` applies Linux Landlock restrictions before `execve` and refuses execution if the sandbox cannot be enforced.

---

## Attribution & Inspiration

- [**Blood**](https://blood-lang.org/) — systems language, `SimFs` fault-injection testing, `@budget` allocation gates, and effect tracking.
- [**bpip**](https://github.com/tryalan-ai/bpip) — demonstrated compiling `.py` files once per machine in Blood and copying/linking instead of recompiling.
- [**uv**](https://github.com/astral-sh/uv) & [**pip**](https://github.com/pypa/pip) — packaging standards, `uv.lock` format interoperability, and baseline benchmarks.

## License

[MIT](LICENSE)
