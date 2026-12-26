#!/usr/bin/env python3
import json
import os
import re
import resource
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

IR_BIN = "/home/mohammed/Codes/ir/ir"
UV_BIN = shutil.which("uv") or "/home/mohammed/.local/bin/uv"
HERMES_DIR = Path("/home/mohammed/.hermes/hermes-agent")
OUT_JSON = Path("/home/mohammed/Codes/ir/bench/phase1_results.json")


def measure_cmd(cmd, cwd=None, runs=30, warmup=5):
    for _ in range(warmup):
        subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    times_ms = []
    for _ in range(runs):
        t0 = time.perf_counter_ns()
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t1 = time.perf_counter_ns()
        if r.returncode != 0:
            raise RuntimeError(f"Command failed ({r.returncode}): {cmd}")
        times_ms.append((t1 - t0) / 1e6)
    return {
        "median_ms": statistics.median(times_ms),
        "mean_ms": statistics.mean(times_ms),
        "min_ms": min(times_ms),
        "p95_ms": sorted(times_ms)[int(0.95 * (len(times_ms) - 1))],
        "runs": runs,
    }


def measure_rss_kib(cmd, cwd=None):
    r = subprocess.run(
        ["/usr/bin/time", "-v", *cmd],
        cwd=cwd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", r.stderr)
    return int(m.group(1)) if m else 0


def make_synthetic_project(root: Path, n_pkgs: int):
    root.mkdir(parents=True, exist_ok=True)
    # Build a valid uv.lock v1 project with n_pkgs packages and ~2-3 deps per package
    py_lines = [
        "[project]",
        f'name = "bench-{n_pkgs}"',
        'version = "0.1.0"',
        'requires-python = ">=3.11"',
        "dependencies = [",
    ]
    for i in range(min(5, n_pkgs)):
        py_lines.append(f'    "pkg-{i}==1.0.0",')
    py_lines.append("]")
    (root / "pyproject.toml").write_text("\n".join(py_lines) + "\n")

    lock_lines = [
        "version = 1",
        'requires-python = ">=3.11"',
        "",
        "[[package]]",
        f'name = "bench-{n_pkgs}"',
        'version = "0.1.0"',
        'source = { virtual = "." }',
        "dependencies = [",
    ]
    for i in range(min(5, n_pkgs)):
        lock_lines.append(f'    {{ name = "pkg-{i}" }},')
    lock_lines.append("]")
    lock_lines.append("")
    lock_lines.append("[package.metadata]")
    lock_lines.append("requires-dist = [")
    for i in range(min(5, n_pkgs)):
        lock_lines.append(f'    {{ name = "pkg-{i}", specifier = "==1.0.0" }},')
    lock_lines.append("]")

    for i in range(n_pkgs):
        lock_lines.append("")
        lock_lines.append("[[package]]")
        lock_lines.append(f'name = "pkg-{i}"')
        lock_lines.append('version = "1.0.0"')
        lock_lines.append('source = { registry = "https://pypi.org/simple" }')
        deps = [j for j in (i + 1, i + 2, i + 3) if j < n_pkgs]
        if deps:
            lock_lines.append("dependencies = [")
            for j in deps:
                lock_lines.append(f'    {{ name = "pkg-{j}" }},')
            lock_lines.append("]")
    (root / "uv.lock").write_text("\n".join(lock_lines) + "\n")


def bench_python_packaging(iters=50_000):
    from packaging.markers import Marker
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version
    import re as _re

    pep_re = _re.compile(r"[-_.]+")
    t0 = time.perf_counter_ns()
    for _ in range(iters):
        _ = pep_re.sub("-", "PyTorch___CUDA..12").lower()
    t1 = time.perf_counter_ns()
    pep503_ns = (t1 - t0) / iters

    t2 = time.perf_counter_ns()
    for _ in range(iters):
        v1 = Version("2.14.3rc1.post2")
        v2 = Version("2.14.3")
        _ = v1 < v2
    t3 = time.perf_counter_ns()
    pep440_ns = (t3 - t2) / iters

    m = Marker("sys_platform == 'linux' and python_version >= '3.12'")
    env = {"sys_platform": "linux", "python_version": "3.14"}
    t4 = time.perf_counter_ns()
    for _ in range(iters):
        _ = m.evaluate(env)
    t5 = time.perf_counter_ns()
    marker_ns = (t5 - t4) / iters

    return {
        "pep503_ns": pep503_ns,
        "pep440_ns": pep440_ns,
        "marker_ns": marker_ns,
    }


def main():
    tmp = Path(tempfile.mkdtemp(prefix="ir_phase1_bench_"))
    results = {
        "host": os.uname().sysname + " " + os.uname().machine,
        "ir_version": subprocess.check_output([IR_BIN, "--version"], text=True).strip(),
        "uv_version": subprocess.check_output([UV_BIN, "--version"], text=True).strip(),
        "binary_bytes": {
            "ir": os.path.getsize(IR_BIN),
            "uv": os.path.getsize(UV_BIN),
        },
        "lock_check": {},
    }
    try:
        # Interleaved lock --check benchmarks at 30, 100, and 500 packages
        for n in (30, 100, 500):
            proj = tmp / f"p{n}"
            make_synthetic_project(proj, n)
            # Confirm real uv accepts our uv.lock
            uv_chk = subprocess.run(
                [UV_BIN, "lock", "--check", "--offline"],
                cwd=proj,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            uv_ok = (uv_chk.returncode == 0)
            subprocess.run([IR_BIN, "lock", "--compile-sidecar", "--project", str(proj)], check=True)
            bin_bytes = (proj / ".ir" / "lock.bin").stat().st_size
            lock_toml_bytes = (proj / "uv.lock").stat().st_size

            # Warm interleaved runs (30 each)
            ir_times, ir_frozen_times, uv_times = [], [], []
            for r in range(35):
                if r % 2 == 0:
                    t0 = time.perf_counter_ns()
                    subprocess.run([IR_BIN, "lock", "--check", "--project", str(proj)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                    t1 = time.perf_counter_ns()
                    t2 = time.perf_counter_ns()
                    subprocess.run([IR_BIN, "lock", "--check", "--frozen", "--project", str(proj)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                    t3 = time.perf_counter_ns()
                    if uv_ok:
                        t4 = time.perf_counter_ns()
                        subprocess.run([UV_BIN, "lock", "--check", "--offline"], cwd=proj, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                        t5 = time.perf_counter_ns()
                else:
                    if uv_ok:
                        t4 = time.perf_counter_ns()
                        subprocess.run([UV_BIN, "lock", "--check", "--offline"], cwd=proj, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                        t5 = time.perf_counter_ns()
                    t2 = time.perf_counter_ns()
                    subprocess.run([IR_BIN, "lock", "--check", "--frozen", "--project", str(proj)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                    t3 = time.perf_counter_ns()
                    t0 = time.perf_counter_ns()
                    subprocess.run([IR_BIN, "lock", "--check", "--project", str(proj)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                    t1 = time.perf_counter_ns()
                if r >= 5:
                    ir_times.append((t1 - t0) / 1e6)
                    ir_frozen_times.append((t3 - t2) / 1e6)
                    if uv_ok:
                        uv_times.append((t5 - t4) / 1e6)

            results["lock_check"][str(n)] = {
                "uv_accepted": uv_ok,
                "uv_stderr": uv_chk.stderr.strip() if not uv_ok else "",
                "uv_lock_bytes": lock_toml_bytes,
                "ir_lock_bin_bytes": bin_bytes,
                "ir_median_ms": statistics.median(ir_times),
                "ir_frozen_median_ms": statistics.median(ir_frozen_times),
                "uv_median_ms": statistics.median(uv_times) if uv_times else None,
                "ir_rss_kib": measure_rss_kib([IR_BIN, "lock", "--check", "--project", str(proj)]),
                "uv_rss_kib": measure_rss_kib([UV_BIN, "lock", "--check", "--offline"], cwd=proj) if uv_ok else None,
            }

        # Real-world read-only hermes-agent uv.lock test (copied into tmp so hermes is untouched!)
        if (HERMES_DIR / "uv.lock").exists() and (HERMES_DIR / "pyproject.toml").exists():
            hp = tmp / "hermes_ro"
            hp.mkdir()
            shutil.copy2(HERMES_DIR / "pyproject.toml", hp / "pyproject.toml")
            shutil.copy2(HERMES_DIR / "uv.lock", hp / "uv.lock")
            t0 = time.perf_counter_ns()
            comp = subprocess.run([IR_BIN, "lock", "--compile-sidecar", "--project", str(hp)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            t1 = time.perf_counter_ns()
            if comp.returncode == 0:
                chk_json = subprocess.check_output([IR_BIN, "lock", "--check", "--project", str(hp), "--json"], text=True).strip()
                results["real_world_hermes"] = {
                    "ok": True,
                    "compile_ms": (t1 - t0) / 1e6,
                    "uv_lock_bytes": (hp / "uv.lock").stat().st_size,
                    "ir_lock_bin_bytes": (hp / ".ir" / "lock.bin").stat().st_size,
                    "check": json.loads(chk_json),
                    "ir_check_median_ms": measure_cmd([IR_BIN, "lock", "--check", "--project", str(hp)])["median_ms"],
                    "ir_frozen_median_ms": measure_cmd([IR_BIN, "lock", "--check", "--frozen", "--project", str(hp)])["median_ms"],
                }
            else:
                results["real_world_hermes"] = {"ok": False, "stderr": comp.stderr.strip()}

        # Core microbenchmarks
        core_raw = subprocess.check_output([IR_BIN, "bench-core", "--iters", "200000", "--json"], text=True).strip()
        results["ir_core"] = json.loads(core_raw)
        results["python_packaging"] = bench_python_packaging(iters=50_000)

        OUT_JSON.write_text(json.dumps(results, indent=2) + "\n")
        print(json.dumps(results, indent=2))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
