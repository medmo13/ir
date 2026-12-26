# Hill-Climb Autoresearch Log — Track `climb-quality` (`0.0.15 -> 0.0.16`)

## Scope & Owned Files
- **Branch / Worktree:** `climb/quality` (`/tmp/ir_climb_quality`)
- **Owned Files:** `cli/main.blood`, `cli/doctor_cmd.blood`, `core/doctor.blood`, `cli/oci.blood`, `cli/bundle.blood`, `cli/project.blood`, `cli/generations.blood`, `cli/net.blood`, `core/delta.blood`, `notes/hill_climb_quality.md`
- **Outside-Judge Invariants Preserved:**
  - `ldd ./ir` links **only** `libc.so.6` (`libcurl`, `libcrypto`, `libzstd` remain lazy `dlopen`).
  - `core/` remains `caps: []` (zero FFI).
  - `SimFs` durability strengthened (`sync_dir_os` failure propagation before `.ir/current-gen` `write_durable`).
  - Range delta remains hard-disabled under `--require-hashes` and PEP 740 attestations (`can_use_range_delta` + `allow_range_delta`).
  - Bit-for-bit identical ZIP (`ir bundle`) and 4-layer OCI SHA-256 `manifest_digest` (`ir oci build`) verified against `0.0.15` in interleaved paired A/B runs.

---

## Iteration-by-Iteration Keep / Revert Ledger

All timings below are **interleaved paired A/B medians** (`13–15` runs after `2–3` warmups) comparing `ir 0.0.15` vs candidate `ir 0.0.16` back-to-back on the exact same 616-file `.venv` (`12 × 1 MiB` compiled ELF64 `.so` C extensions, `6.62 MB` static `.a` + `tests/` bloat, `~240` `.py`/`.pyc` modules, JSON/binary resources, and console scripts).

| Iter | Hypothesis | Files Touched | Key Metric (`0.0.15 -> 0.0.16`) | Decision |
|---|---|---|---|---|
| **H1** | Recursive self-profiling `ir bench-core [--iters N] [--json]` across 7 core subsystems + automatic `"bottleneck"` identification + `0.0.16` version bump | `cli/main.blood` | Emits `pep440_ns_per_op` (`~42–76 ns`, `0` allocs), `pep508_ns_per_op` (`~543–896 ns`), `solver_ns_per_op` (`~10.0 µs`), `lock_encode_ns_per_op` (`~13.2 µs`), `lock_decode_ns_per_op` (`~4.8 µs`), `irpack_build_ns_per_op` (`~4.5 µs`), `irpack_lookup_ns_per_op` (`~8.8 ns`, `0` allocs), `"bottleneck": "lock_encode"`, preserving all `0.0.15` JSON keys | **KEEP** |
| **H2** | `ir doctor` extension pre-filter (`is_native_binary_filename`), `.dist-info`/`include` directory skip, 4-byte magic prefix check (`has_native_magic_prefix`) on `bin/*` executables, direct `lib/python*/site-packages` lookup, and zero-copy `Fs.mmap_ro_os` ELF64/PE/Mach-O scan | `core/doctor.blood`, `cli/doctor_cmd.blood` | `ir doctor` (12 × 1 MiB `.so` + 300+ non-binaries): **`3,047 µs -> 599 µs`** internal (**`5.09×` speedup**; wall `4,216 µs -> 1,615 µs` = **`2.61×`**, loaded `4,177 -> 902 µs` = **`4.63×`**); also detects native ELF/PE/Mach-O binaries in `bin/*` while skipping `#!` scripts in 4 bytes | **KEEP** |
| **H3a** | Reusable chunked `pread64` scratch buffer (`read_into_reusable_bytes`) for `ir bundle` kept files | `cli/bundle.blood` | Small `.py` modules incurred an extra trailing `pread64` EOF syscall per file (`17,568 µs -> 17,819 µs`, `+1.4%` regression) | **REVERT** |
| **H3b** | Zero-read bloat pruning (`should_prune_for_lambda` checked **before** `Fs.read`, using `lstat` for exact `pruned_bytes`), `rel_prefix` walk (eliminating per-file `std.path.relative`), direct `site-packages` lookup, and exact TAR capacity pre-sizing via `Bytes.with_capacity` in `ir oci build` | `cli/bundle.blood`, `cli/oci.blood` | `ir bundle`: **`25,733 µs -> 23,143 µs`** (**`1.11×` speedup**, `zip_bytes` = `92,980 B` & `pruned_bytes` = `6,620,300 B` identical); `ir oci build`: **`37,281 µs -> 33,782 µs`** (**`1.10×` speedup**, `-3.50 ms`, 4-layer SHA-256 `manifest_digest` bit-for-bit identical: `sha256:717ddf47...`) | **KEEP** |
| **H5** | `ir undo` direct `O(1)` target `.irg` read (`read_single_generation`), skipping unused `Set<str>` construction in `irpack-merged` mode, and `sync_dir_durable` propagation before `.ir/current-gen` commit | `cli/generations.blood` | `ir undo` (`gen-2 -> gen-1`): **`363 µs -> 310 µs`** paired (**`1.17×–1.18×` speedup**, `188 µs` unloaded) with stronger `sync_dir_os` durability | **KEEP** |
| **H4** | Zero-advice `blood lint` cleanup across all owned files: explicit `IoError` handling, typed `WheelVerifyRequest` / `WheelRangeTailRequest` structs (eliminating `swappable_str_params`), and typed `RangeDeltaPolicy` + `allow_range_delta` (keeping `pub fn can_use_range_delta` signature intact for unowned `core/delta_tests.blood` & `cli/net_tests.blood`) | `cli/project.blood`, `cli/generations.blood`, `cli/net.blood`, `cli/oci.blood`, `cli/main.blood`, `core/delta.blood` | `blood lint core/ cli/`: **`0` errors, `0` warnings**; owned-file advice reduced **`28 -> 1`** (`-96.4%`, `0` `silent_try_discard`, `0` `swappable_str_params`); total workspace advice reduced **`48 -> 21`** (`-56.3%`) | **KEEP** |

