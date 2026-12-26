// Lazy dlopen libcurl / WinHTTP HTTP client with fixed-arity variadic trampolines
// (Apple Silicon arm64 ABI safe) and single-pass streaming audited SHA-256 via libcrypto.
// Zero DT_NEEDED bloat: offline invocations never call dlopen().
#define _GNU_SOURCE
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
int32_t ir_net_is_loaded(void) { return 0; }
int32_t ir_net_http_fetch_to_file(
    const char *method,
    const char *url,
    const char *headers_nl,
    const uint8_t *post_body,
    size_t post_len,
    const char *range_str,
    uint32_t timeout_ms,
    const char *dst_file_path,
    uint8_t *out_sha256_32,
    size_t out_sha_cap,
    uint8_t *out_hdr_buf,
    size_t out_hdr_cap,
    size_t *out_hdr_len,
    int64_t *out_http_status
) {
    (void)method; (void)url; (void)headers_nl; (void)post_body; (void)post_len;
    (void)range_str; (void)timeout_ms; (void)dst_file_path; (void)out_sha256_32;
    (void)out_sha_cap; (void)out_hdr_buf; (void)out_hdr_cap; (void)out_hdr_len;
    (void)out_http_status;
    return -38;
}
#else

#include <dlfcn.h>
#include <pthread.h>

// Opaque libcurl handles and exact ABI option constants (no curl.h required).
typedef void CURL;
struct curl_slist {
    char *data;
    struct curl_slist *next;
};

#define IR_CURLOPT_WRITEDATA 10001
#define IR_CURLOPT_URL 10002
#define IR_CURLOPT_RANGE 10007
#define IR_CURLOPT_POSTFIELDS 10015
#define IR_CURLOPT_HTTPHEADER 10023
#define IR_CURLOPT_HEADERDATA 10029
#define IR_CURLOPT_CUSTOMREQUEST 10036
#define IR_CURLOPT_ACCEPT_ENCODING 10102
#define IR_CURLOPT_FAILONERROR 45
#define IR_CURLOPT_FOLLOWLOCATION 52
#define IR_CURLOPT_SSL_VERIFYPEER 64
#define IR_CURLOPT_MAXREDIRS 68
#define IR_CURLOPT_SSL_VERIFYHOST 81
#define IR_CURLOPT_NOSIGNAL 99
#define IR_CURLOPT_TIMEOUT_MS 155
#define IR_CURLOPT_CONNECTTIMEOUT_MS 156
#define IR_CURLOPT_WRITEFUNCTION 20011
#define IR_CURLOPT_HEADERFUNCTION 20079
#define IR_CURLOPT_POSTFIELDSIZE_LARGE 30120
#define IR_CURLINFO_RESPONSE_CODE 0x200002

typedef CURL *(*curl_easy_init_t)(void);
typedef int (*curl_easy_setopt_t)(CURL *, int, ...);
typedef int (*curl_easy_perform_t)(CURL *);
typedef int (*curl_easy_getinfo_t)(CURL *, int, ...);
typedef void (*curl_easy_cleanup_t)(CURL *);
typedef struct curl_slist *(*curl_slist_append_t)(struct curl_slist *, const char *);
typedef void (*curl_slist_free_all_t)(struct curl_slist *);

typedef void *(*evp_ctx_new_t)(void);
typedef void (*evp_ctx_free_t)(void *);
typedef const void *(*evp_sha256_t)(void);
typedef int (*evp_init_t)(void *, const void *, void *);
typedef int (*evp_update_t)(void *, const void *, size_t);
typedef int (*evp_final_t)(void *, unsigned char *, unsigned int *);

static pthread_once_t g_curl_once = PTHREAD_ONCE_INIT;
static int g_curl_loaded = 0;
static curl_easy_init_t g_easy_init = NULL;
static curl_easy_setopt_t g_easy_setopt = NULL;
static curl_easy_perform_t g_easy_perform = NULL;
static curl_easy_getinfo_t g_easy_getinfo = NULL;
static curl_easy_cleanup_t g_easy_cleanup = NULL;
static curl_slist_append_t g_slist_append = NULL;
static curl_slist_free_all_t g_slist_free = NULL;

static pthread_once_t g_evp_once = PTHREAD_ONCE_INIT;
static evp_ctx_new_t g_evp_new = NULL;
static evp_ctx_free_t g_evp_free = NULL;
static evp_sha256_t g_evp_sha256 = NULL;
static evp_init_t g_evp_init = NULL;
static evp_update_t g_evp_update = NULL;
static evp_final_t g_evp_final = NULL;

