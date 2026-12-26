#!/usr/bin/env python3
"""Infrarouge (ir) Phase 2 end-to-end benchmark & compatibility suite.

Compares `ir` vs `uv 0.11.19` vs `pip` on an isolated 29-package / 966-.py-file
wheelhouse with a real CPython 3.14 C extension (.so), package data, console
scripts, and a 10-wheel patch-upgrade pair (1.0.0 -> 1.0.1, 94% identical files).
Never touches ~/.cache/uv/. Cleans up /tmp/ir_phase2_bench on exit.
"""
import base64
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import sysconfig
import tempfile
import time
import zipfile
from pathlib import Path

IR_BIN = Path("/home/mohammed/Codes/ir/ir")
UV_BIN = shutil.which("uv") or "uv"
PY_BIN = "/usr/bin/python3"
OUT_JSON = Path("/home/mohammed/Codes/ir/bench/phase2_results.json")


def b64sha256(data: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")


def write_wheel(dst: Path, name: str, version: str, files: dict[str, bytes], entry_points: str = "") -> None:
    dist_info = f"{name.replace('-', '_')}-{version}.dist-info"
    meta = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\nSummary: Bench package {name}\n".encode()
    whl_meta = b"Wheel-Version: 1.0\nGenerator: ir-bench\nRoot-Is-Purelib: false\nTag: py3-none-any\n"
    top_lvl = (name.replace("-", "_") + "\n").encode()

    all_entries: dict[str, bytes] = dict(files)
    all_entries[f"{dist_info}/METADATA"] = meta
    all_entries[f"{dist_info}/WHEEL"] = whl_meta
    all_entries[f"{dist_info}/top_level.txt"] = top_lvl
    if entry_points:
        all_entries[f"{dist_info}/entry_points.txt"] = entry_points.encode()

    rec_lines = []
    for k, v in sorted(all_entries.items()):
        rec_lines.append(f"{k},{b64sha256(v)},{len(v)}")
    rec_path = f"{dist_info}/RECORD"
    rec_lines.append(f"{rec_path},,")
    rec_bytes = ("\n".join(rec_lines) + "\n").encode()

    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        for k, v in sorted(all_entries.items()):
            zi = zipfile.ZipInfo(k, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, v)
        zi = zipfile.ZipInfo(rec_path, date_time=(2026, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        zf.writestr(zi, rec_bytes)


def build_c_extension(tmp: Path) -> tuple[str, bytes]:
    c_src = tmp / "_fastmath.c"
    c_src.write_text(
        """#define PY_SSIZE_T_CLEAN
#include <Python.h>
static PyObject *fm_add(PyObject *self, PyObject *args) {
    long a, b;
    if (!PyArg_ParseTuple(args, "ll", &a, &b)) return NULL;
    return PyLong_FromLong(a + b);
}
static PyMethodDef Methods[] = {
    {"add", fm_add, METH_VARARGS, "Add two ints"},
    {NULL, NULL, 0, NULL}
};
static struct PyModuleDef moduledef = {
    PyModuleDef_HEAD_INIT, "_fastmath", NULL, -1, Methods
};
PyMODINIT_FUNC PyInit__fastmath(void) {
    return PyModule_Create(&moduledef);
}
"""
    )
    inc = sysconfig.get_path("include")
    ext_suffix = sysconfig.get_config_var("EXT_SUFFIX") or ".so"
    so_name = f"_fastmath{ext_suffix}"
    so_path = tmp / so_name
    cc = shutil.which("clang") or shutil.which("gcc")
    subprocess.run([cc, "-O2", "-shared", "-fPIC", f"-I{inc}", str(c_src), "-o", str(so_path)], check=True)
    return so_name, so_path.read_bytes()


def make_py_module(pkg_idx: int, mod_idx: int, next_mod: str | None) -> bytes:
    imp = f"from . import {next_mod}\n" if next_mod else ""
    return (
        f'"""Synthetic module {pkg_idx}.{mod_idx}."""\n'
        f"{imp}\n"
        f"PKG_ID = {pkg_idx}\n"
        f"MOD_ID = {mod_idx}\n\n"
        f"class Record_{mod_idx}:\n"
        f"    def __init__(self, x=0):\n"
        f"        self.x = x + {mod_idx}\n"
        f"    def scale(self, k):\n"
        f"        return self.x * k + {pkg_idx}\n\n"
        f"def compute(x):\n"
        f"    rec = Record_{mod_idx}(x)\n"
        f"    return rec.scale(3) + ({pkg_idx} ^ {mod_idx})\n\n"
        f"def boom():\n"
        f"    raise RuntimeError('irpack-traceback-marker-{pkg_idx}-{mod_idx}')\n"
    ).encode()


def build_wheelhouse(root: Path) -> tuple[list[Path], list[Path], list[Path], int, int]:
    wh = root / "wheelhouse"
    wh.mkdir(parents=True)
    patch_wh = root / "patch_wheelhouse"
    patch_wh.mkdir(parents=True)

    so_name, so_bytes = build_c_extension(root)

    # 29 packages totaling EXACTLY 966 .py files:
    # 29 __init__.py + 937 leaf modules = 966 .py files (32 leaves * 20 pkgs + 33 leaves * 9 pkgs = 640 + 297 = 937)
    wheels: list[Path] = []
    total_py = 0
    total_unpacked = 0
    for p in range(29):
        pkg = f"pkg{p:02d}"
        leaves = 33 if p < 9 else 32
        files: dict[str, bytes] = {}
        init_lines = [f'VERSION = "1.0.0"\n', f'PKG_NAME = "{pkg}"\n']
        if p == 0:
            init_lines.append("from . import _fastmath\n")
            files[f"{pkg}/{so_name}"] = so_bytes
            files[f"{pkg}/data/info.json"] = json.dumps({"pkg": pkg, "status": "ok"}).encode()
            ep = "[console_scripts]\npkg00-cli = pkg00.mod000:main_cli\n"
        else:
            files[f"{pkg}/data/meta.json"] = json.dumps({"id": p}).encode()
            ep = ""
        files[f"{pkg}/__init__.py"] = "".join(init_lines).encode()
        total_py += 1
        for m in range(leaves):
            mname = f"mod{m:03d}"
            src = make_py_module(p, m, None)
            if p == 0 and m == 0:
                src += b"\ndef main_cli():\n    print('cli-ok', compute(5))\n    return 0\n"
            files[f"{pkg}/{mname}.py"] = src
            total_py += 1
        for v in files.values():
            total_unpacked += len(v)
        wp = wh / f"{pkg}-1.0.0-py3-none-any.whl"
        write_wheel(wp, pkg, "1.0.0", files, entry_points=ep)
        wheels.append(wp)

    # 10-wheel patch upgrade pair (v1.0.0 -> v1.0.1, 1 changed file of 30 per wheel -> ~96% identical)
    patch_v1: list[Path] = []
    patch_v2: list[Path] = []
    for p in range(10):
        pkg = f"upkg{p:02d}"
        files_v1: dict[str, bytes] = {f"{pkg}/__init__.py": b'VER = "1.0.0"\n'}
        files_v2: dict[str, bytes] = {f"{pkg}/__init__.py": b'VER = "1.0.1"\n'}
        for m in range(29):
            # Larger realistic module body (~6 KB) so file-level dedup difference is crystal clear
            body = (
                f"# module {pkg}.m{m:02d}\n"
                + "\n".join([f"VAL_{k} = {k * 17 + m} # padding line for realistic module size" for k in range(80)])
                + f"\ndef fn_{m}(x): return x + {m}\n"
            ).encode()
            files_v1[f"{pkg}/m{m:02d}.py"] = body
            files_v2[f"{pkg}/m{m:02d}.py"] = body
        w1 = patch_wh / f"{pkg}-1.0.0-py3-none-any.whl"
        w2 = patch_wh / f"{pkg}-1.0.1-py3-none-any.whl"
        write_wheel(w1, pkg, "1.0.0", files_v1)
        write_wheel(w2, pkg, "1.0.1", files_v2)
        patch_v1.append(w1)
        patch_v2.append(w2)

    assert total_py == 966, f"expected 966 .py files, got {total_py}"
    return wheels, patch_v1, patch_v2, total_py, total_unpacked


def bench_cmd(label: str, make_cmd, setup_fn, runs: int = 9) -> dict:
    times = []
    for i in range(runs + 2):
        ctx = setup_fn(i)
        cmd, env = make_cmd(ctx)
        t0 = time.perf_counter_ns()
        res = subprocess.run(cmd, env=env, capture_output=True, text=True)
        dt_ms = (time.perf_counter_ns() - t0) / 1e6
        if res.returncode != 0:
            raise RuntimeError(f"{label} failed (rc={res.returncode}):\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
        if i >= 2:
            times.append(dt_ms)
    times.sort()
    med = statistics.median(times)
    q1 = times[len(times) // 4]
    q3 = times[(3 * len(times)) // 4]
    return {"label": label, "median_ms": round(med, 3), "q1_ms": round(q1, 3), "q3_ms": round(q3, 3), "runs": len(times)}


def dir_bytes(path: Path) -> int:
    seen = set()
    total = 0
    for r, _, fnames in os.walk(path):
        for f in fnames:
            p = os.path.join(r, f)
            try:
                st = os.lstat(p)
                if (st.st_dev, st.st_ino) not in seen:
                    seen.add((st.st_dev, st.st_ino))
                    total += st.st_size
            except OSError:
                pass
    return total


def main() -> None:
    if hasattr(os, "sched_setaffinity"):
        try:
            avail = sorted(os.sched_getaffinity(0))
            if len(avail) > 12:
                os.sched_setaffinity(0, set(avail[:12]))
        except OSError:
            pass
    tmp = Path("/tmp/ir_phase2_bench")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    try:
        wheels, patch_v1, patch_v2, total_py, total_unpacked = build_wheelhouse(tmp)
        whl_strs = [str(w) for w in wheels]
        pkg_names = [f"pkg{p:02d}" for p in range(29)]
        wh_dir = str(tmp / "wheelhouse")

        ir_cache = tmp / "ir_cache"
        uv_cache = tmp / "uv_cache"
        ir_cache.mkdir()
        uv_cache.mkdir()

        env_base = os.environ.copy()
        env_ir = dict(env_base, IR_CACHE_DIR=str(ir_cache))
        env_uv = dict(env_base, UV_CACHE_DIR=str(uv_cache))

        # Warm up caches once before timing
        warm_venv = tmp / "warm_ir_hl"
        subprocess.run([str(IR_BIN), "venv", str(warm_venv), "--python", PY_BIN, "--cache-dir", str(ir_cache)], check=True, env=env_ir)
        subprocess.run([str(IR_BIN), "install-wheels", "--venv", str(warm_venv), "--cache-dir", str(ir_cache), "--mode", "hardlink", "--compile-bytecode", "--python", PY_BIN, *whl_strs], check=True, env=env_ir)
        warm_irpack = tmp / "warm_ir_pack"
        subprocess.run([str(IR_BIN), "venv", str(warm_irpack), "--python", PY_BIN, "--cache-dir", str(ir_cache)], check=True, env=env_ir)
        subprocess.run([str(IR_BIN), "install-wheels", "--venv", str(warm_irpack), "--cache-dir", str(ir_cache), "--mode", "irpack-merged", "--python", PY_BIN, *whl_strs], check=True, env=env_ir)

        warm_uv = tmp / "warm_uv"
        subprocess.run([UV_BIN, "venv", str(warm_uv), "--python", PY_BIN, "--offline"], check=True, env=env_uv, capture_output=True)
        subprocess.run([UV_BIN, "pip", "install", "--python", str(warm_uv / "bin/python"), "--offline", "--no-deps", "--compile-bytecode", "--find-links", wh_dir, *pkg_names], check=True, env=env_uv, capture_output=True)

        # 1. Verify FULL HYBRID COMPATIBILITY on irpack-merged .venv
        compat_script = """
import importlib, importlib.metadata, importlib.resources, inspect, json, subprocess, sys, traceback
for p in range(29):
    pkg = f"pkg{p:02d}"
    m = importlib.import_module(pkg)
    leaves = 33 if p < 9 else 32
    for i in range(leaves):
        sm = importlib.import_module(f"{pkg}.mod{i:03d}")
        val = sm.compute(7)
        assert isinstance(val, int)
import pkg00, pkg00.mod000
assert pkg00._fastmath.add(19, 23) == 42, "C ext failed"
assert importlib.metadata.version("pkg00") == "1.0.0", "metadata version failed"
pd = importlib.metadata.packages_distributions()
assert len(pd) >= 29 and "pkg00" in pd, f"packages_distributions failed: {len(pd)}"
data_txt = importlib.resources.files("pkg00").joinpath("data/info.json").read_text()
assert json.loads(data_txt)["status"] == "ok", "resources failed"
src = inspect.getsource(pkg00.mod000.compute)
assert "rec.scale(3)" in src, "inspect.getsource failed"
try:
    pkg00.mod000.boom()
except RuntimeError:
    tb = traceback.format_exc()
    assert "irpack-traceback-marker-0-0" in tb and "raise RuntimeError" in tb, f"traceback failed: {tb}"
cli_out = subprocess.check_output([sys.executable.replace("/bin/python", "/bin/pkg00-cli")], text=True).strip()
assert cli_out == "cli-ok 15", f"cli failed: {cli_out}"
print("COMPAT_OK")
"""
        compat_res = subprocess.run([str(warm_irpack / "bin/python"), "-c", compat_script], capture_output=True, text=True)
        if compat_res.returncode != 0 or "COMPAT_OK" not in compat_res.stdout:
            raise RuntimeError(f"Hybrid IRPACK01 compatibility failed!\nSTDOUT:\n{compat_res.stdout}\nSTDERR:\n{compat_res.stderr}")

        # 2. strace check on warm ir hardlink --compile-bytecode
        strace_install = {"available": False}
        if shutil.which("strace"):
            sv = tmp / "strace_venv"
            subprocess.run([str(IR_BIN), "venv", str(sv), "--python", PY_BIN, "--cache-dir", str(ir_cache)], check=True, env=env_ir)
            sr = subprocess.run(
                ["strace", "-f", "-e", "trace=link,linkat,copy_file_range,execve", str(IR_BIN),
                 "install-wheels", "--venv", str(sv), "--cache-dir", str(ir_cache),
                 "--mode", "hardlink", "--compile-bytecode", "--python", PY_BIN, *whl_strs],
                capture_output=True, text=True, env=env_ir
            )
            log = sr.stderr
            strace_install = {
                "available": True,
                "copy_file_range_calls": log.count("copy_file_range("),
                "link_calls": log.count("link(") + log.count("linkat("),
                "execve_calls": log.count("execve("),
            }

        # 3. Cold import latency + strace comparison (Standard .venv vs IRPACK01 .venv)
        imp_all = (
            "import importlib\n"
            "for p in range(29):\n"
            "  pkg = f'pkg{p:02d}'\n"
            "  importlib.import_module(pkg)\n"
            "  for i in range(33 if p < 9 else 32):\n"
            "    importlib.import_module(f'{pkg}.mod{i:03d}')\n"
        )
        def bench_import(py_path: str, label: str) -> dict:
            times = []
            for r in range(9):
                t0 = time.perf_counter_ns()
                subprocess.run([py_path, "-c", imp_all], check=True)
                dt = (time.perf_counter_ns() - t0) / 1e6
                if r >= 2:
                    times.append(dt)
            res = {"label": label, "median_ms": round(statistics.median(times), 3)}
            if shutil.which("strace"):
                sr = subprocess.run(["strace", "-c", "-e", "trace=openat,newfstatat,statx,mmap", py_path, "-c", imp_all], capture_output=True, text=True)
                counts = {"openat": 0, "newfstatat": 0, "statx": 0, "mmap": 0, "total_syscalls": 0}
                for ln in sr.stderr.splitlines():
                    parts = ln.split()
                    if len(parts) >= 5 and parts[-1] in counts:
                        counts[parts[-1]] = int(parts[3])
                    elif len(parts) >= 4 and parts[-1] == "total":
                        counts["total_syscalls"] = int(parts[2])
                res["syscalls"] = counts
            return res

        import_std = bench_import(str(warm_venv / "bin/python"), "Standard .venv (966 .pyc)")
        import_irpack = bench_import(str(warm_irpack / "bin/python"), "IRPACK01 mmap (966 mods)")

        # 4. venv creation benchmarks
        def fresh_dir(prefix: str):
            def _s(i: int) -> Path:
                d = tmp / f"{prefix}_{i}"
                if d.exists():
                    shutil.rmtree(d)
                return d
            return _s

        venv_py = bench_cmd("python3 -m venv", lambda d: ([PY_BIN, "-m", "venv", "--without-pip", str(d)], env_base), fresh_dir("v_py"), runs=5)
        venv_uv = bench_cmd("uv venv", lambda d: ([UV_BIN, "venv", str(d), "--python", PY_BIN, "--offline"], env_uv), fresh_dir("v_uv"), runs=9)
        venv_ir = bench_cmd("ir venv", lambda d: ([str(IR_BIN), "venv", str(d), "--python", PY_BIN, "--cache-dir", str(ir_cache)], env_ir), fresh_dir("v_ir"), runs=9)

        # 5. Warm install benchmarks (WITH and WITHOUT bytecode compilation)
        def mk_precreated(prefix: str):
            def _s(i: int) -> Path:
                d = tmp / f"{prefix}_{i}"
                if d.exists():
                    shutil.rmtree(d)
                subprocess.run([str(IR_BIN), "venv", str(d), "--python", PY_BIN, "--cache-dir", str(ir_cache)], check=True, env=env_ir, capture_output=True)
                return d
            return _s

        inst_uv_no_bc = bench_cmd(
            "uv (no .pyc)",
            lambda d: ([UV_BIN, "pip", "install", "--python", str(d / "bin/python"), "--offline", "--no-deps", "--find-links", wh_dir, *pkg_names], env_uv),
            mk_precreated("iu_nb"),
            runs=9,
        )
        inst_ir_hl_no_bc = bench_cmd(
            "ir hardlink (no .pyc)",
            lambda d: ([str(IR_BIN), "install-wheels", "--venv", str(d), "--cache-dir", str(ir_cache), "--mode", "hardlink", "--python", PY_BIN, *whl_strs], env_ir),
            mk_precreated("ii_hl_nb"),
            runs=9,
        )
        inst_uv_bc = bench_cmd(
            "uv (--compile-bytecode)",
            lambda d: ([UV_BIN, "pip", "install", "--python", str(d / "bin/python"), "--offline", "--no-deps", "--compile-bytecode", "--find-links", wh_dir, *pkg_names], env_uv),
            mk_precreated("iu_bc"),
            runs=7,
        )
        inst_ir_hl_bc = bench_cmd(
            "ir hardlink (--compile-bytecode)",
            lambda d: ([str(IR_BIN), "install-wheels", "--venv", str(d), "--cache-dir", str(ir_cache), "--mode", "hardlink", "--compile-bytecode", "--python", PY_BIN, *whl_strs], env_ir),
            mk_precreated("ii_hl_bc"),
            runs=9,
        )
        inst_ir_pack = bench_cmd(
            "ir irpack-merged",
            lambda d: ([str(IR_BIN), "install-wheels", "--venv", str(d), "--cache-dir", str(ir_cache), "--mode", "irpack-merged", "--python", PY_BIN, *whl_strs], env_ir),
            mk_precreated("ii_pk"),
            runs=9,
        )

        # pip baseline (single clean venv created with pip via python3 -m venv)
        pip_times = []
        pip_available = False
        pv0 = tmp / "pip_probe"
        pr0 = subprocess.run([PY_BIN, "-m", "venv", str(pv0)], capture_output=True)
        if pr0.returncode == 0 and (pv0 / "bin/pip").exists():
            pip_available = True
            for r in range(3):
                pv = tmp / f"pip_v_{r}"
                subprocess.run([PY_BIN, "-m", "venv", str(pv)], check=True, capture_output=True)
                t0 = time.perf_counter_ns()
                subprocess.run([str(pv / "bin/pip"), "install", "--no-index", "--no-deps", "--find-links", wh_dir, *pkg_names], check=True, capture_output=True)
                dt = (time.perf_counter_ns() - t0) / 1e6
                pip_times.append(dt)
        pip_res = {"available": pip_available, "median_ms": round(statistics.median(pip_times), 3) if pip_times else None}

        # 6. Sub-wheel patch upgrade CAS deduplication (1.0.0 -> 1.0.1)
        pcache = tmp / "patch_ir_cache"
        pcache.mkdir()
        env_pir = dict(env_base, IR_CACHE_DIR=str(pcache))
        pv1 = tmp / "pv1"
        pv2 = tmp / "pv2"
        subprocess.run([str(IR_BIN), "venv", str(pv1), "--python", PY_BIN, "--cache-dir", str(pcache)], check=True, env=env_pir, capture_output=True)
        r1 = subprocess.run([str(IR_BIN), "install-wheels", "--venv", str(pv1), "--cache-dir", str(pcache), "--mode", "hardlink", "--compile-bytecode", "--json", "--python", PY_BIN, *[str(w) for w in patch_v1]], check=True, capture_output=True, text=True, env=env_pir)
        j1 = json.loads(r1.stdout.strip())
        bytes_after_v1 = dir_bytes(pcache / "cas/v1/blobs")
        subprocess.run([str(IR_BIN), "venv", str(pv2), "--python", PY_BIN, "--cache-dir", str(pcache)], check=True, env=env_pir, capture_output=True)
        r2 = subprocess.run([str(IR_BIN), "install-wheels", "--venv", str(pv2), "--cache-dir", str(pcache), "--mode", "hardlink", "--compile-bytecode", "--json", "--python", PY_BIN, *[str(w) for w in patch_v2]], check=True, capture_output=True, text=True, env=env_pir)
        j2 = json.loads(r2.stdout.strip())
        bytes_after_v2 = dir_bytes(pcache / "cas/v1/blobs")
        uv_pcache = tmp / "patch_uv_cache"
        uv_pcache.mkdir()
        env_puv = dict(env_base, UV_CACHE_DIR=str(uv_pcache))
        puv1 = tmp / "puv1"
        puv2 = tmp / "puv2"
        subprocess.run([UV_BIN, "venv", str(puv1), "--python", PY_BIN, "--offline"], check=True, env=env_puv, capture_output=True)
        subprocess.run([UV_BIN, "pip", "install", "--python", str(puv1 / "bin/python"), "--offline", "--no-deps", "--find-links", str(tmp / "patch_wheelhouse"), *[f"upkg{p:02d}==1.0.0" for p in range(10)]], check=True, env=env_puv, capture_output=True)
        subprocess.run([UV_BIN, "venv", str(puv2), "--python", PY_BIN, "--offline"], check=True, env=env_puv, capture_output=True)
        subprocess.run([UV_BIN, "pip", "install", "--python", str(puv2 / "bin/python"), "--offline", "--no-deps", "--find-links", str(tmp / "patch_wheelhouse"), *[f"upkg{p:02d}==1.0.1" for p in range(10)]], check=True, env=env_puv, capture_output=True)
        uv_patch_bytes = dir_bytes(uv_pcache)

        ir_ver = subprocess.check_output([str(IR_BIN), "--version"], text=True).strip()
        uv_ver = subprocess.check_output([UV_BIN, "--version"], text=True).strip()
        ir_size = IR_BIN.stat().st_size
        uv_size = Path(shutil.which("uv")).stat().st_size

        results = {
            "versions": {"ir": ir_ver, "uv": uv_ver, "python": sys.version.split()[0]},
            "binary_bytes": {"ir": ir_size, "uv": uv_size},
            "corpus": {"wheels": 29, "py_files": total_py, "unpacked_bytes": total_unpacked},
            "compat_irpack_hybrid": "PASS",
            "strace_warm_ir_install": strace_install,
            "venv": {"python_m_venv": venv_py, "uv_venv": venv_uv, "ir_venv": venv_ir},
            "install_29w_966py": {
                "pip": pip_res,
                "uv_no_pyc": inst_uv_no_bc,
                "ir_hardlink_no_pyc": inst_ir_hl_no_bc,
                "uv_with_pyc": inst_uv_bc,
                "ir_hardlink_with_pyc": inst_ir_hl_bc,
                "ir_irpack_merged": inst_ir_pack,
            },
            "cold_import_966mods": {"std_venv": import_std, "irpack_merged": import_irpack},
            "patch_dedup_10w": {
                "ir_v1_stats": j1,
                "ir_v2_stats": j2,
                "ir_blobs_v1_bytes": bytes_after_v1,
                "ir_blobs_v1_plus_v2_bytes": bytes_after_v2,
                "uv_cache_v1_plus_v2_bytes": uv_patch_bytes,
                "ir_delta_bytes": bytes_after_v2 - bytes_after_v1,
            },
        }
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        OUT_JSON.write_text(json.dumps(results, indent=2) + "\n")
        print(json.dumps(results, indent=2))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
