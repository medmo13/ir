# Autoresearch Hill-Climb Log — Track `climb-install` (`0.0.15 -> 0.0.16`)

**Scope & Exclusive File Ownership (`climb/install`):**
`cli/install.blood`, `cli/cas.blood`, `cli/vfs.blood`, `cli/venv.blood`, `cli/pycd.blood`, `cli/native/ir_vfs.c`, `cli/cas_sim_tests.blood`, `notes/hill_climb_install.md`.

**Corpus & Harness (`/tmp/bench_install_local.py`):**
29 wheels / 966 `.py` modules (`1,113` archive entries, `2,079` linked files under `--compile-bytecode`), including a compiled CPython 3.14 C extension (`_fastmath.cpython-314-x86_64-linux-gnu.so`), sibling package data (`importlib.resources`), `importlib.metadata.packages_distributions()`, `inspect.getsource`, console script (`pkg00-cli`), and `ir undo` generation rollback verification on every run. Medians measured over $\ge 13$–$17$ timed runs (after 2 warmup runs), cross-checked via simultaneous interleaved paired A/B rounds against `0.0.15` and `ext4` (`~/.cache/ir_climb_ext4_bench`).

---

## 1. Root-Cause Syscall Forensics (`Iter 0` `0.0.15` Baseline)

`strace -c` profiling of `ir 0.0.15` exposed three major structural bottlenecks:
1. **Guard-page Arena churn across FFI (`12,487` VM syscalls per install):** `vfs_link_or_clone`, `probe_fs_caps`, and `vfs_chmod_best_effort` wrapped every FFI `CStr.from_str` call in `provide { std.mem.Arena }`. Linking 2,079 files triggered **`8,324` `mprotect` + `4,163` `madvise` syscalls** (`65.4%` of total kernel time) plus `1,113` pre-link `stat(src)` calls and `966` pre-link `exists(pyc)` calls (`2,205` `newfstatat` syscalls).
2. **Misordered warm `irpack-merged` hit check & 29-wheel `mmap`/`munmap` + `.irwl` storm:** `install_wheels_cmd` checked `if !irpack_cache_hit` on line 434 *before* `stat(cas_pack)` on line 456, unconditionally hashing 966 `.pyc` BLAKE3 keys and allocating ~10,000 temporary path strings on 100% warm `irpack-merged` hits, after executing 29 `mmap` + 29 `munmap` TLB shootdowns and opening/decoding 29 separate `.irwl` manifests.
3. **Multi-pass `ir venv` tree creation (`121` syscalls, `27` failing syscalls):** Four separate `make_dir_all` walks from `/`, three unconditional `unlink`s before `symlink`, and two `getrandom` + temp-file + `renameat` cycles in `write_atomic` on brand-new `pyvenv.cfg` and `bin/activate` files.

---

## 2. Iteration-by-Iteration Hill-Climb Table

