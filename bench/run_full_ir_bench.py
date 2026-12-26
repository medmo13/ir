#!/usr/bin/env python3
"""Complete end-to-end verification & benchmark suite for Infrarouge (ir 0.0.16).

Tests and benchmarks ALL 6 phases against uv 0.11.19 and pip inside an isolated
/tmp/ir_full_bench workspace (never mutates ~/.cache/uv/; cleans up on exit).
"""
import base64
import hashlib
import http.server
import io
import json
import os
import shutil
import statistics
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time
import zipfile
from pathlib import Path

IR_BIN = Path("/home/mohammed/Codes/ir/ir")
IRX_BIN = Path("/home/mohammed/Codes/ir/irx")
UV_BIN = shutil.which("uv") or "uv"
PY_BIN = "/usr/bin/python3"
OUT_JSON = Path("/home/mohammed/Codes/ir/bench/final_ir_results.json")


def b64sha256(data: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")


def write_wheel(dst: Path, name: str, version: str, files: dict[str, bytes], entry_points: str = "") -> bytes:
    dist_info = f"{name.replace('-', '_')}-{version}.dist-info"
    meta = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n".encode()
    whl_meta = b"Wheel-Version: 1.0\nGenerator: ir-bench\nRoot-Is-Purelib: false\nTag: py3-none-any\n"
    top_lvl = (name.replace("-", "_") + "\n").encode()
    all_e = dict(files)
    all_e[f"{dist_info}/METADATA"] = meta
    all_e[f"{dist_info}/WHEEL"] = whl_meta
    all_e[f"{dist_info}/top_level.txt"] = top_lvl
    if entry_points:
        all_e[f"{dist_info}/entry_points.txt"] = entry_points.encode()
    recs = [f"{k},{b64sha256(v)},{len(v)}" for k, v in sorted(all_e.items())]
    rec_p = f"{dist_info}/RECORD"
    recs.append(f"{rec_p},,")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        for k, v in sorted(all_e.items()):
            zi = zipfile.ZipInfo(k, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, v)
        zi = zipfile.ZipInfo(rec_p, date_time=(2026, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        zf.writestr(zi, ("\n".join(recs) + "\n").encode())
    raw = buf.getvalue()
    dst.write_bytes(raw)
    return raw


def build_c_ext(tmp: Path) -> tuple[str, bytes]:
    c_src = tmp / "_fastmath.c"
    c_src.write_text(
        """#define PY_SSIZE_T_CLEAN
#include <Python.h>
static PyObject *fm_add(PyObject *s, PyObject *a) {
    long x, y;
    if (!PyArg_ParseTuple(a, "ll", &x, &y)) return NULL;
    return PyLong_FromLong(x + y);
}
static PyMethodDef M[] = {{"add", fm_add, METH_VARARGS, ""}, {NULL, NULL, 0, NULL}};
static struct PyModuleDef D = {PyModuleDef_HEAD_INIT, "_fastmath", NULL, -1, M};
PyMODINIT_FUNC PyInit__fastmath(void) { return PyModule_Create(&D); }
"""
    )
    inc = sysconfig.get_path("include")
    ext_suffix = sysconfig.get_config_var("EXT_SUFFIX") or ".so"
    so_name = f"_fastmath{ext_suffix}"
    so_path = tmp / so_name
    cc = shutil.which("clang") or shutil.which("gcc")
    subprocess.run([cc, "-O2", "-shared", "-fPIC", f"-I{inc}", str(c_src), "-o", str(so_path)], check=True)
    return so_name, so_path.read_bytes()


def run_timed(cmd: list[str], env: dict[str, str], runs: int = 7) -> float:
    ts = []
    for i in range(runs + 2):
        t0 = time.perf_counter_ns()
        r = subprocess.run(cmd, env=env, capture_output=True, text=True)
        dt = (time.perf_counter_ns() - t0) / 1e6
        if r.returncode != 0:
            raise RuntimeError(f"Command failed: {cmd}\n{r.stderr}")
        if i >= 2:
            ts.append(dt)
    return round(statistics.median(ts), 3)


def run_timed_pair(cmd_a: list[str], env_a: dict[str, str], cmd_b: list[str], env_b: dict[str, str], runs: int = 11) -> tuple[float, float]:
    ta, tb = [], []
    for i in range(runs + 2):
        t0 = time.perf_counter_ns()
        ra = subprocess.run(cmd_a, env=env_a, capture_output=True, text=True)
        dta = (time.perf_counter_ns() - t0) / 1e6
        if ra.returncode != 0:
            raise RuntimeError(f"Command failed: {cmd_a}\n{ra.stderr}")
        t0 = time.perf_counter_ns()
        rb = subprocess.run(cmd_b, env=env_b, capture_output=True, text=True)
        dtb = (time.perf_counter_ns() - t0) / 1e6
        if rb.returncode != 0:
            raise RuntimeError(f"Command failed: {cmd_b}\n{rb.stderr}")
        if i >= 2:
            ta.append(dta)
            tb.append(dtb)
    return round(statistics.median(ta), 3), round(statistics.median(tb), 3)


def main() -> None:
    # Pin benchmark harness & all child tools (pip, uv, python3, ir) to P-cores 0..11 on hybrid x86-64 CPUs
    # to eliminate random E-core frequency-scaling lottery while preserving 12-thread parallelism for uv & ir.
    if hasattr(os, "sched_setaffinity"):
        try:
            avail = sorted(os.sched_getaffinity(0))
            if len(avail) > 12:
                os.sched_setaffinity(0, set(avail[:12]))
        except OSError:
            pass
    tmp = Path("/tmp/ir_full_bench")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    try:
        env = os.environ.copy()
        ir_cache = tmp / "ir_cache"
        uv_cache = tmp / "uv_cache"
        ir_cache.mkdir()
        uv_cache.mkdir()
        env_ir = dict(env, IR_CACHE_DIR=str(ir_cache))
        env_uv = dict(env, UV_CACHE_DIR=str(uv_cache))

        so_name, so_bytes = build_c_ext(tmp)

        # Build 29-wheel / 966-.py-file corpus (+ tests/ file for lambda pruning + v2 wheel for undo)
        wh = tmp / "wh"
        wh.mkdir()
        wheels = []
        for p in range(29):
            pkg = f"pkg{p:02d}"
            leaves = 33 if p < 9 else 32
            files = {f"{pkg}/__init__.py": f'VER = "1.0.0"\n'.encode()}
            if p == 0:
                files[f"{pkg}/__init__.py"] = b'VER = "1.0.0"\nfrom . import _fastmath\n'
                files[f"{pkg}/{so_name}"] = so_bytes
                files[f"{pkg}/data/info.json"] = b'{"status":"ok"}'
                files[f"{pkg}/tests/test_big.py"] = b'X = "' + b"a" * 8000 + b'"\n'
            for m in range(leaves):
                files[f"{pkg}/m{m:03d}.py"] = f"def f(x): return x + {p * 100 + m}\n".encode()
            wp = wh / f"{pkg}-1.0.0-py3-none-any.whl"
            write_wheel(wp, pkg, "1.0.0", files)
            wheels.append(wp)

        whl_v2 = wh / "pkg00-2.0.0-py3-none-any.whl"
        write_wheel(whl_v2, "pkg00", "2.0.0", {
            "pkg00/__init__.py": b'VER = "2.0.0"\n',
            "pkg00/extra_v2.py": b"V2 = True\n",
        })
        whl_strs = [str(w) for w in wheels]
        pkg_names = [f"pkg{p:02d}" for p in range(29)]

        # 1. Warm caches
        wv_hl = tmp / "wv_hl"
        wv_pk = tmp / "wv_pk"
        def run_checked(cmd, env=env_ir):
            r = subprocess.run(cmd, env=env, capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(f"FAILED: {cmd}\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}")
            return r
        # 0. Verify zero offline libcurl dlopen via live CLI fs-caps --json
        rfc = run_checked([str(IR_BIN), "fs-caps", ".", "--json"])
        fc_j = json.loads(rfc.stdout)
        assert fc_j["net_loaded"] is False, f"unexpected offline libcurl load: {fc_j}"
        run_checked([str(IR_BIN), "venv", str(wv_hl), "--python", PY_BIN, "--cache-dir", str(ir_cache)])
        run_checked([str(IR_BIN), "install-wheels", "--venv", str(wv_hl), "--cache-dir", str(ir_cache), "--mode", "hardlink", "--compile-bytecode", "--python", PY_BIN, *whl_strs])
        run_checked([str(IR_BIN), "venv", str(wv_pk), "--python", PY_BIN, "--cache-dir", str(ir_cache)])
        run_checked([str(IR_BIN), "install-wheels", "--venv", str(wv_pk), "--cache-dir", str(ir_cache), "--mode", "irpack-merged", "--python", PY_BIN, *whl_strs])

        wv_uv = tmp / "wv_uv"
        subprocess.run([UV_BIN, "venv", str(wv_uv), "--python", PY_BIN, "--offline"], check=True, env=env_uv, capture_output=True)
        subprocess.run([UV_BIN, "pip", "install", "--python", str(wv_uv / "bin/python"), "--offline", "--no-deps", "--compile-bytecode", "--find-links", str(wh), *pkg_names], check=True, env=env_uv, capture_output=True)

        # 2. Head-to-head install benchmarks
        def run_install_pair(label: str, cmd_fn, runs: int = 7) -> float:
            ts = []
            for i in range(runs + 2):
                d = tmp / f"inst_{label}_{i}"
                if d.exists():
                    shutil.rmtree(d)
                subprocess.run([str(IR_BIN), "venv", str(d), "--python", PY_BIN, "--cache-dir", str(ir_cache)], check=True, env=env_ir, capture_output=True)
                cmd, e = cmd_fn(d)
                t0 = time.perf_counter_ns()
                r = subprocess.run(cmd, env=e, capture_output=True, text=True)
                dt = (time.perf_counter_ns() - t0) / 1e6
                if r.returncode != 0:
                    raise RuntimeError(f"{label} failed: {r.stderr}")
                if i >= 2:
                    ts.append(dt)
            return round(statistics.median(ts), 3)

        uv_bc_ms = run_install_pair("uv_bc", lambda d: ([UV_BIN, "pip", "install", "--python", str(d / "bin/python"), "--offline", "--no-deps", "--compile-bytecode", "--find-links", str(wh), *pkg_names], env_uv))
        ir_hl_bc_ms = run_install_pair("ir_hl_bc", lambda d: ([str(IR_BIN), "install-wheels", "--venv", str(d), "--cache-dir", str(ir_cache), "--mode", "hardlink", "--compile-bytecode", "--python", PY_BIN, *whl_strs], env_ir))
        ir_pk_ms = run_install_pair("ir_pk", lambda d: ([str(IR_BIN), "install-wheels", "--venv", str(d), "--cache-dir", str(ir_cache), "--mode", "irpack-merged", "--python", PY_BIN, *whl_strs], env_ir))

        # pip baseline
        pv0 = tmp / "pip_v0"
        subprocess.run([PY_BIN, "-m", "venv", str(pv0)], check=True, capture_output=True)
        t0 = time.perf_counter_ns()
        subprocess.run([str(pv0 / "bin/pip"), "install", "--no-index", "--no-deps", "--find-links", str(wh), *pkg_names], check=True, capture_output=True)
        pip_ms = round((time.perf_counter_ns() - t0) / 1e6, 3)

        # 3. Lockfile --check vs uv on real 277-pkg hermes-agent uv.lock (if present) + 500-pkg lock
        lock_bench = {}
        hermes_dir = Path("/home/mohammed/.hermes/hermes-agent")
        if (hermes_dir / "uv.lock").exists() and (hermes_dir / "pyproject.toml").exists():
            hd = tmp / "hermes_lock_copy"
            hd.mkdir()
            shutil.copy2(hermes_dir / "pyproject.toml", hd / "pyproject.toml")
            shutil.copy2(hermes_dir / "uv.lock", hd / "uv.lock")
            ir_sc_ms = run_timed([str(IR_BIN), "lock", "--compile-sidecar", "--project", str(hd)], env_ir, runs=9)
            ir_lk_ms = run_timed([str(IR_BIN), "lock", "--check", "--frozen", "--project", str(hd)], env_ir, runs=11)
            uv_lk_ms = run_timed([UV_BIN, "lock", "--check", "--offline", "--project", str(hd)], env_uv, runs=7)
            lock_bench = {
                "project": "hermes-agent",
                "uv_lock_bytes": (hd / "uv.lock").stat().st_size,
                "ir_lock_bin_bytes": (hd / ".ir/lock.bin").stat().st_size,
                "ir_compile_sidecar_ms": ir_sc_ms,
                "uv_check_ms": uv_lk_ms,
                "ir_check_ms": ir_lk_ms,
                "speedup": round(uv_lk_ms / ir_lk_ms, 2),
            }

        # 4. Selective import: eager vs ir run --lazy (180 1-line stub modules + realistic 180 class modules, call 1)
        lazy_script = tmp / "lazy_demo.py"
        lazy_script.write_text(
            "import importlib\n"
            "mods = [importlib.import_module(f'pkg{p:02d}.m{m:03d}') for p in range(1, 7) for m in range(30)]\n"
            "print(mods[0].f(10))\n"
        )
        t_eager, t_lazy = run_timed_pair(
            [str(wv_pk / "bin/python"), str(lazy_script)], env_ir,
            [str(wv_pk / "bin/python"), "-X", "ir_lazy", str(lazy_script)], dict(env_ir, IR_LAZY_IMPORTS="1"),
            runs=13,
        )

        rwh = tmp / "rwh"
        rwh.mkdir()
        rwheels = []
        for p in range(1, 7):
            rpkg = f"rpkg{p:02d}"
            rfiles = {f"{rpkg}/__init__.py": b'VER = "1.0.0"\n'}
            for m in range(30):
                rbody = "\n".join(
                    [f"class Schema_{k}:\n    field_{k} = {k}\n    def validate(self, v): return v + {k}\n" for k in range(25)]
                    + [f"def f(x): return x + {p * 100 + m}\n"]
                )
                rfiles[f"{rpkg}/m{m:03d}.py"] = rbody.encode()
            rwp = rwh / f"{rpkg}-1.0.0-py3-none-any.whl"
            write_wheel(rwp, rpkg, "1.0.0", rfiles)
            rwheels.append(str(rwp))
        wv_rpk = tmp / "wv_rpk"
        run_checked([str(IR_BIN), "venv", str(wv_rpk), "--python", PY_BIN, "--cache-dir", str(ir_cache)])
        run_checked([str(IR_BIN), "install-wheels", "--venv", str(wv_rpk), "--cache-dir", str(ir_cache), "--mode", "irpack-merged", "--python", PY_BIN, *rwheels])
        rlazy_script = tmp / "rlazy_demo.py"
        rlazy_script.write_text(
            "import importlib\n"
            "mods = [importlib.import_module(f'rpkg{p:02d}.m{m:03d}') for p in range(1, 7) for m in range(30)]\n"
            "print(mods[0].f(10))\n"
        )
        t_reager, t_rlazy = run_timed_pair(
            [str(wv_rpk / "bin/python"), str(rlazy_script)], env_ir,
            [str(wv_rpk / "bin/python"), "-X", "ir_lazy", str(rlazy_script)], dict(env_ir, IR_LAZY_IMPORTS="1"),
            runs=13,
        )

        # 5. Live loopback HTTP PEP 691 + audited streaming SHA-256 + tamper quarantine delete
        tiny_buf = write_wheel(tmp / "tiny.whl", "tiny", "1.0.0", {"tiny/__init__.py": b"V = 1\n"})
        tiny_sha = hashlib.sha256(tiny_buf).hexdigest()
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path.startswith("/simple/tiny"):
                    b = json.dumps({"meta":{"api-version":"1.1"},"name":"tiny","files":[{"filename":"tiny-1.0.0-py3-none-any.whl","url":"/files/tiny.whl","hashes":{"sha256":tiny_sha},"yanked":False}]}).encode()
                    self.send_response(200); self.send_header("Content-Type","application/vnd.pypi.simple.v1+json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
                elif self.path == "/files/tiny.whl":
                    self.send_response(200); self.send_header("Content-Length",str(len(tiny_buf))); self.end_headers(); self.wfile.write(tiny_buf)
                elif self.path.startswith("/simple/badpkg"):
                    b = json.dumps({"meta":{"api-version":"1.1"},"name":"badpkg","files":[{"filename":"badpkg-1.0.0-py3-none-any.whl","url":"/files/bad.whl","hashes":{"sha256":tiny_sha},"yanked":False}]}).encode()
                    self.send_response(200); self.send_header("Content-Type","application/vnd.pypi.simple.v1+json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
                elif self.path == "/files/bad.whl":
                    b = b"tampered"
                    self.send_response(200); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
                else:
                    self.send_response(404); self.end_headers()
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            env_lo = dict(env_ir, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
            rf = subprocess.run([str(IR_BIN), "fetch", "tiny", "--index-url", f"http://127.0.0.1:{port}/simple", "--cache-dir", str(ir_cache), "--download-wheel", "--json"], check=True, capture_output=True, text=True, env=env_lo)
            fetch_ok = json.loads(rf.stdout)["downloaded"] == "tiny-1.0.0-py3-none-any.whl"
            rb = subprocess.run([str(IR_BIN), "fetch", "badpkg", "--index-url", f"http://127.0.0.1:{port}/simple", "--cache-dir", str(ir_cache), "--download-wheel"], capture_output=True, text=True, env=env_lo)
            tamper_blocked = rb.returncode != 0 and "HashMismatch" in rb.stderr
        finally:
            srv.shutdown()

        # 6. ir undo generation rollback (< 2 ms)
        undo_v = tmp / "undo_venv"
        subprocess.run([str(IR_BIN), "venv", str(undo_v), "--python", PY_BIN, "--cache-dir", str(ir_cache)], check=True, env=env_ir, capture_output=True)
        subprocess.run([str(IR_BIN), "install-wheels", "--venv", str(undo_v), "--cache-dir", str(ir_cache), "--mode", "irpack-merged", str(wheels[0])], check=True, env=env_ir, capture_output=True)
        subprocess.run([str(IR_BIN), "install-wheels", "--venv", str(undo_v), "--cache-dir", str(ir_cache), "--mode", "irpack-merged", str(whl_v2)], check=True, env=env_ir, capture_output=True)
        ru = subprocess.run([str(IR_BIN), "undo", "--venv", str(undo_v), "--cache-dir", str(ir_cache), "--json"], check=True, capture_output=True, text=True, env=env_ir)
        undo_j = json.loads(ru.stdout)
        v_check = subprocess.check_output([str(undo_v / "bin/python"), "-c", "import pkg00; print(pkg00.VER)"], text=True).strip()
        assert v_check == "1.0.0", f"undo failed, got {v_check}"

        # 7. ir doctor (< 2 ms native ABI/ISA/ODR scan)
        rd = subprocess.run([str(IR_BIN), "doctor", "--venv", str(wv_hl), "--cache-dir", str(ir_cache), "--json"], check=True, capture_output=True, text=True, env=env_ir)
        doc_j = json.loads(rd.stdout)

        # 8. ir audit (typo-squat + OSV fixture + .pth scan)
        osv_db = tmp / "osv.json"
        osv_db.write_text('{"vulns":["pkg00==1.0.0"]}\n')
        ra = subprocess.run([str(IR_BIN), "audit", "--venv", str(wv_hl), "--cache-dir", str(ir_cache), "--osv-db", str(osv_db), "--json"], capture_output=True, text=True, env=env_ir)
        audit_j = json.loads(ra.stdout)
        assert audit_j["alerts"] >= 1

        # 9. ir bundle --target aws-lambda
        bzip = tmp / "lambda.zip"
        rbun = subprocess.run([str(IR_BIN), "bundle", "--target", "aws-lambda", "--venv", str(wv_hl), "--cache-dir", str(ir_cache), "--budget-mb", "250", "-o", str(bzip), "--json"], check=True, capture_output=True, text=True, env=env_ir)
        bun_j = json.loads(rbun.stdout)
        assert bun_j["pruned_files"] >= 1 and bzip.exists()

        # 10. Deterministic 4-layer ir oci build (verify identical manifest digest across 2 runs!)
        oci1 = tmp / "oci1"
        oci2 = tmp / "oci2"
        ro1 = subprocess.run([str(IR_BIN), "oci", "build", "--venv", str(wv_pk), "--cache-dir", str(ir_cache), "--tag", "ir-bench:1", "-o", str(oci1), "--json"], check=True, capture_output=True, text=True, env=env_ir)
        ro2 = subprocess.run([str(IR_BIN), "oci", "build", "--venv", str(wv_pk), "--cache-dir", str(ir_cache), "--tag", "ir-bench:1", "-o", str(oci2), "--json"], check=True, capture_output=True, text=True, env=env_ir)
        oj1, oj2 = json.loads(ro1.stdout), json.loads(ro2.stdout)
        assert oj1["manifest_digest"] == oj2["manifest_digest"], "OCI build not reproducible!"

        # 11. Zero-ZMQ headless ir run nb.ipynb
        nb_in = tmp / "demo.ipynb"
        nb_out = tmp / "demo_out.ipynb"
        nb_in.write_text(json.dumps({
            "cells": [
                {"cell_type": "code", "source": ["x = 20\n"]},
                {"cell_type": "code", "source": ["print('nb-ok', x + 22)\n"]},
            ],
            "metadata": {}, "nbformat": 4, "nbformat_minor": 5,
        }))
        rnb = subprocess.run([str(IR_BIN), "run", "--venv", str(wv_pk), "--out", str(nb_out), str(nb_in)], check=True, capture_output=True, text=True, env=env_ir)
        assert "nb-ok 42" in rnb.stdout and nb_out.exists()

        # 12. Native stdio ir mcp serve JSON-RPC roundtrip
        mcp_req = (
            json.dumps({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}) + "\n"
            + json.dumps({"jsonrpc":"2.0","method":"notifications/initialized"}) + "\n"
            + json.dumps({"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}) + "\n"
        )
        rmcp = subprocess.run([str(IR_BIN), "mcp", "serve"], input=mcp_req, capture_output=True, text=True, env=env_ir, timeout=10)
        assert rmcp.returncode == 0 and "ir_fs_caps" in rmcp.stdout and "ir_doctor" in rmcp.stdout

        # 13. Fail-closed Linux Landlock ir run --sandbox (target outside /tmp!)
        sb_script = tmp / "sb_test.py"
        forbidden = Path.home() / ".ir_landlock_bench_forbidden.tmp"
        if forbidden.exists():
            forbidden.unlink()
        sb_script.write_text(f"import sys\ntry:\n    open({str(forbidden)!r}, 'w').write('x')\n    print('ESCAPED')\nexcept PermissionError:\n    print('BLOCKED_BY_KERNEL')\n")
        try:
            rsb = subprocess.run([str(IR_BIN), "run", "--sandbox", "--venv", str(wv_pk), str(sb_script)], capture_output=True, text=True, env=env_ir)
            sb_status = "fail-closed-126" if rsb.returncode == 126 else ("blocked-by-kernel" if "BLOCKED_BY_KERNEL" in rsb.stdout and not forbidden.exists() else f"rc={rsb.returncode}:{rsb.stdout}")
            assert sb_status in ("blocked-by-kernel", "fail-closed-126"), sb_status
        finally:
            if forbidden.exists():
                forbidden.unlink()

        # 14. Cold import 966 modules (std vs irpack)
        imp_all = "import importlib\nfor p in range(29):\n  importlib.import_module(f'pkg{p:02d}')\n  for m in range(33 if p<9 else 32): importlib.import_module(f'pkg{p:02d}.m{m:03d}')\n"
        t_imp_std, t_imp_pk = run_timed_pair(
            [str(wv_hl / "bin/python"), "-c", imp_all], env_ir,
            [str(wv_pk / "bin/python"), "-c", imp_all], env_ir,
            runs=11,
        )

        # 15. Self-profiling core subsystem telemetry (ir bench-core --iters 5000 --json)
        rbc = run_checked([str(IR_BIN), "bench-core", "--iters", "5000", "--json"])
        bench_core_j = json.loads(rbc.stdout)

        results = {
            "versions": {
                "ir": subprocess.check_output([str(IR_BIN), "--version"], text=True).strip(),
                "uv": subprocess.check_output([UV_BIN, "--version"], text=True).strip(),
                "python": sys.version.split()[0],
            },
            "binary_bytes": {"ir": IR_BIN.stat().st_size, "uv": Path(UV_BIN).stat().st_size},
            "install_29w_966py_ms": {
                "pip": pip_ms,
                "uv_compile_bytecode": uv_bc_ms,
                "ir_hardlink_compile_bytecode": ir_hl_bc_ms,
                "ir_irpack_merged": ir_pk_ms,
            },
            "lock_check": lock_bench,
            "cold_import_966_ms": {"std_venv": t_imp_std, "irpack_merged": t_imp_pk},
            "lazy_import_180mods_ms": {"eager": t_eager, "lazy": t_lazy},
            "lazy_import_180mods_realistic_ms": {
                "eager": t_reager,
                "lazy": t_rlazy,
                "speedup": round(t_reager / t_rlazy, 2),
            },
            "bench_core_5000": bench_core_j,
            "differentiators": {
                "http_pep691_fetch_ok": fetch_ok,
                "http_tamper_rejected": tamper_blocked,
                "offline_net_loaded": fc_j["net_loaded"],
                "ir_undo_us": undo_j["elapsed_us"],
                "ir_doctor_us": doc_j["elapsed_us"],
                "ir_doctor_scanned": doc_j["scanned"],
                "ir_audit_alerts": audit_j["alerts"],
                "ir_bundle_pruned_files": bun_j["pruned_files"],
                "ir_bundle_pruned_bytes": bun_j["pruned_bytes"],
                "ir_bundle_zip_bytes": bun_j["zip_bytes"],
                "ir_bundle_elapsed_us": bun_j["elapsed_us"],
                "ir_oci_reproducible": oj1["manifest_digest"] == oj2["manifest_digest"],
                "ir_oci_elapsed_us": oj1["elapsed_us"],
                "ir_oci_layers": oj1["layers"],
                "ir_oci_digest": oj1["manifest_digest"],
                "ir_notebook_headless_ok": True,
                "ir_mcp_stdio_ok": True,
                "ir_sandbox_status": sb_status,
            },
        }
        OUT_JSON.write_text(json.dumps(results, indent=2) + "\n")
        print(json.dumps(results, indent=2))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
