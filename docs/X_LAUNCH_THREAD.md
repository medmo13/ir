# X.com Launch Threads — Infrarouge (`ir`)

Three ready-to-paste thread options. Every post is verified strictly under 280 X-weighted characters (URLs count as 23 chars).

---

## Option A — The Full Stunt Mashup (Recommended)

### Post A1 — Blink-and-You-Missed-It Hook + 2.89 MiB Clown Car
**Attach:** `assets/ir_stunt_v4.mp4` (`1280×720`, 30 fps H.264 + Blood-style SFX, `20.0 s`)

```text
uv is ultraviolet. ir is infrarouge.

That crimson flash was ir installing 29 packages (966 .py + .pyc) in real time: 7.9 ms.

2.89 MiB in @blood_lang. libc.so.6 only. Still packed: ELF doctor, Landlock sandbox, 0.38 ms undo, OCI builder & MCP server.

https://github.com/medmo13/ir
```

### Post A2 — FLIR Thermal-Camera Card
**Attach:** `assets/flir_thermal_card.png` (`1600×900`)

```text
Literal infrarouge — lower energy, less heat, sees in the dark:

• pip: 345.4 ms (white-hot · 4,246 syscalls)
• uv 0.11.19: 130.5 ms (orange-hot · 57.4 MiB)
• ir (IRPACK01): 7.9 ms (stone-cold · 2.89 MiB · 120 syscalls)

16.5× faster than uv. 19.8× smaller binary.
```

### Post A3 — Reverse-Pitch Honesty
**No attachment (or attach `bench/ir_final_benchmarks.png`)**

```text
My --lazy import trick lost: 18.5 vs 16.9 ms eager on 1-line stubs. So it stays opt-in.

What actually won:
• ir-pycd compiles .pyc once, then links
• Hybrid IRPACK01 mmaps bytecode (keeps .so on disk)
• .ir/lock.bin checks hermes-agent in 1.22 ms (40× vs uv)
```

### Post A4 — Honest Caveats + Credit
**No attachment**

```text
Caveats: Blood v0.0.22 is pre-alpha, verified on Linux x86-64 ext4 (Python 3.14.4). External TLS, SHA-256 & Zstd use host libcurl/libcrypto/libzstd via lazy dlopen (0 ms offline).

Shoutout @kitlangton @thdxr & bpip!
```

---

## Option B — Reverse-Pitch / Kernel Autopsy

### Post B1 — Failure First + Autopsy Video
**Attach:** `assets/ir_autopsy_v2.mp4` (`1280×720`, 30 fps H.264, `12.5 s`)

```text
My "clever" lazy-import optimization for Python lost (18.5 ms vs 16.9 ms eager). Kept it opt-in.

Here's the weird mmap + SimFs trick in @blood_lang that actually beat uv by 16.5× (7.9 ms vs 130.5 ms on 29 wheels / 966 .py files):

https://github.com/medmo13/ir
```

### Post B2 — Raw `strace` Receipts
**Attach:** `assets/flir_thermal_card.png` (`1600×900`)

```text
Every cold import of 966 modules, Python knocks on Linux's door 4,246 times:
• openat: 1,023
• newfstatat: 3,223

IRPACK01 locks bytecode in one mmap archive (C extensions & data stay on disk):
• openat: 37 (27.6× fewer)
• newfstatat: 83 (38.8× fewer)
```

### Post B3 — Pull the Power Cord (`SimFs`)
**No attachment**

```text
I simulated yanking the power cable mid-install at every syscall cut using Blood's std.sys.SimFs (16 seeds/cut).

It caught a real missing sync_dir_os before publishing .ir/current-gen. Fixed & proven. Plus offline ir undo rolls back a venv in 0.38 ms.
```

### Post B4 — Scope & Links
**No attachment**

```text
Same host receipts: 2.89 MiB binary (libc.so.6 only, 19.8× smaller than uv 57.4 MiB), 1.22 ms hermes-agent lock check (40× vs uv).

Blood v0.0.22 pre-alpha · Linux x86-64 ext4 · audited TLS/SHA-256 via host libs.
MIT: https://github.com/medmo13/ir
```

---

## Option C — Original Clean Thread

### Post C1 — Hook + Video
**Attach:** `assets/ir_demo.mp4` (`1280×720`, 30 fps H.264, `12.5 s`)

```text
uv is ultraviolet. ir is infrarouge.

I built Infrarouge (ir) — a 2.89 MiB Python package manager in @blood_lang (inspired by bpip).

29 wheels / 966 .py files (+ .pyc):
pip: 345 ms
uv: 130 ms
ir hardlink: 20 ms
ir IRPACK01: 7.9 ms

Repo: https://github.com/medmo13/ir
```

### Post C2 — Benchmark Card
**Attach:** `assets/x_benchmark_card.png` (`1600×900`)

```text
Same Linux x86-64 ext4 host, Python 3.14.4, uv 0.11.19:

• Binary: 2.89 MiB vs 57.4 MiB (19.8× smaller, libc.so.6 only)
• Lock check (hermes-agent): 1.22 ms vs 48.6 ms (40× faster)
• Cold 966-mod import: openat 1,023 → 37 (27.6× fewer)
• Offline ir undo: 0.38 ms
```

### Post C3 — How It Works
**No attachment (or attach `bench/ir_final_benchmarks.png`)**

```text
How it hits those numbers:

• ir-pycd compiles PEP 552 .pyc once per machine, then links them
• Hybrid IRPACK01 mmaps Python bytecode (keeps .so/data on disk)
• .ir/lock.bin gives O(R+E) lock checks beside uv.lock
• SimFs crash-cut tests guard atomic generation swaps
```

### Post C4 — Honest Caveats + Credit
**No attachment**

```text
Honest caveats: Blood v0.0.22 is pre-alpha, tested on Linux x86-64 ext4 so far. TLS, SHA-256 & Zstd use host libcurl/libcrypto/libzstd via lazy dlopen (0 ms offline). Opt-in --lazy lost on 1-line stubs (18.5 vs 16.9 ms), so it stays opt-in.

Shoutout @kitlangton @thdxr & bpip!
```
