# Infrarouge (`ir`) `0.0.15 -> 0.0.16` Autoresearch Hill-Climb Synthesis

## 1. Scope & Outside-Judge Verification Protocol

Four parallel autoresearch hill-climb tracks operated in isolated Git worktrees on disjoint file sets (`climb/install`, `climb/runtime`, `climb/solver`, `climb/quality`), merged via a zero-conflict 4-way octopus merge on `main` above safety tag/branch `pre-climb-0.0.15`, and verified by an independent outside-judge benchmark run (`bench/run_phase2_bench.py`, `bench/run_full_ir_bench.py`, and `./ir bench-core --iters 5000 --json`).

### Enforced Hard Invariants
1. **Crash-safety durability (`SimFs`):** `std.sys.Fs.sync_dir_os` flushes every mutated directory prior to `.ir/current-gen` generation swap (`cas_sim_tests.blood` positive & negative cut sweeps pass; `generations.blood` propagates `sync_dir_os` errors before `write_durable`).
2. **Cryptographic & delta boundaries:** External HTTPS, wheel SHA-256 checks, PEP 376 `RECORD` verification, and OCI image digests route strictly through audited host libraries (`libcurl.so.4`, `libcrypto.so.3`, `libzstd.so.1`) via lazy `dlopen`; `Range` delta probes remain hard-disabled under `--require-hashes` and `--verify-attestations`; `.irwm` warm metadata checks full-byte wheel BLAKE3 digests plus `verified_record` parity.
3. **Dynamic linking (`ldd ./ir`):** Links strictly `libc.so.6` (`linux-vdso.so.1`, `libc.so.6`, `ld-linux-x86-64.so.2`; `0` extra `DT_NEEDED`, `0` offline `dlopen` verified via `ir fs-caps . --json`).
4. **Pure zero-FFI core (`core/package.blood`):** `caps: []` preserved with zero FFI and zero `unsafe`.
5. **CPython 3.14.4 hybrid compatibility:** Compiled `.so` C extensions (`ExtensionFileLoader`, never lazy-wrapped), `importlib.resources.files()`, `importlib.metadata`, `inspect.getsource()`, tracebacks, console scripts, PEP 723 scripts, headless `.ipynb`, stdio MCP, and fail-closed Landlock `--sandbox` all pass.
6. **Build & test finish gate:** `blood check core/ cli/` (`ok`), `blood test core/ cli/ --all-reaching` (`43/43` passed, `0` failed, `0` refused), `blood lint core/ cli/` (`0` errors, `0` warnings; total workspace advice reduced from `48` to `2`).

---

## 2. End-to-End Outside-Judge Results (`0.0.15` vs `0.0.16` vs `uv 0.11.19`)

All measurements come from [`../bench/baseline_0_0_15_results.json`](../bench/baseline_0_0_15_results.json), [`../bench/baseline_0_0_15_phase2_results.json`](../bench/baseline_0_0_15_phase2_results.json), [`../bench/final_ir_results.json`](../bench/final_ir_results.json), and [`../bench/phase2_results.json`](../bench/phase2_results.json) on Linux x86-64 (`ext4`, CPython `3.14.4`, Blood `v0.0.22`).

