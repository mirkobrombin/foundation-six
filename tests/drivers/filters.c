// SPDX-License-Identifier: MPL-2.0
// Filters for requests and closing of ranges. It says the same on Linux and on SIX.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <ucontext.h>
#include <unistd.h>

#define LD(at) BPF_STMT(BPF_LD | BPF_W | BPF_ABS, at)
#define RET(value) BPF_STMT(BPF_RET | BPF_K, value)
#define IS(value, yes, no) BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, value, yes, no)
#define NR offsetof(struct seccomp_data, nr)
#define ARG(n) (offsetof(struct seccomp_data, args) + 8 * (n))

static int install(struct sock_filter *steps, int count, int flags) {
    struct sock_fprog all = {.len = count, .filter = steps};
    return syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER, flags, &all);
}
#define INSTALL(steps, flags) install(steps, sizeof steps / sizeof *steps, flags)

static int child(int (*work)(void)) {
    fflush(stdout);
    int status, pid = fork();
    if (!pid) { int code = work(); fflush(stdout); _exit(code); }
    waitpid(pid, &status, 0);
    return WIFSIGNALED(status) ? 1000 + WTERMSIG(status) : WEXITSTATUS(status);
}

static volatile int caught, call_number, extra, machine;
static volatile long where, before, after_sp;
static void trapped(int signal, siginfo_t *info, void *context) {
    ucontext_t *c = context;
    caught++; call_number = info->si_syscall; extra = info->si_errno; machine = info->si_arch;
    where = (long)info->si_call_addr == c->uc_mcontext.gregs[REG_RIP];
    before = c->uc_mcontext.gregs[REG_RAX];
    c->uc_mcontext.gregs[REG_RAX] = c->uc_mcontext.gregs[REG_RDI] + 5;
    (void)signal;
}
static void hear(void) {
    struct sigaction action = {.sa_sigaction = trapped, .sa_flags = SA_SIGINFO};
    sigaction(SIGSYS, &action, NULL);
}

static int answers(void) {
    struct sock_filter steps[] = {LD(NR), IS(SYS_getuid, 0, 1), RET(SECCOMP_RET_ERRNO | 77), IS(SYS_getgid, 0, 1),
        RET(SECCOMP_RET_ERRNO), IS(SYS_geteuid, 0, 1), RET(SECCOMP_RET_TRACE), IS(SYS_getegid, 0, 1),
        RET(SECCOMP_RET_ERRNO | 0xffff), RET(SECCOMP_RET_ALLOW)};
    printf("mode before %d\n", prctl(PR_GET_SECCOMP));
    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
    printf("installs %d\n", prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &(struct sock_fprog){sizeof steps / sizeof *steps, steps}));
    printf("mode after %d\n", prctl(PR_GET_SECCOMP));
    errno = 0; long value = syscall(SYS_getuid); printf("error %ld %d\n", value, errno);
    errno = 0; value = syscall(SYS_getgid); printf("nothing %ld %d\n", value, errno);
    errno = 0; value = syscall(SYS_geteuid); printf("nobody traces %ld %d\n", value, errno);
    errno = 0; value = syscall(SYS_getegid); printf("largest %ld %d\n", value, errno);
    printf("others go on %d\n", getppid() > 0);
    return 3;
}

static int traps(void) {
    struct sock_filter steps[] = {LD(NR), IS(SYS_setpgid, 0, 1), RET(SECCOMP_RET_TRAP | 99), RET(SECCOMP_RET_ALLOW)};
    hear(); INSTALL(steps, 0);
    long value = syscall(SYS_setpgid, 37, 41);
    printf("trapped %d number %d extra %d machine %x where %ld before %d value %ld\n", caught, call_number == SYS_setpgid,
        extra, machine, where, before == SYS_setpgid, value);
    for (int i = 0; i < 1000; i++) value += syscall(SYS_setpgid, i, 0);
    printf("a thousand %d %ld\n", caught, value);
    // The filter goes to a child, and to its child.
    int status, pid = fork();
    if (!pid) { caught = 0; syscall(SYS_setpgid, 1, 1); _exit(caught); }
    waitpid(pid, &status, 0); printf("child %d\n", WEXITSTATUS(status));
    signal(SIGSYS, SIG_IGN); syscall(SYS_setpgid, 1, 1); printf("not here\n");
    return 0;
}

