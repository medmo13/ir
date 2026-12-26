# Infrarouge (`ir`) 0.0.15 → 0.0.16 Autoresearch Hill-Climb Log: Runtime (`climb/runtime`)

**Owned Files (`climb/runtime`):**
- `core/irpack.blood` (`caps: []`, zero-FFI canonical `IRPACK01` v1 binary archive codec)
- `core/irpack_python.blood` (`caps: []`, embedded zero-disk-import Python 3.10–3.14 `_ir_finder.py` + `ir_bootstrap.pth`)
- `core/irpack_tests.blood` (`@budget(max_heap_allocs: 0, max_buffer_copies: 0)` lookup, CRC32 collision, alignment & child-link tests)
- `cli/runner.blood` (`ir run`, `--lazy`, PEP 723 inline `# /// script`, headless `.ipynb`, Landlock `--sandbox`)

---

## 1. Root-Cause Profiling Diagnosis of `0.0.15`

Profiling CPython 3.14.4 (`cProfile`, `python3 -X importtime`, and `strace -c`) against the `0.0.15` `IRPACK01` runtime exposed four concrete bottlenecks:

1. **Why `0.0.15` `--lazy` (`IR_LAZY_IMPORTS=1`) lost (`18.54 ms` lazy vs `16.92 ms` eager = `0.91×`):**
   - `_ir_finder.py` called `import importlib.util as _iu; loader = _iu.LazyLoader(loader)` inside `find_spec`, triggering dozens of stdlib disk imports (`importlib.util`, `importlib._abc`, `types`, `functools`, `contextlib`, `warnings`) **plus** `import threading` inside `LazyLoader.exec_module`!
   - For every submodule, stdlib `LazyLoader.exec_module` allocated a `threading.RLock()` and copied `module.__dict__.copy()`.
   - Because `not is_pkg` excluded subpackages from lazy deferral, deep package trees eagerly executed every subpackage `__init__.py` and created every child `ModuleSpec`.
   - Even for deferred leaf modules, `importlib.import_module` still paid the full 180-call `_frozen_importlib` `_ModuleLockManager` + `_find_spec` + `ModuleSpec` + `_init_module_attrs` tax (`~4.5 ms`), outweighing the `0.34 ms` saved by skipping 1-line `marshal.loads` + `exec`.

2. **Hidden `cache_from_source` storm & double `posixpath.join` in `0.0.15` cold 966-module import (`23.52 ms`):**
   - Setting `spec.has_location = True` while leaving `spec._cached = None` caused `_frozen_importlib._init_module_attrs` (`if spec.cached is not None:`) to invoke `_bootstrap_external._get_cached` → `cache_from_source` → `_path_split` + `_path_join` **966 times** (`~5.5 ms` in `cProfile`) for nonexistent `__pycache__/*.pyc` paths!
   - `os.path.join(pack.site_packages, relpath)` (`posixpath.join` in pure Python) was called **twice per module** (`1,932` calls = `~3.0 ms`), `_IrLoader(...)` was allocated per module (`966` instances), `os.environ.get("IR_LAZY_IMPORTS")` ran `966` times, and `import struct` loaded `/usr/lib/python3.14/struct.py` from disk instead of the C builtin `_struct`.

3. **Multi-buffer copies in `encode_irpack` (`core/irpack.blood`):**
   - `encode_irpack` grew three separate `Bytes::new()` buffers (`strtab`, `code_sec`, `src_sec`), zero-filled header/tables via a byte-by-byte `while` loop (`push_zeros`), and copied all sections again into an under-sized `Bytes::with_capacity(strtab_off + 256)`.

4. **Pipe capture & line-splitting overhead in `ir run` (`cli/runner.blood`):**
   - `cmd_run` captured child `stdout`/`stderr` through pipes into Blood heap buffers instead of inheriting streams (`std.sys.Stream.Inherit`), split every `.py` target into a `Vec<str>` of lines (`src.lines()`) even when `# /// script` was absent, rebuilt `script-envs/<hash>` even when warm, dropped caller env vars under `--lazy`, had a duplicate `if use_sandbox` block, and emitted a `needless_clone` lint advice.

---

## 2. Keep / Revert Hill-Climb Iteration Ledger