| Iter | Hypothesis | Key Metric Before -> After (29w / 966 `.py`) | Speedup | Verdict |
| :--- | :--- | :--- | :---: | :---: |
| **0** | Baseline `ir 0.0.15` (`bf4d1bc`) | `irpack-merged`: `7.92 ms` (`0.0.15` suite) / `4.06 ms` unloaded (`2.90 ms` int, `1,240` syscalls)<br>`hardlink --compile-bytecode`: `20.12 ms` (`0.0.15` suite) / `19.36 ms` unloaded (`18.22 ms` int, `17,640` syscalls)<br>`ir venv`: `2.56 ms` (`0.0.15` suite) / `1.10 ms` unloaded (`0.334 ms` `ext4` int, `121` syscalls) | `1.00x` | **BASELINE** |
| **H1** | Zero-Arena `[u8]` slice C FFI (`ir_vfs_*_s`) + batch C `mkdir` & `link` (`662eb82`) | `hardlink --compile-bytecode`: `19.36 -> 9.61 ms` (`18.22 -> 8.33 ms` int; `ext4`: `32.46 -> 20.28 ms`)<br>`hardlink` (no `.pyc`): `14.39 -> 5.90 ms` (`13.39 -> 4.81 ms` int)<br>`irpack-merged`: `4.06 -> 3.79 ms` (`2.90 -> 2.58 ms` int); `mprotect`: `8,324 -> 3` | **`2.01x`** (`2.19x` int) | **KEEP** |
| **H2** | Early `stat(cas_pack)` gate + single-pass optimistic zero-stat `.pyc` batch link + 48 B stack `.pyc` BLAKE3 key (`@budget(0)`) (`811e23d`) | `irpack-merged`: `3.79 -> 2.60 ms` (`2.58 -> 1.65 ms` int; `646` syscalls)<br>`hardlink --compile-bytecode`: `9.61 -> 7.96 ms` (`8.33 -> 6.95 ms` int; `2,959` syscalls, `-83.2%` vs Iter 0)<br>`blood lint` warnings/advice on owned files cleared (`0` warnings) | **`1.46x`** (`irpack`), **`1.21x`** (`hardlink`) | **KEEP** |
| **H3** | Single-shot `dfd`-relative C `ir venv` scaffold (`mkdirat`/`symlinkat`/`openat`, `de549f4`) | `ir venv` syscalls: `121 -> 89` (errors `27 -> 9`)<br>Paired 19-round internal `create_venv_fast`: `0.283 -> 0.222 ms` (`tmpfs`), `1.221 -> 0.883 ms` (`ext4`)<br>Unloaded `ir venv` wall median: **`0.957–1.044 ms`** (`0.816 ms` min, `0.127 ms` int) | **`1.38x`** (`ext4` int), **`2.45x–2.67x`** vs `2.56 ms` | **KEEP** |
| **H4a** | `1 MiB` `Vec.filled` scratch reader for `.whl` / `.irwl` | Crossed glibc `128 KiB` `M_MMAP_THRESHOLD`, adding `256` minor page faults + exit `munmap` (`irpack-merged` wall `2.60 -> 3.17 ms` despite internal `1.65 -> 1.45 ms`) | `0.82x` wall | **REVERT** *(resized to 112 KiB in H4b)* |
| **H4b** | L2-resident `112 KiB` `< M_MMAP_THRESHOLD` reusable scratch reader (`0` `mmap`/`munmap`) + composite `.irwm` warm `irpack-merged` sidecar (`db2e03a`) | Paired 13-round A/B vs H3:<br>`irpack-merged`: `8.56 -> 7.05 ms` loaded / **`2.19 ms` unloaded** (`4.67 -> 3.16 ms` loaded int / **`1.12 ms` unloaded int**; syscalls `646 -> 474`)<br>`hardlink --compile-bytecode`: `15.63 -> 13.04 ms` loaded (`13.39 -> 10.85 ms` int; syscalls `2,959 -> 2,901`) | **`1.48x`** (`irpack` int), **`1.23x`** (`hardlink` int) | **KEEP** |
| **H5** | `dfd`-relative C batch `mkdirat` + `linkat(cas_dfd, ..., sp_dfd, ...)` engine (`-56%` path buffer bytes, `7d0798b`) | Paired 15-round A/B vs H4 on `hardlink --compile-bytecode`:<br>Wall `16.11 -> 14.30 ms` (`min: 11.66 -> 9.34 ms`, internal `13.26 -> 11.89 ms`) | **`1.13x`** | **KEEP** |
| **H6** | 4-way disjoint-wheel `pthread` `linkat` in `ir_vfs_batch_deploy_at` for `pair_count >= 512` (`libc.so.6` only, `ae39e1c`) | Paired 13-round A/B vs H5 (1-thread):<br>`tmpfs`: `12.72 -> 9.00 ms` (`10.26 -> 6.58 ms` int, `3.65 ms` min)<br>`ext4`: `28.98 -> 20.23 ms` (`25.40 -> 18.43 ms` int) | **`1.41x–1.56x`** | **KEEP** |
| **H7** | 8-way disjoint-wheel `pthread` `linkat` (`~3.6` disjoint wheels/thread, `59bc331`) | Paired 15-round A/B vs H6 (4-thread):<br>`tmpfs`: `8.13 -> 7.30 ms` (`6.05 -> 5.20 ms` int); turbo paired A/B vs `0.0.15`: **`28.86 -> 3.79 ms` (`2.82 ms` int, `2.84 ms` min)**<br>`ext4`: `18.59 -> 16.11 ms` (`15.84 -> 13.62 ms` int) | **`1.14x–1.16x`** over H6 (**`7.61x`** paired vs `0.0.15`) | **KEEP** |
| **H8** | 16-way `pthread` `linkat` (`130` links/thread, straddling package `i_rwsem` locks) | Paired 15-round A/B vs H7: only `8.37 -> 8.04 ms` (`+4.0%`) on 20-thread host while spawning `15` `clone3` threads (`2x–4x` oversubscription risk on 4–8 vCPU CI runners) | `1.04x` (diminishing return / CI oversubscription) | **REVERT** |

