# X.com Launch Thread — Infrarouge (`ir`)

Copy-paste ready 4-post thread. Each post is kept under 280 weighted characters (URLs count as 23 chars on X).

---

### Post 1 — Hook + Video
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

---

### Post 2 — Benchmark Card
**Attach:** `assets/x_benchmark_card.png` (`1600×900`)

```text
Same Linux x86-64 ext4 host, Python 3.14.4, uv 0.11.19:

• Binary: 2.89 MiB vs 57.4 MiB (19.8× smaller, libc.so.6 only)
• Lock check (hermes-agent): 1.22 ms vs 48.6 ms (40× faster)
• Cold 966-mod import: openat 1,023 → 37 (27.6× fewer)
• Offline ir undo: 0.38 ms
```

---

### Post 3 — How It Works
**No attachment (or attach `bench/ir_final_benchmarks.png`)**

```text
How it hits those numbers:

• ir-pycd compiles PEP 552 .pyc once per machine, then links them
• Hybrid IRPACK01 mmaps Python bytecode (keeps .so/data on disk)
• .ir/lock.bin gives O(R+E) lock checks beside uv.lock
• SimFs crash-cut tests guard atomic generation swaps
```

---

### Post 4 — Honest Caveats + Credit
**No attachment**

```text
Honest caveats: Blood v0.0.22 is pre-alpha, tested on Linux x86-64 ext4 so far. TLS, SHA-256 & Zstd use host libcurl/libcrypto/libzstd via lazy dlopen (0 ms offline). Opt-in --lazy lost on 1-line stubs (18.5 vs 16.9 ms), so it stays opt-in.

Shoutout @kitlangton @thdxr & bpip!
```

---

## Posting Checklist

1. Post 1 with **`assets/ir_demo.mp4`**.
2. Reply with Post 2 attaching **`assets/x_benchmark_card.png`**.
3. Reply with Post 3 (optionally attach **`bench/ir_final_benchmarks.png`**).
4. Reply with Post 4 to close the thread with honest caveats and tags.
5. Pin Post 1 on your profile during launch week.