static int words(void) {
    // Allows alarm only with one number of 64 bits, by way of memory and arithmetic.
    long wanted = 0x123456789abcdef0;
    struct sock_filter steps[] = {LD(NR), IS(SYS_alarm, 1, 0), RET(SECCOMP_RET_ALLOW), LD(ARG(0)),
        BPF_STMT(BPF_ST, 3), LD(ARG(0) + 4), BPF_STMT(BPF_MISC | BPF_TAX, 0), BPF_STMT(BPF_LD | BPF_MEM, 3),
        BPF_STMT(BPF_ALU | BPF_ADD | BPF_X, 0), BPF_STMT(BPF_ALU | BPF_XOR | BPF_K, 0xff), BPF_STMT(BPF_ALU | BPF_RSH | BPF_K, 4),
        BPF_STMT(BPF_ALU | BPF_MUL | BPF_K, 3), BPF_STMT(BPF_ALU | BPF_SUB | BPF_K, 9), BPF_STMT(BPF_ALU | BPF_DIV | BPF_K, 7),
        BPF_STMT(BPF_ALU | BPF_NEG, 0), BPF_STMT(BPF_ALU | BPF_OR | BPF_K, 1), BPF_STMT(BPF_ALU | BPF_AND | BPF_K, 0xfff),
        BPF_STMT(BPF_ALU | BPF_LSH | BPF_K, 2), BPF_STMT(BPF_MISC | BPF_TAX, 0), BPF_STMT(BPF_LD | BPF_W | BPF_LEN, 0),
        BPF_STMT(BPF_ALU | BPF_ADD | BPF_X, 0), BPF_STMT(BPF_ALU | BPF_AND | BPF_K, 0xfff),
        BPF_STMT(BPF_ALU | BPF_OR | BPF_K, SECCOMP_RET_ERRNO), BPF_STMT(BPF_RET | BPF_A, 0)};
    printf("installs %d\n", INSTALL(steps, 0));
    for (long given = wanted; given; given >>= 5) { errno = 0; long value = syscall(SYS_alarm, given); printf("%ld %d\n", value, errno); }
    struct sock_filter jumps[] = {LD(NR), IS(SYS_alarm, 1, 0), RET(SECCOMP_RET_ALLOW), LD(ARG(1)),
        BPF_JUMP(BPF_JMP | BPF_JGT | BPF_K, 100, 0, 1), RET(SECCOMP_RET_ERRNO | 1), BPF_JUMP(BPF_JMP | BPF_JGE | BPF_K, 50, 0, 1),
        RET(SECCOMP_RET_ERRNO | 2), BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K, 6, 0, 1), RET(SECCOMP_RET_ERRNO | 3),
        BPF_STMT(BPF_JMP | BPF_JA, 1), RET(SECCOMP_RET_ERRNO | 4), RET(SECCOMP_RET_ERRNO | 5)};
    // Of two answers of the same strictness the newest filter gives the number.
    printf("one more %d\n", INSTALL(jumps, 0));
    int values[] = {101, 100, 50, 49, 8, 2, 6, 1, 0};
    for (int i = 0; i < 9; i++) { errno = 0; syscall(SYS_alarm, 1, values[i]); printf("%d: %d\n", values[i], errno); }
    return 0;
}

static int refusals(void) {
    struct sock_filter none[] = {LD(NR)}, far[] = {IS(1, 5, 0), RET(0)}, odd[] = {LD(3), RET(0)}, past[] = {LD(64), RET(0)},
        slot[] = {BPF_STMT(BPF_ST, 16), RET(0)}, zero[] = {BPF_STMT(BPF_ALU | BPF_DIV | BPF_K, 0), RET(0)},
        rest[] = {BPF_STMT(BPF_ALU | BPF_MOD | BPF_K, 3), RET(0)}, packet[] = {BPF_STMT(BPF_LD | BPF_B | BPF_ABS, 0), RET(0)},
        shift[] = {BPF_STMT(BPF_ALU | BPF_LSH | BPF_K, 32), RET(0)}, over[] = {BPF_STMT(BPF_JMP | BPF_JA, 1), RET(0)};
#define TRY(name) { errno = 0; int value = INSTALL(name, 0); printf(#name " %d %d\n", value, errno); }
    TRY(none) TRY(far) TRY(odd) TRY(past) TRY(slot) TRY(zero) TRY(rest) TRY(packet) TRY(shift) TRY(over)
    errno = 0; int value = install(none, 0, 0); printf("empty %d %d\n", value, errno);
    unsigned known = SECCOMP_RET_TRAP, unknown = 0x12340000;
    errno = 0; value = syscall(SYS_seccomp, SECCOMP_GET_ACTION_AVAIL, 0, &known); printf("known %d %d\n", value, errno);
    errno = 0; value = syscall(SYS_seccomp, SECCOMP_GET_ACTION_AVAIL, 0, &unknown); printf("unknown %d %d\n", value, errno);
    errno = 0; value = syscall(SYS_seccomp, 99, 0, 0); printf("operation %d %d\n", value, errno);
    printf("mode %d\n", prctl(PR_GET_SECCOMP));
    return 0;
}