static void ir_load_curl(void) {
#ifdef __APPLE__
    const char *names[2] = { "libcurl.4.dylib", "libcurl.dylib" };
    int n = 2;
#else
    const char *names[3] = { "libcurl.so.4", "libcurl-gnutls.so.4", "libcurl.so" };
    int n = 3;
#endif
    for (int i = 0; i < n; i++) {
        void *h = dlopen(names[i], RTLD_LAZY | RTLD_LOCAL);
        if (!h) continue;
        curl_easy_init_t ei = (curl_easy_init_t)dlsym(h, "curl_easy_init");
        curl_easy_setopt_t es = (curl_easy_setopt_t)dlsym(h, "curl_easy_setopt");
        curl_easy_perform_t ep = (curl_easy_perform_t)dlsym(h, "curl_easy_perform");
        curl_easy_getinfo_t eg = (curl_easy_getinfo_t)dlsym(h, "curl_easy_getinfo");
        curl_easy_cleanup_t ec = (curl_easy_cleanup_t)dlsym(h, "curl_easy_cleanup");
        curl_slist_append_t sa = (curl_slist_append_t)dlsym(h, "curl_slist_append");
        curl_slist_free_all_t sf = (curl_slist_free_all_t)dlsym(h, "curl_slist_free_all");
        if (ei && es && ep && eg && ec && sa && sf) {
            g_easy_init = ei;
            g_easy_setopt = es;
            g_easy_perform = ep;
            g_easy_getinfo = eg;
            g_easy_cleanup = ec;
            g_slist_append = sa;
            g_slist_free = sf;
            g_curl_loaded = 1;
            return;
        }
    }
}

static void ir_load_evp(void) {
    const char *names[3] = { "libcrypto.so.3", "libcrypto.so.1.1", "libcrypto.so" };
    for (int i = 0; i < 3; i++) {
        void *h = dlopen(names[i], RTLD_LAZY | RTLD_LOCAL);
        if (!h) continue;
        evp_ctx_new_t en = (evp_ctx_new_t)dlsym(h, "EVP_MD_CTX_new");
        evp_ctx_free_t ef = (evp_ctx_free_t)dlsym(h, "EVP_MD_CTX_free");
        evp_sha256_t es = (evp_sha256_t)dlsym(h, "EVP_sha256");
        evp_init_t ei = (evp_init_t)dlsym(h, "EVP_DigestInit_ex");
        evp_update_t eu = (evp_update_t)dlsym(h, "EVP_DigestUpdate");
        evp_final_t efin = (evp_final_t)dlsym(h, "EVP_DigestFinal_ex");
        if (en && ef && es && ei && eu && efin) {
            g_evp_new = en;
            g_evp_free = ef;
            g_evp_sha256 = es;
            g_evp_init = ei;
            g_evp_update = eu;
            g_evp_final = efin;
            return;
        }
    }
}

// Fixed-arity C variadic trampolines for safe arm64 & x86_64 calls.
static int ir_curl_setopt_long(CURL *c, int opt, long val) {
    return g_easy_setopt(c, opt, val);
}
static int ir_curl_setopt_off(CURL *c, int opt, int64_t val) {
    return g_easy_setopt(c, opt, val);
}
static int ir_curl_setopt_ptr(CURL *c, int opt, const void *ptr) {
    return g_easy_setopt(c, opt, ptr);
}
static int ir_curl_setopt_fn(CURL *c, int opt, size_t (*fn)(const void *, size_t, size_t, void *)) {
    return g_easy_setopt(c, opt, fn);
}

struct ir_stream_ctx {
    FILE *fp;
    void *md_ctx;
    int io_err;
    int hash_err;
};

static size_t ir_write_cb(const void *ptr, size_t size, size_t nmemb, void *userdata) {
    struct ir_stream_ctx *ctx = (struct ir_stream_ctx *)userdata;
    size_t n = size * nmemb;
    if (n == 0) return 0;
    if (ctx->md_ctx) {
        if (g_evp_update(ctx->md_ctx, ptr, n) != 1) {
            ctx->hash_err = 1;
            return 0;
        }
    }
    if (ctx->fp) {
        if (fwrite(ptr, 1, n, ctx->fp) != n) {
            ctx->io_err = 1;
            return 0;
        }
    }
    return n;
}

struct ir_hdr_ctx {
    uint8_t *buf;
    size_t cap;
    size_t len;
};

static size_t ir_header_cb(const void *ptr, size_t size, size_t nmemb, void *userdata) {
    struct ir_hdr_ctx *ctx = (struct ir_hdr_ctx *)userdata;
    size_t n = size * nmemb;
    if (ctx->buf && ctx->len + n <= ctx->cap) {
        memcpy(ctx->buf + ctx->len, ptr, n);
        ctx->len += n;
    }
    return n;
}

int32_t ir_net_is_loaded(void) {
    return g_curl_loaded ? 1 : 0;
}

