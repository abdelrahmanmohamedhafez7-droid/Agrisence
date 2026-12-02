/* A5-CP01-R1-E1 supplemental execve tracer (v3).
 *
 * Records every execve ATTEMPT in the traced process tree, including argv, so
 * that "zero F01 dispatch" is an OBSERVED fact rather than an inference from
 * missing output. A dispatch is detected by the executed command line, not by
 * the executable path (the venv interpreter runs both the identity probe and
 * any F01 suite, so path alone cannot discriminate them).
 *
 * Log format, one record per execve attempt:
 *   EXECVE pid=<pid> count=<n> path=<filename> argc=<n> argv=[<a0>|<a1>|...]
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <signal.h>
#include <errno.h>
#include <sys/ptrace.h>
#include <sys/wait.h>
#include <sys/user.h>
#include <sys/types.h>
#include <sys/syscall.h>

#define MAXP 8192
static struct { pid_t pid; int live; int entering; } tab[MAXP];
static int ntab = 0;
static FILE *log;

static int st_find(pid_t p) { for (int i = 0; i < ntab; i++) if (tab[i].pid == p) return i; return -1; }
static void st_add(pid_t p) { if (st_find(p) >= 0 || ntab >= MAXP) return; tab[ntab].pid = p; tab[ntab].live = 1; tab[ntab].entering = 1; ntab++; }
static int root_child = -1;
static int root_status = -1;
static int nlive(void) { int c = 0; for (int i = 0; i < ntab; i++) if (tab[i].live) c++; return c; }

/* read a NUL-terminated string from tracee memory */
static int peek_str(pid_t pid, unsigned long addr, char *out, size_t cap) {
    size_t off = 0;
    memset(out, 0, cap);
    while (off + sizeof(long) <= cap) {
        errno = 0;
        long w = ptrace(PTRACE_PEEKDATA, pid, (void *)(addr + off), 0);
        if (errno) return -1;
        memcpy(out + off, &w, sizeof(long));
        if (memchr(&w, '\0', sizeof(long))) return 0;
        off += sizeof(long);
    }
    return 0;
}

static void sanitize(char *s) {
    for (; *s; s++) if (*s == '|' || *s == '\n' || *s == '\r') *s = '?';
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s LOGFILE PROG [ARGS...]\n", argv[0]); return 2; }
    log = fopen(argv[1], "w");
    if (!log) { perror("log"); return 2; }
    pid_t child = fork();
    if (child == 0) {
        if (ptrace(PTRACE_TRACEME, 0, 0, 0) < 0) _exit(126);
        raise(SIGSTOP);
        execvp(argv[2], &argv[2]);
        _exit(127);
    }
    int status;
    if (waitpid(child, &status, 0) < 0) return 2;
    if (ptrace(PTRACE_SETOPTIONS, child, 0,
               PTRACE_O_TRACEFORK | PTRACE_O_TRACEVFORK | PTRACE_O_TRACECLONE |
               PTRACE_O_TRACEEXEC | PTRACE_O_TRACESYSGOOD | PTRACE_O_EXITKILL) < 0) {
        perror("setoptions");
        return 2;
    }
    root_child = child;
    st_add(child);
    if (ptrace(PTRACE_SYSCALL, child, 0, 0) < 0) return 2;

    while (nlive() > 0) {
        pid_t pid = waitpid(-1, &status, __WALL);
        if (pid < 0) { if (errno == EINTR) continue; break; }
        int idx = st_find(pid);
        if (idx < 0) { st_add(pid); idx = st_find(pid); }
        if (WIFEXITED(status) || WIFSIGNALED(status)) {
            if (pid == root_child) root_status = status;   /* the CLI's OWN status */
            tab[idx].live = 0;
            continue;
        }
        if (!WIFSTOPPED(status)) continue;
        int sig = WSTOPSIG(status);
        unsigned ev = (unsigned)status >> 16;
        if (sig == SIGTRAP && ev) {
            if (ev == PTRACE_EVENT_FORK || ev == PTRACE_EVENT_VFORK || ev == PTRACE_EVENT_CLONE) {
                unsigned long np = 0;
                if (ptrace(PTRACE_GETEVENTMSG, pid, 0, &np) == 0) st_add((pid_t)np);
            }
            ptrace(PTRACE_SYSCALL, pid, 0, 0);
            continue;
        }
        if (sig == (SIGTRAP | 0x80)) {
            struct user_regs_struct regs;
            if (ptrace(PTRACE_GETREGS, pid, 0, &regs) == 0) {
                if (tab[idx].entering && regs.orig_rax == (unsigned long long)SYS_execve) {
                    char fname[4096], a0[4096];
                    peek_str(pid, (unsigned long)regs.rdi, fname, sizeof fname);
                    sanitize(fname);
                    fprintf(log, "EXECVE pid=%d path=%s", (int)pid, fname);
                    /* argv vector: up to 12 entries */
                    int narg = 0;
                    fprintf(log, " argc=");
                    for (int i = 0; i < 12; i++) {
                        unsigned long slot = (unsigned long)regs.rsi + (unsigned long)i * sizeof(unsigned long);
                        errno = 0;
                        long ptr = ptrace(PTRACE_PEEKDATA, pid, (void *)slot, 0);
                        if (errno) break;
                        if (ptr == 0) break;
                        peek_str(pid, (unsigned long)ptr, a0, sizeof a0);
                        sanitize(a0);
                        fprintf(log, "%s%s", i ? "|" : "", a0);
                        narg++;
                    }
                    fprintf(log, " argv_count=%d\n", narg);
                }
                tab[idx].entering = !tab[idx].entering;
            }
            ptrace(PTRACE_SYSCALL, pid, 0, 0);
            continue;
        }
        if (sig == SIGSTOP) { ptrace(PTRACE_SYSCALL, pid, 0, 0); continue; }
        ptrace(PTRACE_SYSCALL, pid, 0, sig);
    }
    fflush(log);
    fclose(log);
    /* Propagate the traced root child's own exit status: the harness must
       record the CLI's exit code, never the tracer's. */
    if (root_status >= 0 && WIFEXITED(root_status)) return WEXITSTATUS(root_status);
    if (root_status >= 0 && WIFSIGNALED(root_status)) return 128 + WTERMSIG(root_status);
    return 125;
}
