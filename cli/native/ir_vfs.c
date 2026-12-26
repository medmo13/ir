// Thin portable C11 leaf for host VFS probing, fast hardlink/reflink, and
// lazy dlopen of audited OS SHA-256 (zero DT_NEEDED bloat on Linux).
#define _GNU_SOURCE
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

static int ir_copy_cpath(const uint8_t *p, size_t len, char out[4096]) {
    if (!p || len == 0 || len >= 4096) return -22;
    if (memchr(p, '\0', len) != NULL) return -22;
    memcpy(out, p, len);
    out[len] = '\0';
    return 0;
}

#ifdef _WIN32
#include <windows.h>
#include <bcrypt.h>
#include <direct.h>
#pragma comment(lib, "bcrypt.lib")

int32_t ir_vfs_probe_fs(
    const char *path,
    uint64_t *out_magic,
    uint64_t *out_dev,
    uint64_t *out_bsize,
    uint64_t *out_flags
) {
    char root[MAX_PATH] = {0};
    char fsname[64] = {0};
    DWORD serial = 0;
    DWORD maxcomp = 0;
    DWORD fsflags = 0;
    if (!GetVolumePathNameA(path, root, sizeof(root))) return -1;
    if (!GetVolumeInformationA(root, NULL, 0, &serial, &maxcomp, &fsflags, fsname, sizeof(fsname))) return -1;
    uint64_t magic = 0;
    if (strcmp(fsname, "ReFS") == 0 && (fsflags & 0x00200000u)) {
        magic = 0x52654653ull;
    } else if (strcmp(fsname, "NTFS") == 0) {
        magic = 0x4E544653ull;
    }
    *out_magic = magic;
    *out_dev = (uint64_t)serial;
    *out_bsize = 4096ull;
    *out_flags = (uint64_t)fsflags;
    return 0;
}

int32_t ir_vfs_clone_or_link(const char *src, const char *dst, int32_t prefer_reflink) {
    (void)prefer_reflink;
    if (CreateHardLinkA(dst, src, NULL)) return 0;
    DWORD err = GetLastError();
    if (err == ERROR_TOO_MANY_LINKS) return -31;
    if (err == ERROR_ALREADY_EXISTS || err == ERROR_FILE_EXISTS) return -17;
    if (err == ERROR_NOT_SAME_DEVICE) return -18;
    if (err == ERROR_ACCESS_DENIED || err == ERROR_SHARING_VIOLATION) return -13;
    return -(int32_t)err;
}

int32_t ir_vfs_chmod(const char *path, uint32_t mode) {
    (void)path;
    (void)mode;
    return 0;
}

static int ir_mkdir_p_fast_win(char *path) {
    size_t n = strlen(path);
    while (n > 1 && (path[n - 1] == '/' || path[n - 1] == '\\')) {
        path[--n] = '\0';
    }
    if (_mkdir(path) == 0 || errno == EEXIST) return 0;
    if (errno != ENOENT) return -errno;
    char *sep = strrchr(path, '/');
    char *sep2 = strrchr(path, '\\');
    if (sep2 && (!sep || sep2 > sep)) sep = sep2;
    if (!sep || sep == path) return -ENOENT;
    char saved = *sep;
    *sep = '\0';
    int rc = ir_mkdir_p_fast_win(path);
    *sep = saved;
    if (rc != 0) return rc;
    if (_mkdir(path) == 0 || errno == EEXIST) return 0;
    return -errno;
}

int32_t ir_vfs_mkdir_p_s(const uint8_t *p, size_t len) {
    char buf[4096];
    int rc = ir_copy_cpath(p, len, buf);
    if (rc != 0) return rc;
    return ir_mkdir_p_fast_win(buf);
}

int32_t ir_vfs_sha256_audited(const uint8_t *data, size_t len, uint8_t *out32, size_t out_len) {
    if (out_len < 32) return -1;
    BCRYPT_ALG_HANDLE alg = NULL;
    if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, NULL, 0) != 0) return -1;
    NTSTATUS st = BCryptHash(alg, NULL, 0, (PUCHAR)data, (ULONG)len, out32, 32);
    BCryptCloseAlgorithmProvider(alg, 0);
    return (st == 0) ? 0 : -1;
}

#else

#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