static int kills(void) {
    struct sock_filter steps[] = {LD(NR), IS(SYS_getuid, 0, 1), RET(SECCOMP_RET_KILL_PROCESS), RET(SECCOMP_RET_ALLOW)};
    INSTALL(steps, 0); hear(); syscall(SYS_getuid); return 0;
}
static int stricter(void) {
    struct sock_filter first[] = {LD(NR), IS(SYS_getuid, 0, 1), RET(SECCOMP_RET_ERRNO | 5), RET(SECCOMP_RET_ALLOW)},
        next[] = {RET(SECCOMP_RET_ALLOW)}, last[] = {LD(NR), IS(SYS_getuid, 0, 1), RET(SECCOMP_RET_TRAP), RET(SECCOMP_RET_ALLOW)};
    INSTALL(first, 0); INSTALL(next, 0); errno = 0; syscall(SYS_getuid); printf("older %d\n", errno);
    hear(); INSTALL(last, 0); syscall(SYS_getuid); printf("trap wins %d\n", caught); return 0;
}

static pthread_barrier_t gate;
static void *thread(void *want) {
    if (want) { struct sock_filter own[] = {RET(SECCOMP_RET_ALLOW)}; INSTALL(own, 0); }
    pthread_barrier_wait(&gate); pthread_barrier_wait(&gate);
    errno = 0; syscall(SYS_getuid); return (void *)(long)errno;
}
static int together(void) {
    struct sock_filter steps[] = {LD(NR), IS(SYS_getuid, 0, 1), RET(SECCOMP_RET_ERRNO | 9), RET(SECCOMP_RET_ALLOW)};
    for (long own = 0; own < 2; own++) {
        pthread_t one; void *value; pthread_barrier_init(&gate, 0, 2);
        pthread_create(&one, 0, thread, (void *)own); pthread_barrier_wait(&gate);
        errno = 0; long said = INSTALL(steps, SECCOMP_FILTER_FLAG_TSYNC); printf("all %d %d\n", said > 0, errno);
        pthread_barrier_wait(&gate); pthread_join(one, &value);
        printf("other thread %ld\n", (long)value);
    }
    return 0;
}

// As a program does it that wants to know where the registers lie: a child in the same memory, with its own stack.
static struct { long offset; char data[4096] __attribute__((aligned(16))); char stack[65536] __attribute__((aligned(16))); } *shared;
static void found(int signal, siginfo_t *info, void *context) {
    shared->offset = (char *)&((ucontext_t *)context)->uc_mcontext - shared->stack; (void)signal; (void)info;
    syscall(SYS_exit, 0);
}
static int helper(void *nothing) {
    struct sock_filter steps[] = {LD(NR), IS(SYS_clock_nanosleep, 1, 0), RET(SECCOMP_RET_ALLOW), RET(SECCOMP_RET_TRAP)};
    if (syscall(SYS_close_range, 1, ~0u, 0)) return 1;
    sigaltstack(&(stack_t){.ss_sp = shared->stack, .ss_size = sizeof shared->stack}, NULL);
    struct sigaction action = {.sa_sigaction = found, .sa_flags = SA_ONSTACK | SA_NODEFER | SA_SIGINFO};
    sigaction(SIGSYS, &action, NULL); prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
    if (INSTALL(steps, SECCOMP_FILTER_FLAG_TSYNC)) return 3;
    sleep(0); (void)nothing; return 4;
}
static int borrowed(void) {
    shared = mmap(0, sizeof *shared, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANON, -1, 0);
    int status = -1, pid = clone(helper, shared->data + sizeof shared->data - 8, CLONE_VFORK | CLONE_VM, NULL);
    printf("waits %d\n", waitpid(pid, &status, __WCLONE) == pid);
    printf("ended %d status %x, offset inside %d\n", WIFEXITED(status), status, shared->offset > 0 && shared->offset < 65536);
    printf("parent has none: %d\n", prctl(PR_GET_SECCOMP));
    struct sigaction action; sigaction(SIGSYS, NULL, &action); printf("nor a function: %d\n", action.sa_handler == SIG_DFL);
    return 0;
}

static int ranges(void) {
    int from = 700; for (int i = 0; i < 10; i++) dup2(1, from + i);
    printf("close %d\n", close_range(702, 704, 0));
    for (int i = 0; i < 10; i++) printf("%d", fcntl(from + i, F_GETFD)); puts("");
    printf("mark %d\n", close_range(706, ~0u, CLOSE_RANGE_CLOEXEC));
    for (int i = 0; i < 10; i++) printf("%d", fcntl(from + i, F_GETFD)); puts("");
    errno = 0; int value = close_range(9, 3, 0); printf("order %d %d\n", value, errno);
    errno = 0; value = close_range(3, 9, 64); printf("flags %d %d\n", value, errno);
    printf("nothing there %d\n", close_range(5000, 6000, 0));
    printf("rest %d\n", close_range(3, ~0u, CLOSE_RANGE_UNSHARE)); printf("%d\n", fcntl(700, F_GETFD));
    return 0;
}

int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
#define RUN(name) printf("== " #name "\n"); printf("ends %d\n", child(name));
    RUN(answers) RUN(traps) RUN(words) RUN(refusals) RUN(kills) RUN(stricter) RUN(together) RUN(borrowed) RUN(ranges)
    return 0;
}