| Metric | `uv 0.11.19` | `ir 0.0.15` | `ir 0.0.16` | `0.0.15 -> 0.0.16` | vs `uv 0.11.19` |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Native binary size** (`libc.so.6` only) | 60,184,464 B (57.40 MiB) | 3,034,424 B (2.89 MiB) | **2,850,104 B (2.72 MiB)** | `-184.3 KiB` (`-6.1%`) | **21.1× smaller** |
| **Warm install: `irpack-merged`** (29w / 966 `.py`) | 138.906 ms (`--compile-bytecode`) | 7.916 ms | **1.569 ms** (`1.248 ms` phase2) | **5.05× faster** | **88.5× faster** (`203×` vs `pip`) |
| **Warm install: `hardlink --compile-bytecode`** | 138.906 ms | 20.121 ms | **2.924 ms** (`2.574 ms` phase2) | **6.88× faster** | **47.5× faster** (`109×` vs `pip`) |
| **Warm install: `hardlink` (no `.pyc`)** | 39.842 ms | 17.029 ms | **1.901 ms** | **8.96× faster** | **21.0× faster** |
| **`ir venv` creation** (PEP 405) | 5.463 ms (`17.40 ms` unpinned) | 2.556 ms | **0.716 ms** | **3.57× faster** | **7.63× faster** (`67.7×` vs stdlib) |
| **`hermes-agent` `lock --check`** (`1.25 MB` `uv.lock`) | 26.199 ms (`48.64 ms` unpinned) | 1.215 ms | **0.636 ms** (`35,674 B` `.bin`) | **1.91× faster** | **41.2× faster** (`35.1×` smaller) |
| **`hermes-agent` `lock --compile-sidecar`** | — | 7.738 ms | **1.734 ms** (bit-identical SHA-256) | **4.46× faster** | — |
| **Cold 966-module import** (CPython 3.14.4) | 43.011 ms (`.venv`, `1,023 openat`) | 23.518 ms (`37 openat`) | **19.790 ms** (`36 openat`, `79 stat`) | **1.19× faster** | **2.17× vs `.venv`** (`28.4×` fewer `openat`) |
| **Selective 180-mod `--lazy`** (1-line stub, use 1) | 9.880 ms (eager) | 18.541 ms (`0.91×` loss) | **8.833 ms** (`1.12×` vs eager) | **2.10× faster** | Flipped `0.91×` loss -> **`1.12×` win** |
| **Selective 180-mod `--lazy`** (25-class mods, use 1) | 45.977 ms (eager) | — | **12.048 ms** | — | **3.82× faster than eager** |
| **Offline `ir undo`** (`gen-2 -> gen-1`) | — | 378 µs | **109 µs** | **3.47× faster** | — |
| **`ir doctor`** (1 ELF binary / 12×1 MiB `.so` venv) | — | 846 µs / 3,047 µs | **388 µs / 599 µs** | **2.18× / 5.09× faster** | — |
| **`ir bundle --target aws-lambda`** | — | 8,819 µs | **4,133 µs** (`143,420 B` zip, 30 pruned) | **2.13× faster** | — |
| **`ir oci build`** (4 deterministic Zstd layers) | — | 7,700 µs | **2,594 µs** (reproducible SHA-256) | **2.97× faster** | — |

### Self-Profiling Core Telemetry (`./ir bench-core --iters 5000 --json`)

| Subsystem Metric | Measured (`ir 0.0.16`) | Heap Allocations |
| --- | ---: | ---: |
| `irpack_lookup_ns_per_op` (CRC32 open-addressing) | **12.28 ns/op** | `0` |
| `pep440_ns_per_op` (`2× parse_packed_fast + cmp`) | **23.36 ns/op** | `0` |
| `pep503_ns` (`normalize_into`) | **28.56 ns/op** | `0` |
| `pep508_ns_per_op` (`new_marker_arena + 2× parse_marker + match`) | **262.65 ns/op** (`0.37 ns` match) | `0` |
| `lock_verify_100p_ns` (100 pkgs, 294 CSR edges) | **390.65 ns/op** | `0` |
| `irpack_build_ns_per_op` (32 modules, 4 dists) | **5.30 µs/op** | single buffer |
| `lock_decode_ns_per_op` (100 pkgs, BLAKE3 checksummed) | **6.16 µs/op** | `0` |
| `solver_ns_per_op` (`diamond_50p` / `chain_200p` / `botocore_3000v`) | **10.07 µs** (`8.28` / `22.13` / `46.64 µs`) | `0` in propagation |
| `lock_encode_ns_per_op` (auto-flagged `"bottleneck"`) | **14.05 µs/op** | pre-sized `SecureMap` |

---

## 3. Synthesis of Kept and Reverted Hypotheses Across All 4 Tracks