#ifdef __APPLE__
#include <CommonCrypto/CommonDigest.h>
#include <sys/clonefile.h>
#include <sys/mount.h>
#include <sys/param.h>
#else
#include <dlfcn.h>
#include <sys/vfs.h>
#ifndef FICLONE
#define FICLONE _IOW(0x94, 9, int)
#endif
#endif

int32_t ir_vfs_probe_fs(
    const char *path,
    uint64_t *out_magic,
    uint64_t *out_dev,
    uint64_t *out_bsize,
    uint64_t *out_flags
) {
    struct statfs sfs;
    struct stat st;
    if (statfs(path, &sfs) != 0) return -errno;
    if (stat(path, &st) != 0) return -errno;
#ifdef __APPLE__
    uint64_t magic = 0;
    if (strcmp(sfs.f_fstypename, "apfs") == 0) magic = 0x41504653ull;
    else if (strcmp(sfs.f_fstypename, "hfs") == 0) magic = 0x4846532Bull;
    else if (strcmp(sfs.f_fstypename, "nfs") == 0) magic = 0x6969ull;
    *out_magic = magic;
    *out_bsize = (uint64_t)sfs.f_bsize;
    *out_flags = (uint64_t)sfs.f_flags;
#else
    *out_magic = (uint64_t)(uint32_t)sfs.f_type;
    *out_bsize = (uint64_t)sfs.f_bsize;
    *out_flags = (uint64_t)sfs.f_flags;
#endif
    *out_dev = (uint64_t)st.st_dev;
    return 0;
}

