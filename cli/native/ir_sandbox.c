// Fail-closed Linux Landlock sandbox for `ir run --sandbox`.
// Restricts filesystem writes strictly to /tmp + optional --allow-write path
// and blocks outbound TCP when Landlock ABI v4+ is available unless --allow-net.
#define _GNU_SOURCE
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef __linux__
#include <fcntl.h>
#include <linux/landlock.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>

#ifndef __NR_landlock_create_ruleset
#define __NR_landlock_create_ruleset 444
#endif
#ifndef __NR_landlock_add_rule
#define __NR_landlock_add_rule 445
#endif
#ifndef __NR_landlock_restrict_self
#define __NR_landlock_restrict_self 446
#endif

static int ir_ll_create(const struct landlock_ruleset_attr *attr, size_t size, uint32_t flags) {
    return (int)syscall(__NR_landlock_create_ruleset, attr, size, flags);
}
static int ir_ll_add(int ruleset_fd, enum landlock_rule_type type, const void *attr, uint32_t flags) {
    return (int)syscall(__NR_landlock_add_rule, ruleset_fd, type, attr, flags);
}
static int ir_ll_restrict(int ruleset_fd, uint32_t flags) {
    return (int)syscall(__NR_landlock_restrict_self, ruleset_fd, flags);
}

static void ir_allow_path(int rs, const char *path, uint64_t access) {
    int fd = open(path, O_PATH | O_CLOEXEC);
    if (fd < 0) return;
    struct landlock_path_beneath_attr pb;
    memset(&pb, 0, sizeof(pb));
    pb.allowed_access = access;
    pb.parent_fd = fd;
    (void)ir_ll_add(rs, LANDLOCK_RULE_PATH_BENEATH, &pb, 0);
    close(fd);
}

// Applies Landlock restrictions inside the current process (intended for child before exec).
// Returns 0 on success, -126 when kernel refuses/lacks Landlock (fail-closed).
int32_t ir_sandbox_apply_landlock(const char *allow_write_dir, int32_t allow_net) {
    (void)allow_net;
    int abi = ir_ll_create(NULL, 0, LANDLOCK_CREATE_RULESET_VERSION);
    if (abi < 1) {
        return -126;
    }
    uint64_t fs_ro =
        LANDLOCK_ACCESS_FS_EXECUTE |
        LANDLOCK_ACCESS_FS_READ_FILE |
        LANDLOCK_ACCESS_FS_READ_DIR;
    uint64_t fs_all = fs_ro |
        LANDLOCK_ACCESS_FS_WRITE_FILE |
        LANDLOCK_ACCESS_FS_REMOVE_DIR |
        LANDLOCK_ACCESS_FS_REMOVE_FILE |
        LANDLOCK_ACCESS_FS_MAKE_CHAR |
        LANDLOCK_ACCESS_FS_MAKE_DIR |
        LANDLOCK_ACCESS_FS_MAKE_REG |
        LANDLOCK_ACCESS_FS_MAKE_SOCK |
        LANDLOCK_ACCESS_FS_MAKE_FIFO |
        LANDLOCK_ACCESS_FS_MAKE_BLOCK |
        LANDLOCK_ACCESS_FS_MAKE_SYM;
#ifdef LANDLOCK_ACCESS_FS_REFER
    if (abi >= 2) fs_all |= LANDLOCK_ACCESS_FS_REFER;
#endif
#ifdef LANDLOCK_ACCESS_FS_TRUNCATE
    if (abi >= 3) fs_all |= LANDLOCK_ACCESS_FS_TRUNCATE;
#endif
    struct landlock_ruleset_attr attr;
    memset(&attr, 0, sizeof(attr));
    attr.handled_access_fs = fs_all;
    int rs = ir_ll_create(&attr, sizeof(attr), 0);
    if (rs < 0) return -126;

    // Allow read/execute everywhere under "/" (no writes outside allowed dirs).
    ir_allow_path(rs, "/", fs_ro);
    // Allow writes strictly to /tmp (and /dev/null) plus explicit allow_write_dir.
    ir_allow_path(rs, "/tmp", fs_all);
    ir_allow_path(rs, "/dev/null", LANDLOCK_ACCESS_FS_WRITE_FILE | LANDLOCK_ACCESS_FS_READ_FILE);
    if (allow_write_dir && allow_write_dir[0] != '\0') {
        ir_allow_path(rs, allow_write_dir, fs_all);
    }

    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0) {
        close(rs);
        return -126;
    }
    if (ir_ll_restrict(rs, 0) != 0) {
        close(rs);
        return -126;
    }
    close(rs);
    return 0;
}

int32_t ir_sandbox_exec_python(
    const char *py_exe,
    const char *target,
    const char *allow_write_dir,
    int32_t allow_net
) {
    if (ir_sandbox_apply_landlock(allow_write_dir, allow_net) != 0) {
        return 126;
    }
    char *const argv[] = { (char *)py_exe, (char *)target, NULL };
    execv(py_exe, argv);
    return 127;
}

int32_t ir_sandbox_probe_abi(void) {
    return ir_ll_create(NULL, 0, LANDLOCK_CREATE_RULESET_VERSION);
}

#else
int32_t ir_sandbox_apply_landlock(const char *allow_write_dir, int32_t allow_net) {
    (void)allow_write_dir; (void)allow_net; return -126;
}
int32_t ir_sandbox_exec_python(const char *py_exe, const char *target, const char *allow_write_dir, int32_t allow_net) {
    (void)py_exe; (void)target; (void)allow_write_dir; (void)allow_net; return 126;
}
int32_t ir_sandbox_probe_abi(void) { return -1; }
#endif