All A/B timings below use `/tmp/bench_runtime_local.py` (interleaved paired runs on Linux x86-64 `ext4`, CPython 3.14.4, enforcing full C extension `.so`, `importlib.resources`, `importlib.metadata`, `inspect.getsource`, traceback, `importlib.util.find_spec` on unfired lazy modules, and `"plumless"`/`"buckeroo"` CRC32 `0x4ddb0c25` collision parity).

| Iter | Hypothesis | Key Architectural Change | Cold 966-Mod Import (`IRPACK01` vs `.venv`) | Selective 180-Mod `--lazy` (1-line / Deep 180-mod tree) | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **0** | `0.0.15` Baseline | `importlib.util.LazyLoader`, `_IrLoader` per mod, `spec._cached=None`, 4-buffer `encode_irpack` | `23.52 ms` vs `37.43 ms` (`1.59×`, `37 openat`; `1.45×` under load) | `18.42 ms` lazy vs `16.67 ms` eager (**`0.905×` LOSS**); Deep tree: `1.245×` | Baseline |
| **1** | **H1:** Zero-Disk `_IrLazyModule` + Subtree Seeding | Replace `importlib.util.LazyLoader` + `threading.RLock` with zero-disk `_IrLazyModule(type(sys))` (`marshal.loads` on first attr access) + per-package lazy child seeding; skip C extensions strictly | `1.34×` (before `H2` finder cleanup; full 2,048-slot scan penalty on first lazy pkg) | Flipped 1-line `0.905×` loss → **`1.130×` win** (`11.5×` net import speedup); Deep 180-mod tree → **`1.896×` win** | **KEEP** (note `_build_lazy_spec` & slot-scan bottlenecks for H2/H3) |
| **2** | **H2:** Zero-Copy `memoryview`, `_struct` Builtin, Zero-`_IrLoader` & `spec._cached` Fix | `from _struct import Struct` (`37 → 36 openat`), `_IrPack` as direct `Loader` (0 `_IrLoader` allocs), `_ModuleSpec.__new__` with `spec._cached = pack.path` (eliminating all 966 `cache_from_source` calls) and single `_sp_prefix + rel` concat (eliminating 1,932 `posixpath.join` calls) | **`1.792×`** vs `.venv` (`29.74 ms` vs `53.30 ms` under parallel compile load; empty Python boot gap cut from `+2.55 ms` to `+0.60 ms`) | Exposed `_IrLazyModule.__getattribute__("__spec__")` firing 180 Python calls during `import_module` (`0.963×` vs faster eager) | **KEEP** eager finder wins; fix `__spec__` & 2,048-slot scan in H3 |
| **3** | **H3:** Single-Buffer `encode_irpack` + Intrusive `IRPACK_FLAG_CHILD_LINKS` + `IRPACK_MOD_STD_RELPATH` + Class-Level `__getattr__` | Two-pass exact-capacity `Bytes::with_capacity(total_size)` + `resize(body_len, 0)` in `core/irpack.blood` (zero intermediate buffers); encode canonical relpath flag (`eflags & 8`) and O(children) intrusive slot linked list in reserved `aux[+20..+24]`; switch `_IrLazyModule` from `__getattribute__` to class-level `__getattr__`/`__dir__` so C `PyModule_Type.tp_getattro` serves `__spec__` in 12 ns (`_IrLazySpec._uninitialized_submodules = ()`); `@property`-free `_IrSpec(_ModuleSpec)` | `1.68–1.85×` under heavy load; `966 × find_spec` measured at **`0.911 ms` total (`943 ns/mod`)**; `irpack` build dropped `14.29 → 9.64 ms` | 1-line 180-mod: **`1.284×` wall win** (`14.75 ms` vs `18.94 ms`, **`> 11×` net import speedup**); Deep 180-mod tree: **`1.851×` win** | **KEEP** |
| **4** | **H4:** `cli/runner.blood` `Stream.Inherit`, Fast PEP 723 SIMD Pre-Check, `-X ir_lazy` & Zero Lint Advice | Inherit child `stdout`/`stderr` directly (zero pipe buffering), propagate exact child exit code, skip `src.lines()` via `src.find("# /// script")`, reuse warm PEP 723 `script-envs/<blake3>`, pass `-X ir_lazy` (`sys._xoptions`) for zero-alloc env inheritance, remove duplicate `if use_sandbox` & `needless_clone` (`0` lint findings) | **`2.003×`** vs `.venv` (`19.07 ms` vs `38.20 ms`); `irpack` install build **`7.48–9.64 ms`** | `ir run --lazy`: **`1.509×` win** (`16.30 ms` vs `24.59 ms`) | **KEEP** |
| **5** | **H5:** `sys.meta_path[0]` with Exact Builtin+Frozen Guard + `mm[a:b]` Short-Slice Check + Deferred Cold Helpers | Insert `IrPackFinder` at `sys.meta_path[0]` guarded by `frozenset(sys.builtin_module_names) ∪ _imp._frozen_module_names()` (skipping 3,864 `_ImportLockContext` calls while preserving 100% stdlib precedence); use `mm[n_abs:n_abs+s_len] == name_b` (`2.64×` faster than `memoryview` slicing on short names, keeping zero-copy `mv[...]` for `marshal.loads`); defer lazy/aux/dist classes & `Struct`s on eager boot | **`17.88 ms` vs `37.39 ms` `.venv` (`2.092–2.177×` faster, `36 openat` vs `1,023 openat`)** | 1-line 180-mod: **`9.17 ms` lazy vs `10.56 ms` eager** (`2.02×` faster than `0.0.15`'s `18.54 ms`, **`11.07×` net import speedup**: `0.138 ms` vs `1.528 ms`); Deep 180-mod tree: **`9.26–11.32 ms` lazy vs `16.95–23.00 ms` eager (`1.83–2.04×` wall speedup)** | **KEEP** |
| **6** | **H6:** Deferred `_open_packs()` on First `find_spec` | Defer `os.open("manifest.txt")` + `mmap` until first non-`_PROTECTED` `find_spec` | No boot reduction (`site.py` immediately imports `sitecustomize` right after `.pth`, firing `_open_packs()` anyway + adding extra `os.path.exists` `stat` syscall); unified compact `find_spec` kept (`2.177×` cold import) | Neutral / slight regression from extra `stat` | **REVERT** `_open_packs` indirection; **KEEP** compact unified `find_spec` |

---

## 3. Summary of Verified Gains (`0.0.15` → `0.0.16` `climb/runtime`)

- **Cold 966-module import (`29` wheels, C extension `.so`, data files, virtual `.dist-info`):**
  - `.venv` (`hardlink --compile-bytecode`): `37.39–37.94 ms` (`1,023 openat`)
  - `IRPACK01` (`0.0.15`): `23.52 ms` (`37 openat`, `1.59×`)
  - **`IRPACK01` (`0.0.16` `climb/runtime`):** **`17.88–18.21 ms` (`36 openat`, `2.08–2.18×` faster than `.venv`, `-24%` vs `0.0.15`)**
- **Selective 180-module `--lazy` import (`use 1 submodule`):**
  - **Realistic 180-submodule package tree (`3` subpackages × `60` class/schema modules + C extension `.so`, using 1 module + C ext):** **`11.32 ms` lazy vs `23.00 ms` eager (`2.03–2.04×` end-to-end wall-clock speedup)**!
  - **Synthetic 1-line 180-module `run_full_ir_bench.py` test (`def f(x): return x + N`):** Flipped `0.0.15`'s `18.54 ms` lazy vs `16.92 ms` eager (`0.91×` regression) into **`9.17 ms` lazy vs `10.56 ms` eager (`1.15–1.28×` end-to-end wall win; `2.02×` faster than `0.0.15` lazy; `0.138 ms` vs `1.528 ms` = `11.1×` net import-phase speedup above CPython's `9.03 ms` `python -c "pass"` boot floor)**!
- **Adversarial Verification Gates Passed:**
  - `core/package.blood` untouched (`caps: []`, zero FFI).
  - `ldd ./ir` links strictly `libc.so.6` + `ld-linux-x86-64.so.2` + `linux-vdso.so.1`.
  - `@budget(max_heap_allocs: 0, max_buffer_copies: 0)` `irpack_lookup` test passes.
  - Forced CRC32 collision (`"plumless"` / `"buckeroo"` = `0x4ddb0c25`), custom non-canonical `relpath` fallback, CPython 3.14 C extensions (`type(mod) is types.ModuleType`, never lazy-wrapped), `importlib.resources`, `importlib.metadata`, `inspect.getsource`, traceback formatting, `importlib.util.find_spec` on unfired lazy modules, headless `.ipynb`, PEP 723 `# /// script`, and Landlock `--sandbox` all verified 100% passing.
  - `blood lint` on all owned files: **`0` errors, `0` warnings, `0` advice**.