### Track A — Storage, VFS, `ir venv` & Warm Install (`notes/hill_climb_install.md`)
- **H1 (KEEP):** Replaced `provide { std.mem.Arena }` `CStr` wrappers with zero-Arena `[u8]` slice C entrypoints (`ir_vfs_*_s`) and batch C `mkdir` / `link`, cutting `mprotect` syscalls from `8,324` to `3` and `madvise` from `4,163` to `3` (`2.01×` install speedup).
- **H2 (KEEP):** Moved warm `stat(cas_pack)` before `.pyc` key hashing, added single-pass optimistic zero-stat warm `.pyc` batch linking (compiling only `ENOENT` misses), and moved `compute_pyc_cas_key` onto a 48-byte stack buffer (`@budget(max_heap_allocs: 0)`), reducing warm `hardlink` syscalls from `17,640` to `2,959` (`-83.2%`).
- **H3 (KEEP):** Implemented single-shot `dfd`-relative C `ir venv` scaffolding (`mkdirat`/`symlinkat`/`openat`), dropping `ir venv` to `0.716 ms` (`120–138 µs` internal).
- **H4a (REVERT):** Tested a `1 MiB` `Vec.filled` file-read scratch buffer; crossing glibc's `128 KiB` `M_MMAP_THRESHOLD` introduced `256` minor page faults and an exit `munmap` TLB shootdown (`2.60 -> 3.17 ms` regression). Reverted immediately.
- **H4b (KEEP):** Resized the reusable scratch reader to L2-resident `112 KiB` (`< 128 KiB`, `0` `mmap`/`munmap` across 29 wheels) and added the composite `<pack_hex>.irwm` warm `irpack-merged` sidecar gated on full-byte wheel BLAKE3 digests and `verified_record` parity (`1.569 ms` warm `irpack-merged`).
- **H5 (KEEP):** Added `dfd`-relative `ir_vfs_batch_deploy_at` (`mkdirat` + `linkat(cas_dfd, ..., sp_dfd, ...)`), trimming formatted path bytes by `56%`.
- **H6 & H7 (KEEP):** Added 4-way -> 8-way disjoint-wheel `pthread` `linkat` parallelism inside `ir_vfs_batch_deploy_at` for `pair_count >= 512` (using glibc 2.34+ `libc.so.6` pthreads with `0` extra `DT_NEEDED`), dropping warm `hardlink --compile-bytecode` to `2.924 ms` (`2.574 ms` phase2).
- **H8 (REVERT):** Tested 16-way `pthread` `linkat`; straddling per-package `i_rwsem` directory locks and spawning 15 `clone3` threads yielded only `+4.0%` on 20 threads while risking oversubscription on 4–8 vCPU CI runners. Reverted to 8-way H7.

### Track B — `IRPACK01` Codec, Cold Import & `--lazy` Runtime (`notes/hill_climb_runtime.md`)
- **H1 (KEEP):** Replaced `importlib.util.LazyLoader` (which pulled `importlib.util` and `threading` from disk and allocated an `RLock` + `dict.copy()` per module) with zero-disk `_IrLazyModule(type(sys))` and per-package lazy child seeding, strictly excluding C extensions.
- **H2 (KEEP):** Switched `import struct` to C builtin `from _struct import Struct` (`37 -> 36 openat`), made `_IrPack` the direct `Loader`, set `spec.cached = pack.path` (eliminating 966 `cache_from_source` calls in `_frozen_importlib`), replaced 1,932 `posixpath.join` calls with `_sp_prefix` concatenation, and sliced `mmap` via zero-copy `memoryview` for `marshal.loads`.
- **H3 (KEEP):** Rewrote `encode_irpack` as a two-pass exact-capacity single-buffer encoder (`Bytes.with_capacity(total_size)`), added canonical relpath bitflag `IRPACK_MOD_STD_RELPATH` (`eflags & 8`) and intrusive per-package child slot lists in reserved `aux[+20..+24]` (`IRPACK_FLAG_CHILD_LINKS`), and moved `_IrLazyModule` to class-level `__getattr__` / `__dir__` (`943 ns/module` `find_spec`).
- **H4 (KEEP):** Switched `ir run` child execution to `std.sys.Stream.Inherit`, guarded PEP 723 line splitting with `src.find("# /// script")`, reused warm `script-envs/<blake3>` environments, and passed `-X ir_lazy` (`sys._xoptions`) without clobbering caller environment variables.
- **H5 (KEEP):** Placed `IrPackFinder` at `sys.meta_path[0]` guarded by `frozenset(sys.builtin_module_names) ∪ _imp._frozen_module_names()`, bringing cold 966-module import to `19.79 ms` (`2.17×` vs `.venv`) and `--lazy` 180-module import to `8.83 ms` (`1.12×` on 1-line stubs) and `12.05 ms` vs `45.98 ms` (`3.82×` on 25-class modules).
- **H6 (REVERT):** Tested deferring `manifest.txt` + `mmap` open until the first non-protected `find_spec`; `site.py` immediately probes `sitecustomize`, firing `_open_packs()` anyway while adding an extra `stat`. Reverted `_open_packs` indirection while keeping unified `find_spec`.