---

## Summary Before / After (`0.0.15 -> 0.0.16` on Track `climb-quality`)

| Metric | `ir 0.0.15` Baseline | `ir 0.0.16` (`climb/quality`) | Change |
|---|---:|---:|---|
| `--version` | `ir 0.0.15 (Infrarouge — Blood 0.0.22)` | `ir 0.0.16 (Infrarouge — Blood 0.0.22)` | Version bumped |
| `ir bench-core --json` | Legacy counters only | 7 `*_ns_per_op` metrics + `"bottleneck"` (`lock_encode`) + legacy keys | Recursive self-profiling |
| `ir doctor` (12 × 1 MiB `.so`, 616-file `.venv`) | `3,047 µs` (`4,216 µs` wall) | **`599 µs`** (`1,615 µs` wall) | **`5.09×` faster** (`2.61×` wall) |
| `ir bundle --target aws-lambda` (6.62 MB bloat) | `25,733 µs` | **`23,143 µs`** | **`1.11×` faster** (identical `92,980 B` ZIP) |
| `ir oci build` (4 deterministic Zstd layers) | `37,281 µs` | **`33,782 µs`** | **`1.10×` faster** (identical SHA-256 digest) |
| `ir undo` (`gen-2 -> gen-1` rollback) | `363 µs` (`193 µs` unloaded) | **`310 µs`** (`188 µs` unloaded) | **`1.17×` faster** (`O(1)` `.irg` read) |
| `blood lint` advice (owned files / repo total) | `28` owned / `48` total | **`1` owned** / **`21` total** (`0` err, `0` warn) | **`-96.4%` owned advice** |
| Binary size (`ldd`: `libc.so.6` only) | `3,034,424 B` (`2.89 MiB`) | `3,046,712 B` (`2.91 MiB`) | `+12.0 KiB` (`+0.40%`) |