int32_t ir_net_http_fetch_to_file(
    const char *method,
    const char *url,
    const char *headers_nl,
    const uint8_t *post_body,
    size_t post_len,
    const char *range_str,
    uint32_t timeout_ms,
    const char *dst_file_path,
    uint8_t *out_sha256_32,
    size_t out_sha_cap,
    uint8_t *out_hdr_buf,
    size_t out_hdr_cap,
    size_t *out_hdr_len,
    int64_t *out_http_status
) {
    pthread_once(&g_curl_once, ir_load_curl);
    if (!g_curl_loaded) return -1;
    pthread_once(&g_evp_once, ir_load_evp);

    *out_hdr_len = 0;
    *out_http_status = 0;

    CURL *c = g_easy_init();
    if (!c) return -2;

    FILE *fp = NULL;
    if (dst_file_path && dst_file_path[0] != '\0') {
        fp = fopen(dst_file_path, "wb");
        if (!fp) {
            g_easy_cleanup(c);
            return -3;
        }
    }

    void *md_ctx = NULL;
    if (out_sha256_32 && out_sha_cap >= 32) {
        if (!g_evp_new || !g_evp_sha256 || !g_evp_init) {
            if (fp) fclose(fp);
            g_easy_cleanup(c);
            return -4;
        }
        md_ctx = g_evp_new();
        if (!md_ctx || g_evp_init(md_ctx, g_evp_sha256(), NULL) != 1) {
            if (md_ctx) g_evp_free(md_ctx);
            if (fp) fclose(fp);
            g_easy_cleanup(c);
            return -4;
        }
    }

    struct ir_stream_ctx sctx = { fp, md_ctx, 0, 0 };
    struct ir_hdr_ctx hctx = { out_hdr_buf, out_hdr_cap, 0 };
    struct curl_slist *hdrs = NULL;

    ir_curl_setopt_ptr(c, IR_CURLOPT_URL, url);
    ir_curl_setopt_long(c, IR_CURLOPT_NOSIGNAL, 1L);
    ir_curl_setopt_long(c, IR_CURLOPT_FOLLOWLOCATION, 1L);
    ir_curl_setopt_long(c, IR_CURLOPT_MAXREDIRS, 8L);
    ir_curl_setopt_long(c, IR_CURLOPT_SSL_VERIFYPEER, 1L);
    ir_curl_setopt_long(c, IR_CURLOPT_SSL_VERIFYHOST, 2L);
    ir_curl_setopt_long(c, IR_CURLOPT_CONNECTTIMEOUT_MS, (long)(timeout_ms > 0 ? timeout_ms : 15000u));
    ir_curl_setopt_long(c, IR_CURLOPT_TIMEOUT_MS, (long)(timeout_ms > 0 ? timeout_ms : 30000u));
    ir_curl_setopt_fn(c, IR_CURLOPT_WRITEFUNCTION, ir_write_cb);
    ir_curl_setopt_ptr(c, IR_CURLOPT_WRITEDATA, &sctx);
    ir_curl_setopt_fn(c, IR_CURLOPT_HEADERFUNCTION, ir_header_cb);
    ir_curl_setopt_ptr(c, IR_CURLOPT_HEADERDATA, &hctx);

    if (method && method[0] != '\0' && strcmp(method, "GET") != 0) {
        ir_curl_setopt_ptr(c, IR_CURLOPT_CUSTOMREQUEST, method);
    }
    if (post_body && post_len > 0) {
        ir_curl_setopt_ptr(c, IR_CURLOPT_POSTFIELDS, post_body);
        ir_curl_setopt_off(c, IR_CURLOPT_POSTFIELDSIZE_LARGE, (int64_t)post_len);
    }
    if (range_str && range_str[0] != '\0') {
        ir_curl_setopt_ptr(c, IR_CURLOPT_RANGE, range_str);
    }
    if (headers_nl && headers_nl[0] != '\0') {
        char *copy = strdup(headers_nl);
        if (copy) {
            char *line = copy;
            while (line && *line) {
                char *nl = strchr(line, '\n');
                if (nl) *nl = '\0';
                if (*line) hdrs = g_slist_append(hdrs, line);
                line = nl ? (nl + 1) : NULL;
            }
            free(copy);
        }
        if (hdrs) ir_curl_setopt_ptr(c, IR_CURLOPT_HTTPHEADER, hdrs);
    }

    int rc = g_easy_perform(c);
    long code = 0;
    g_easy_getinfo(c, IR_CURLINFO_RESPONSE_CODE, &code);
    *out_http_status = (int64_t)code;
    *out_hdr_len = hctx.len;

    if (hdrs) g_slist_free(hdrs);
    g_easy_cleanup(c);
    if (fp) {
        fflush(fp);
        fclose(fp);
    }

    int32_t ret = 0;
    if (rc != 0 || sctx.io_err || sctx.hash_err) {
        ret = (rc != 0) ? -(100 + rc) : -5;
    } else if (md_ctx) {
        unsigned int olen = 32;
        if (g_evp_final(md_ctx, out_sha256_32, &olen) != 1 || olen != 32) {
            ret = -6;
        }
    }
    if (md_ctx) g_evp_free(md_ctx);
    return ret;
}

#endif