### Track C — Lockfile `.ir/lock.bin`, Bitset-CDCL Solver & PEP 440/508 (`notes/hill_climb_solver.md`)
- **H1 (KEEP):** Replaced `toml.parse_bytes` DOM construction in `parse_uv_lock_bytes` with a single-pass quote- and escape-aware `[u8]` scanner using `std.simd.u8x32` string skipping and a 64-level register bitstack (`lf_skip_value`), plus pre-sized `SecureMap` and streamed name-pool encoding (`hermes-agent` `--compile-sidecar`: `7.74 -> 1.73 ms`, `4.46×` faster, bit-identical `35,674 B` `.ir/lock.bin`).
- **H2 (KEEP):** Added `@budget(max_heap_allocs: 0)` `verify_lock_bin_fast` + `decode_lock_bin` and unrolled `verify_lock_bin_bytes` 4-wide over constant-length `192 B` / `80 B` slices (`ir lock --check`: `1.215 -> 0.636 ms`).
- **H3 (KEEP):** Single-slice `parse_packed_detail` with instant numeric-release exit, `O(1)` pre/post/dev dispatch, allocation-free `~=` compatible comparison, and zero-alloc `[u8]` range matchers (`spec_str_matches_fast`, verified against 580 Python `packaging` oracle cases).
- **H4a (KEEP) / H4b (REVERT):** Stored unary/binary `DomLit` inline in `Clause`, packed watches into a single `watch_entries: Vec<u64>` arena, deduplicated `prop_queue`, rewound `trail_pkgs` via `trail_lim`, and added `TIER_0` single-word propagation (`chain_200p`: `22.13 µs`, `diamond_50p`: `8.28 µs`, verified across 200 seeded random graphs vs brute-force oracle). Reverted H4b lazy `cur_level > 0` branching inside `narrow_domain_to_lit` after paired A/B showed branch overhead slowed `diamond_50p` (`7.27 -> 10.93 µs`).
- **H5 (KEEP):** Replaced 252-iteration platform/Python mask loops with compile-time constants and `O(1)` 64-bit SWAR multiplication (`m12 * 0x0001_0010_0100_1001`), made `new_marker_arena()` zero-allocation until ROBDD/extra use, and added single-pass `[u8]` `parse_marker_fast` and 40-byte `Copy` `Pep508ReqSpan` (`eval_pep508_req_fast` at `0` heap allocs).

### Track D — Self-Profiling `bench-core`, Doctor/OCI/Bundle/Undo & Lint (`notes/hill_climb_quality.md`)
- **H1 (KEEP):** Bumped CLI version to `ir 0.0.16 (Infrarouge — Blood 0.0.22)` and upgraded `ir bench-core [--iters N] [--json]` with 7 subsystem `*_ns_per_op` metrics plus automatic `"bottleneck"` identification while preserving all `0.0.15` JSON keys.
- **H2 (KEEP):** Added filename extension pre-filtering (`is_native_binary_filename`), `.dist-info`/`include` skipping, 4-byte magic prefix checks on `bin/*`, and zero-copy `Fs.mmap_ro_os` scanning to `ir doctor` (`846 -> 388 µs` on 1 binary; `3,047 -> 599 µs` = `5.09×` on 12×1 MiB `.so` venv).
- **H3a (REVERT):** Tested a chunked `pread64` scratch loop for `ir bundle`; small `.py` files incurred an extra trailing EOF `pread64` syscall (`+1.4%`). Reverted.
- **H3b (KEEP):** Moved `should_prune_for_lambda` before `Fs.read` (using `lstat` for exact `pruned_bytes`), eliminated per-file `std.path.relative`, and pre-sized TAR output buffers in `ir oci build` (`ir bundle`: `8.82 -> 4.13 ms`; `ir oci build`: `7.70 -> 2.59 ms`, bit-identical 4-layer SHA-256 digest).
- **H4 & H5 (KEEP):** Direct `O(1)` `.irg` target read and `sync_dir_durable` propagation in `ir undo` (`378 -> 109 µs`), plus explicit `IoError` handling and typed request/policy structs (`WheelVerifyRequest`, `WheelRangeTailRequest`, `RangeDeltaPolicy`), reducing repo-wide `blood lint` advice from `48` to `2` (`0` errors, `0` warnings).