int32_t ir_vfs_clone_or_link(const char *src, const char *dst, int32_t prefer_reflink) {
    if (prefer_reflink != 0) {
#ifdef __APPLE__
        if (clonefile(src, dst, 0) == 0) return 1;
        if (errno == EEXIST) return -17;
#else
        int sfd = open(src, O_RDONLY | O_CLOEXEC);
        if (sfd >= 0) {
            int dfd = open(dst, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
            if (dfd >= 0) {
                int rc = ioctl(dfd, FICLONE, sfd);
                close(dfd);
                close(sfd);
                if (rc == 0) return 1;
                unlink(dst);
            } else {
                int e = errno;
                close(sfd);
                if (e == EEXIST) return -17;
            }
        }
#endif
    }
    if (link(src, dst) == 0) return 0;
    return -errno;
}

int32_t ir_vfs_chmod(const char *path, uint32_t mode) {
    if (chmod(path, (mode_t)mode) == 0) return 0;
    return -errno;
}

static int ir_mkdir_p_fast_posix(char *path) {
    size_t n = strlen(path);
    while (n > 1 && path[n - 1] == '/') {
        path[--n] = '\0';
    }
    if (mkdir(path, 0755) == 0 || errno == EEXIST) return 0;
    if (errno != ENOENT) return -errno;
    char *slash = strrchr(path, '/');
    if (!slash || slash == path) return -ENOENT;
    *slash = '\0';
    int rc = ir_mkdir_p_fast_posix(path);
    *slash = '/';
    if (rc != 0) return rc;
    if (mkdir(path, 0755) == 0 || errno == EEXIST) return 0;
    return -errno;
}

int32_t ir_vfs_mkdir_p_s(const uint8_t *p, size_t len) {
    char buf[4096];
    int rc = ir_copy_cpath(p, len, buf);
    if (rc != 0) return rc;
    return ir_mkdir_p_fast_posix(buf);
}

#ifdef __APPLE__
int32_t ir_vfs_sha256_audited(const uint8_t *data, size_t len, uint8_t *out32, size_t out_len) {
    if (out_len < 32) return -1;
    CC_SHA256(data, (CC_LONG)len, out32);
    return 0;
}
#else
typedef unsigned char *(*sha256_fn_t)(const unsigned char *, size_t, unsigned char *);
typedef int (*evp_digest_fn_t)(const void *, size_t, unsigned char *, unsigned int *, const void *, void *);
typedef const void *(*evp_sha256_fn_t)(void);

static pthread_once_t g_sha_once = PTHREAD_ONCE_INIT;
static sha256_fn_t g_sha256 = NULL;
static evp_digest_fn_t g_evp_digest = NULL;
static evp_sha256_fn_t g_evp_sha256 = NULL;

static void ir_load_libcrypto(void) {
    const char *names[3] = { "libcrypto.so.3", "libcrypto.so.1.1", "libcrypto.so" };
    for (int i = 0; i < 3; i++) {
        void *h = dlopen(names[i], RTLD_LAZY | RTLD_LOCAL);
        if (!h) continue;
        void *s = dlsym(h, "SHA256");
        if (s) {
            g_sha256 = (sha256_fn_t)s;
            return;
        }
        void *ed = dlsym(h, "EVP_Digest");
        void *es = dlsym(h, "EVP_sha256");
        if (ed && es) {
            g_evp_digest = (evp_digest_fn_t)ed;
            g_evp_sha256 = (evp_sha256_fn_t)es;
            return;
        }
    }
}

int32_t ir_vfs_sha256_audited(const uint8_t *data, size_t len, uint8_t *out32, size_t out_len) {
    if (out_len < 32) return -1;
    pthread_once(&g_sha_once, ir_load_libcrypto);
    if (g_sha256) {
        g_sha256(data, len, out32);
        return 0;
    }
    if (g_evp_digest && g_evp_sha256) {
        unsigned int outlen = 32;
        if (g_evp_digest(data, len, out32, &outlen, g_evp_sha256(), NULL) == 1 && outlen == 32) {
            return 0;
        }
    }
    return -1;
}
#endif
#endif

#ifndef _WIN32
#include <stdio.h>
#include <stdlib.h>
#ifdef __linux__
#include <gnu/libc-version.h>
#endif

// Returns 1 if argv[0] basename equals "irx" so `irx <pkg>` routes to tool runner.
int32_t ir_vfs_invoked_as_irx(void) {
#ifdef __linux__
    FILE *f = fopen("/proc/self/cmdline", "rb");
    if (!f) return 0;
    char buf[512];
    size_t n = fread(buf, 1, sizeof(buf) - 1, f);
    fclose(f);
    buf[n] = '\0';
    const char *base = strrchr(buf, '/');
    base = base ? (base + 1) : buf;
    return strcmp(base, "irx") == 0 ? 1 : 0;
#else
    return 0;
#endif
}

// Probes host glibc version and x86-64 ISA level (1=base, 2=v2, 3=v3/AVX2, 4=v4/AVX-512).
int32_t ir_vfs_host_abi_info(uint32_t *out_glibc_maj, uint32_t *out_glibc_min, uint32_t *out_x86_level) {
    uint32_t maj = 0, min = 0, lvl = 1;
#ifdef __linux__
    const char *gv = gnu_get_libc_version();
    if (gv) {
        if (sscanf(gv, "%u.%u", &maj, &min) < 1) {
            maj = 0; min = 0;
        }
    }
#endif
#if defined(__x86_64__) || defined(_M_X64)
    lvl = 2;
#if defined(__GNUC__) || defined(__clang__)
    __builtin_cpu_init();
    if (__builtin_cpu_supports("avx2") && __builtin_cpu_supports("fma") && __builtin_cpu_supports("bmi2")) {
        lvl = 3;
    }
    if (__builtin_cpu_supports("avx512f") && __builtin_cpu_supports("avx512bw")) {
        lvl = 4;
    }
#endif
#endif
    *out_glibc_maj = maj;
    *out_glibc_min = min;
    *out_x86_level = lvl;
    return 0;
}

typedef size_t (*zstd_compress_t)(void *, size_t, const void *, size_t, int);
typedef size_t (*zstd_bound_t)(size_t);
typedef unsigned (*zstd_is_err_t)(size_t);
static pthread_once_t g_zstd_once = PTHREAD_ONCE_INIT;
static zstd_compress_t g_zstd_compress = NULL;
static zstd_bound_t g_zstd_bound = NULL;
static zstd_is_err_t g_zstd_is_err = NULL;

static void ir_load_zstd(void) {
    const char *names[2] = { "libzstd.so.1", "libzstd.so" };
    for (int i = 0; i < 2; i++) {
        void *h = dlopen(names[i], RTLD_LAZY | RTLD_LOCAL);
        if (!h) continue;
        zstd_compress_t c = (zstd_compress_t)dlsym(h, "ZSTD_compress");
        zstd_bound_t b = (zstd_bound_t)dlsym(h, "ZSTD_compressBound");
        zstd_is_err_t e = (zstd_is_err_t)dlsym(h, "ZSTD_isError");
        if (c && b && e) {
            g_zstd_compress = c;
            g_zstd_bound = b;
            g_zstd_is_err = e;
            return;
        }
    }
}

// Fast lazy dlopen libzstd level-1 compression for deterministic OCI layers (zero DT_NEEDED).
int32_t ir_vfs_zstd_compress_fast(
    const uint8_t *src,
    size_t src_len,
    uint8_t *dst,
    size_t dst_cap,
    int32_t level,
    size_t *out_written
) {
    pthread_once(&g_zstd_once, ir_load_zstd);
    if (!g_zstd_compress || !g_zstd_is_err) return -1;
    size_t n = g_zstd_compress(dst, dst_cap, src, src_len, level > 0 ? level : 1);
    if (g_zstd_is_err(n)) return -2;
    *out_written = n;
    return 0;
}
#else
int32_t ir_vfs_invoked_as_irx(void) { return 0; }
int32_t ir_vfs_host_abi_info(uint32_t *out_glibc_maj, uint32_t *out_glibc_min, uint32_t *out_x86_level) {
    *out_glibc_maj = 0; *out_glibc_min = 0; *out_x86_level = 2; return 0;
}
int32_t ir_vfs_zstd_compress_fast(const uint8_t *src, size_t src_len, uint8_t *dst, size_t dst_cap, int32_t level, size_t *out_written) {
    (void)src; (void)src_len; (void)dst; (void)dst_cap; (void)level; (void)out_written; return -1;
}
#endif

// Zero-Arena [u8] slice entrypoints (eliminates per-call guard-page mprotect/madvise).
int32_t ir_vfs_probe_fs_s(
    const uint8_t *path,
    size_t path_len,
    uint64_t *out_magic,
    uint64_t *out_dev,
    uint64_t *out_bsize,
    uint64_t *out_flags
) {
    char buf[4096];
    int rc = ir_copy_cpath(path, path_len, buf);
    if (rc != 0) return rc;
    return ir_vfs_probe_fs(buf, out_magic, out_dev, out_bsize, out_flags);
}

int32_t ir_vfs_clone_or_link_s(
    const uint8_t *src,
    size_t src_len,
    const uint8_t *dst,
    size_t dst_len,
    int32_t prefer_reflink
) {
    char sbuf[4096];
    char dbuf[4096];
    int rc1 = ir_copy_cpath(src, src_len, sbuf);
    if (rc1 != 0) return rc1;
    int rc2 = ir_copy_cpath(dst, dst_len, dbuf);
    if (rc2 != 0) return rc2;
    return ir_vfs_clone_or_link(sbuf, dbuf, prefer_reflink);
}

int32_t ir_vfs_chmod_s(const uint8_t *path, size_t path_len, uint32_t mode) {
    char buf[4096];
    int rc = ir_copy_cpath(path, path_len, buf);
    if (rc != 0) return rc;
    return ir_vfs_chmod(buf, mode);
}

// Batch mkdir -p over `count` NUL-terminated UTF-8 directory paths in `packed`.
int32_t ir_vfs_batch_mkdirs(const uint8_t *packed, size_t packed_len, uint32_t count) {
    size_t pos = 0;
    for (uint32_t i = 0; i < count; i++) {
        if (pos >= packed_len) return -22;
        const uint8_t *nul = (const uint8_t *)memchr(packed + pos, '\0', packed_len - pos);
        if (!nul) return -22;
        size_t slen = (size_t)(nul - (packed + pos));
        int32_t rc = ir_vfs_mkdir_p_s(packed + pos, slen);
        if (rc != 0) return rc;
        pos += slen + 1;
    }
    return 0;
}

// Batch hardlink/reflink over `count` (src\0dst\0) pairs in `packed`.
// Writes 0 on success or negated errno (clamped to 1..255) into `out_status[i]`.
// Returns total number of non-zero items (0 == 100% linked in one FFI crossing).
int32_t ir_vfs_batch_link(
    const uint8_t *packed,
    size_t packed_len,
    uint32_t count,
    int32_t prefer_reflink,
    uint8_t *out_status,
    size_t out_len
) {
    if (out_len < (size_t)count) return -22;
    size_t pos = 0;
    int32_t failures = 0;
    for (uint32_t i = 0; i < count; i++) {
        if (pos >= packed_len) return -22;
        const uint8_t *s_nul = (const uint8_t *)memchr(packed + pos, '\0', packed_len - pos);
        if (!s_nul) return -22;
        const char *src = (const char *)(packed + pos);
        size_t slen = (size_t)(s_nul - (packed + pos));
        pos += slen + 1;

        if (pos >= packed_len) return -22;
        const uint8_t *d_nul = (const uint8_t *)memchr(packed + pos, '\0', packed_len - pos);
        if (!d_nul) return -22;
        const char *dst = (const char *)(packed + pos);
        size_t dlen = (size_t)(d_nul - (packed + pos));
        pos += dlen + 1;

        if (slen == 0 || dlen == 0) {
            out_status[i] = 22;
            failures++;
            continue;
        }
        int32_t rc = ir_vfs_clone_or_link(src, dst, prefer_reflink);
        if (rc == 0 || rc == 1) {
            out_status[i] = 0;
        } else {
            int32_t e = -rc;
            if (e <= 0 || e > 254) e = 255;
            out_status[i] = (uint8_t)e;
            failures++;
        }
    }
    return failures;
}

#ifndef _WIN32
static int ir_symlinkat_replace(const char *target, int dfd, const char *linkpath) {
    if (symlinkat(target, dfd, linkpath) == 0) return 0;
    if (errno == EEXIST) {
        (void)unlinkat(dfd, linkpath, 0);
        if (symlinkat(target, dfd, linkpath) == 0) return 0;
    }
    return -errno;
}

static int ir_writeat_file(int dfd, const char *relpath, const uint8_t *data, size_t len) {
    int fd = openat(dfd, relpath, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0) return -errno;
    size_t off = 0;
    while (off < len) {
        ssize_t w = write(fd, data + off, len - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            int e = errno;
            close(fd);
            return -e;
        }
        off += (size_t)w;
    }
    close(fd);
    return 0;
}
#endif

// Single-shot PEP 405 venv scaffold using dfd-relative mkdirat/symlinkat/openat (~16 syscalls, 0 temp renames).
int32_t ir_vfs_scaffold_venv_s(
    const uint8_t *venv_dir,
    size_t venv_len,
    const uint8_t *real_exe,
    size_t real_exe_len,
    const uint8_t *py_dir_name,
    size_t py_dir_len,
    const uint8_t *cfg_bytes,
    size_t cfg_len
) {
#ifdef _WIN32
    (void)venv_dir; (void)venv_len; (void)real_exe; (void)real_exe_len;
    (void)py_dir_name; (void)py_dir_len; (void)cfg_bytes; (void)cfg_len;
    return -38;
#else
    char vbuf[4096];
    char ebuf[4096];
    char pbuf[128];
    if (ir_copy_cpath(venv_dir, venv_len, vbuf) != 0) return -22;
    if (ir_copy_cpath(real_exe, real_exe_len, ebuf) != 0) return -22;
    if (py_dir_len == 0 || py_dir_len >= sizeof(pbuf) || memchr(py_dir_name, '\0', py_dir_len) != NULL) return -22;
    memcpy(pbuf, py_dir_name, py_dir_len);
    pbuf[py_dir_len] = '\0';

    int mrc = ir_mkdir_p_fast_posix(vbuf);
    if (mrc != 0) return mrc;

    int dfd = open(vbuf, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (dfd < 0) return -errno;

    char lib_py[192];
    char sp_rel[224];
    char bin_pyxy[192];
    snprintf(lib_py, sizeof(lib_py), "lib/%s", pbuf);
    snprintf(sp_rel, sizeof(sp_rel), "lib/%s/site-packages", pbuf);
    snprintf(bin_pyxy, sizeof(bin_pyxy), "bin/%s", pbuf);

    const char *dirs[7] = { "bin", "lib", lib_py, sp_rel, ".ir", ".ir/generations", ".ir-trash" };
    for (int i = 0; i < 7; i++) {
        if (mkdirat(dfd, dirs[i], 0755) != 0 && errno != EEXIST) {
            int e = errno;
            close(dfd);
            return -e;
        }
    }

    int rc = ir_symlinkat_replace(ebuf, dfd, "bin/python");
    if (rc == 0) rc = ir_symlinkat_replace("python", dfd, "bin/python3");
    if (rc == 0) rc = ir_symlinkat_replace("python", dfd, bin_pyxy);
    if (rc == 0) rc = ir_writeat_file(dfd, "pyvenv.cfg", cfg_bytes, cfg_len);

    if (rc == 0) {
        char abs_venv[4096];
        const char *av = realpath(vbuf, abs_venv);
        if (!av) av = vbuf;
        char act_buf[4608];
        int alen = snprintf(
            act_buf,
            sizeof(act_buf),
            "export VIRTUAL_ENV=\"%s\"\nexport PATH=\"$VIRTUAL_ENV/bin:$PATH\"\nunset PYTHONHOME\n",
            av
        );
        if (alen > 0 && (size_t)alen < sizeof(act_buf)) {
            rc = ir_writeat_file(dfd, "bin/activate", (const uint8_t *)act_buf, (size_t)alen);
        } else {
            rc = -36;
        }
    }

    close(dfd);
    return rc;
#endif
}

// Reads an entire regular file into `dst` (up to `dst_cap` bytes) with zero mmap/munmap TLB flushes.
// Returns 0 on success (`*out_len` set), -27 (EFBIG) if file > `dst_cap`, or negative errno.
int32_t ir_vfs_read_file_s(
    const uint8_t *path,
    size_t path_len,
    uint8_t *dst,
    size_t dst_cap,
    uint64_t *out_len
) {
    char buf[4096];
    int rc = ir_copy_cpath(path, path_len, buf);
    if (rc != 0) return rc;
#ifdef _WIN32
    HANDLE h = CreateFileA(buf, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) return -(int32_t)GetLastError();
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz)) { CloseHandle(h); return -5; }
    if ((uint64_t)sz.QuadPart > (uint64_t)dst_cap) { CloseHandle(h); return -27; }
    size_t need = (size_t)sz.QuadPart;
    size_t off = 0;
    while (off < need) {
        DWORD chunk = (DWORD)((need - off) > 0x40000000u ? 0x40000000u : (need - off));
        DWORD got = 0;
        if (!ReadFile(h, dst + off, chunk, &got, NULL)) { CloseHandle(h); return -5; }
        if (got == 0) break;
        off += (size_t)got;
    }
    CloseHandle(h);
    *out_len = (uint64_t)off;
    return 0;
#else
    int fd = open(buf, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return -errno;
    size_t total = 0;
    while (total < dst_cap) {
        ssize_t n = read(fd, dst + total, dst_cap - total);
        if (n < 0) {
            if (errno == EINTR) continue;
            int e = errno;
            close(fd);
            return -e;
        }
        if (n == 0) {
            close(fd);
            *out_len = (uint64_t)total;
            return 0;
        }
        total += (size_t)n;
    }
    uint8_t extra = 0;
    ssize_t n2;
    do {
        n2 = read(fd, &extra, 1);
    } while (n2 < 0 && errno == EINTR);
    close(fd);
    if (n2 > 0) return -27;
    if (n2 < 0) return -errno;
    *out_len = (uint64_t)total;
    return 0;
#endif
}

#ifndef _WIN32
static int ir_mkdirat_p_fast(int dfd, char *rel) {
    size_t n = strlen(rel);
    while (n > 0 && rel[n - 1] == '/') {
        rel[--n] = '\0';
    }
    if (n == 0) return 0;
    if (mkdirat(dfd, rel, 0755) == 0 || errno == EEXIST) return 0;
    if (errno != ENOENT) return -errno;
    char *slash = strrchr(rel, '/');
    if (!slash || slash == rel) return -ENOENT;
    *slash = '\0';
    int rc = ir_mkdirat_p_fast(dfd, rel);
    *slash = '/';
    if (rc != 0) return rc;
    if (mkdirat(dfd, rel, 0755) == 0 || errno == EEXIST) return 0;
    return -errno;
}

static int ir_clone_or_linkat(int cas_dfd, const char *rel_src, int sp_dfd, const char *rel_dst, int32_t prefer_reflink) {
    if (prefer_reflink != 0) {
#ifndef __APPLE__
        int sfd = openat(cas_dfd, rel_src, O_RDONLY | O_CLOEXEC);
        if (sfd >= 0) {
            int dfd = openat(sp_dfd, rel_dst, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
            if (dfd >= 0) {
                int rc = ioctl(dfd, FICLONE, sfd);
                close(dfd);
                close(sfd);
                if (rc == 0) return 1;
                unlinkat(sp_dfd, rel_dst, 0);
            } else {
                int e = errno;
                close(sfd);
                if (e == EEXIST) return -17;
            }
        }
#endif
    }
    if (linkat(cas_dfd, rel_src, sp_dfd, rel_dst, 0) == 0) return 0;
    return -errno;
}

typedef struct {
    int cas_dfd;
    int sp_dfd;
    int32_t prefer_reflink;
    const char *base;
    const uint32_t *src_offs;
    const uint32_t *dst_offs;
    uint8_t *out_status;
    uint32_t lo;
    uint32_t hi;
    int32_t failures;
} ir_link_worker_t;

static void *ir_link_worker_run(void *arg) {
    ir_link_worker_t *w = (ir_link_worker_t *)arg;
    int32_t fails = 0;
    for (uint32_t i = w->lo; i < w->hi; i++) {
        const char *rsrc = w->base + w->src_offs[i];
        const char *rdst = w->base + w->dst_offs[i];
        if (rsrc[0] == '\0' || rdst[0] == '\0') {
            w->out_status[i] = 22;
            fails++;
            continue;
        }
        int rc = ir_clone_or_linkat(w->cas_dfd, rsrc, w->sp_dfd, rdst, w->prefer_reflink);
        if (rc == 0 || rc == 1) {
            w->out_status[i] = 0;
        } else {
            int e = -rc;
            if (e <= 0 || e > 254) e = 255;
            w->out_status[i] = (uint8_t)e;
            fails++;
        }
    }
    w->failures = fails;
    return NULL;
}
#endif

// Single-crossing dfd-relative batch mkdirat + linkat engine.
// Opens `cas_root` and `sp_dir` ONCE, creates `dir_count` relative subdirs under `sp_dfd`,
// and links `pair_count` `(rel_src\0rel_dst\0)` pairs via `linkat(cas_dfd, ..., sp_dfd, ...)`.
int32_t ir_vfs_batch_deploy_at(
    const uint8_t *cas_root,
    size_t cas_len,
    const uint8_t *sp_dir,
    size_t sp_len,
    const uint8_t *rel_dirs,
    size_t dirs_len,
    uint32_t dir_count,
    const uint8_t *rel_pairs,
    size_t pairs_len,
    uint32_t pair_count,
    int32_t prefer_reflink,
    uint8_t *out_status,
    size_t out_len
) {
#ifdef _WIN32
    (void)cas_root; (void)cas_len; (void)sp_dir; (void)sp_len;
    (void)rel_dirs; (void)dirs_len; (void)dir_count;
    (void)rel_pairs; (void)pairs_len; (void)pair_count;
    (void)prefer_reflink; (void)out_status; (void)out_len;
    return -38;
#else
    if (out_len < (size_t)pair_count) return -22;
    char cbuf[4096];
    char sbuf[4096];
    if (ir_copy_cpath(cas_root, cas_len, cbuf) != 0) return -22;
    if (ir_copy_cpath(sp_dir, sp_len, sbuf) != 0) return -22;

    int cas_dfd = open(cbuf, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (cas_dfd < 0) return -errno;
    int sp_dfd = open(sbuf, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (sp_dfd < 0) {
        int e = errno;
        close(cas_dfd);
        return -e;
    }

    size_t dpos = 0;
    char rel_buf[4096];
    for (uint32_t i = 0; i < dir_count; i++) {
        if (dpos >= dirs_len) { close(sp_dfd); close(cas_dfd); return -22; }
        const uint8_t *nul = (const uint8_t *)memchr(rel_dirs + dpos, '\0', dirs_len - dpos);
        if (!nul) { close(sp_dfd); close(cas_dfd); return -22; }
        size_t len = (size_t)(nul - (rel_dirs + dpos));
        if (len > 0 && len < sizeof(rel_buf)) {
            memcpy(rel_buf, rel_dirs + dpos, len);
            rel_buf[len] = '\0';
            int mrc = ir_mkdirat_p_fast(sp_dfd, rel_buf);
            if (mrc != 0) {
                close(sp_dfd);
                close(cas_dfd);
                return mrc;
            }
        }
        dpos += len + 1;
    }

    size_t ppos = 0;
    if (pair_count >= 512 && pairs_len < 0x7fffffffULL) {
        uint32_t stack_src[4096];
        uint32_t stack_dst[4096];
        uint32_t *src_offs = stack_src;
        uint32_t *dst_offs = stack_dst;
        uint32_t *heap_offs = NULL;
        if (pair_count > 4096) {
            heap_offs = (uint32_t *)malloc((size_t)pair_count * 2 * sizeof(uint32_t));
            if (heap_offs) {
                src_offs = heap_offs;
                dst_offs = heap_offs + pair_count;
            }
        }
        if (pair_count <= 4096 || heap_offs != NULL) {
            for (uint32_t i = 0; i < pair_count; i++) {
                if (ppos >= pairs_len) { free(heap_offs); close(sp_dfd); close(cas_dfd); return -22; }
                const uint8_t *s_nul = (const uint8_t *)memchr(rel_pairs + ppos, '\0', pairs_len - ppos);
                if (!s_nul) { free(heap_offs); close(sp_dfd); close(cas_dfd); return -22; }
                src_offs[i] = (uint32_t)ppos;
                ppos += (size_t)(s_nul - (rel_pairs + ppos)) + 1;

                if (ppos >= pairs_len) { free(heap_offs); close(sp_dfd); close(cas_dfd); return -22; }
                const uint8_t *d_nul = (const uint8_t *)memchr(rel_pairs + ppos, '\0', pairs_len - ppos);
                if (!d_nul) { free(heap_offs); close(sp_dfd); close(cas_dfd); return -22; }
                dst_offs[i] = (uint32_t)ppos;
                ppos += (size_t)(d_nul - (rel_pairs + ppos)) + 1;
            }

            ir_link_worker_t workers[8];
            pthread_t tids[8];
            int spawned[8] = {0, 0, 0, 0, 0, 0, 0, 0};
            uint32_t chunk = (pair_count + 7u) / 8u;
            for (int t = 0; t < 8; t++) {
                uint32_t lo = (uint32_t)t * chunk;
                uint32_t hi = lo + chunk;
                if (lo > pair_count) lo = pair_count;
                if (hi > pair_count) hi = pair_count;
                workers[t].cas_dfd = cas_dfd;
                workers[t].sp_dfd = sp_dfd;
                workers[t].prefer_reflink = prefer_reflink;
                workers[t].base = (const char *)rel_pairs;
                workers[t].src_offs = src_offs;
                workers[t].dst_offs = dst_offs;
                workers[t].out_status = out_status;
                workers[t].lo = lo;
                workers[t].hi = hi;
                workers[t].failures = 0;
                if (t > 0 && lo < hi) {
                    if (pthread_create(&tids[t], NULL, ir_link_worker_run, &workers[t]) == 0) {
                        spawned[t] = 1;
                    } else {
                        ir_link_worker_run(&workers[t]);
                    }
                }
            }
            ir_link_worker_run(&workers[0]);
            int32_t total_failures = workers[0].failures;
            for (int t = 1; t < 8; t++) {
                if (spawned[t]) {
                    pthread_join(tids[t], NULL);
                }
                total_failures += workers[t].failures;
            }
            free(heap_offs);
            close(sp_dfd);
            close(cas_dfd);
            return total_failures;
        }
        ppos = 0;
    }

    int32_t failures = 0;
    for (uint32_t i = 0; i < pair_count; i++) {
        if (ppos >= pairs_len) { close(sp_dfd); close(cas_dfd); return -22; }
        const uint8_t *s_nul = (const uint8_t *)memchr(rel_pairs + ppos, '\0', pairs_len - ppos);
        if (!s_nul) { close(sp_dfd); close(cas_dfd); return -22; }
        const char *rsrc = (const char *)(rel_pairs + ppos);
        size_t slen = (size_t)(s_nul - (rel_pairs + ppos));
        ppos += slen + 1;

        if (ppos >= pairs_len) { close(sp_dfd); close(cas_dfd); return -22; }
        const uint8_t *d_nul = (const uint8_t *)memchr(rel_pairs + ppos, '\0', pairs_len - ppos);
        if (!d_nul) { close(sp_dfd); close(cas_dfd); return -22; }
        const char *rdst = (const char *)(rel_pairs + ppos);
        size_t dlen = (size_t)(d_nul - (rel_pairs + ppos));
        ppos += dlen + 1;

        if (slen == 0 || dlen == 0) {
            out_status[i] = 22;
            failures++;
            continue;
        }
        int rc = ir_clone_or_linkat(cas_dfd, rsrc, sp_dfd, rdst, prefer_reflink);
        if (rc == 0 || rc == 1) {
            out_status[i] = 0;
        } else {
            int e = -rc;
            if (e <= 0 || e > 254) e = 255;
            out_status[i] = (uint8_t)e;
            failures++;
        }
    }

    close(sp_dfd);
    close(cas_dfd);
    return failures;
#endif
}