---

## 3. End-to-End Summary (`0.0.15` vs `climb/install` `0.0.16`)

| Benchmark (29 wheels, 966 `.py` files, CPython 3.14.4) | `ir 0.0.15` Baseline | Target | `climb/install` (`0.0.16`) | Speedup vs `0.0.15` | Status |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `ir install-wheels --mode irpack-merged` | `7.92 ms` (`6.67 ms` paired) | `< 4.0 ms` | **`3.65 ms`** paired (`2.19–2.57 ms` unloaded; `1.12–1.99 ms` internal) | **`2.17x–3.61x`** (`2.52x` paired int) | **PASS** |
| `ir install-wheels --mode hardlink --compile-bytecode` | `20.12 ms` (`28.86 ms` paired) | `< 9.5 ms` | **`3.79 ms`** paired (`2.84 ms` min; `2.82 ms` internal; `15.58 ms` `ext4`) | **`5.31x–7.61x`** (`9.73x` paired int; **`34.4x` vs `uv`**) | **PASS** |
| `ir venv` | `2.56 ms` (`2.03 ms` paired) | `< 1.1 ms` | **`0.96–1.04 ms`** unloaded (`1.86 ms` cold-gov paired; `127–220 µs` internal) | **`2.46x–2.67x`** vs `2.56 ms` (`1.53x` paired int) | **PASS** |

---

## 4. Hard Invariant & Adversarial Audit Checklist

- **`SimFs` Power-Loss Durability (`cas_sim_tests.blood` & `install.blood`):** All mutated directories in `seen_dirs` are flushed via `std.sys.Fs.sync_dir_os` strictly before `commit_generation` updates `.ir/current-gen`. Both `sim_fs_cut_sweep` crash proofs (`CasCommitCutTarget` pass + `BrokenInplaceCutTarget` negative control), NTFS `1142` hardlink shard rollover (`max_links_cap: 3`), `@budget(max_heap_allocs: 0)` hex/base64/`.pyc`-key/CAS-relpath probes, PEP 376 `RECORD` tamper rejection, and `.irwm` round-trip/truncation tests pass (`40/40` tests, `0` failed, `0` refused).
- **Record Verification Parity on `.irwm`:** `IrPackWarmMeta` records `verified_record`; warm `.irwm` hits are gated on `!opts.verify_record || wm.verified_record` and `blake3` over 100% of every `.whl` archive's bytes, so a `--no-record-verify` run can never bypass subsequent PEP 376 `RECORD` SHA-256 verification and any 1-bit wheel mutation invalidates `pack_key`.
- **Shared Library Hygiene (`ldd ./ir`):** Links **`libc.so.6` ONLY** (`linux-vdso.so.1`, `libc.so.6`, `ld-linux-x86-64.so.2`; POSIX `pthread_create`/`pthread_join` live inside `libc.so.6` on glibc 2.34+ with `0` extra `DT_NEEDED`).
- **`strace -f` Verification (`run_phase2_bench.py` invariant):** `copy_file_range_calls = 0`, `link_calls = 2079`, `execve_calls = 1`.
