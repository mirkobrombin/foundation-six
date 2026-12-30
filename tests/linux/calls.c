/* SPDX-License-Identifier: MPL-2.0 */
/* Requests that programs make less often. Says each result, which has to be the same on Linux and on SIX. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/openat2.h>
#include <linux/sched.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <unistd.h>
#include <utime.h>

static long say(int line, const char *what, long r) {
    int e = errno;
    printf("%4d %s: %ld%s%s\n", line, what, r, r == -1 ? " " : "", r == -1 ? strerrorname_np(e) : "");
    fflush(stdout);
    return r;
}
#define DO(x) say(__LINE__, #x, (long)(x))

static int within(int folder, const char *name, long flags, long resolve) {
    struct open_how how = {.flags = flags, .mode = flags & O_CREAT ? 0644 : 0, .resolve = resolve};
    int f = syscall(SYS_openat2, folder, name, &how, sizeof how);
    if (f >= 0) {
        struct stat s;
        char b[20] = "";
        fstat(f, &s);
        if (S_ISREG(s.st_mode)) read(f, b, 19);
        printf("     opened %o %s\n", s.st_mode & S_IFMT, b);
        close(f);
    }
    return f < 0 ? f : f;
}

static void put(const char *name, const char *text) {
    int f = open(name, O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (write(f, text, strlen(text)) < 0) puts("not written");
    close(f);
}

static void names(void) {
    mkdir("in", 0755); mkdir("in/a", 0755); mkdir("in/a/b", 0755);
    put("out", "outside"); put("in/f", "first"); put("in/a/g", "second");
    symlink("../f", "in/a/up"); symlink("../../out", "in/a/far"); symlink("/f", "in/root"); symlink("b/../g", "in/a/round");
    symlink("loop", "in/loop"); symlink("a", "in/folder"); symlink("nothing", "in/dead");
    int d = open("in", O_PATH | O_DIRECTORY);
    static const char *all[] = {"f", "a/g", "a/up", "a/far", "root", "a/round", "loop", "folder/g", "folder/", "folder", "../out",
        "a/../f", "a/../../out", "/f", ".", "..", "a/b/..", "f/", "f/x", "nothing", "", "a//g", "dead", "a/."};
    for (int k = 0; k < 24; k++) for (int r = 0; r < 4; r++) {
        static const long how[] = {0, RESOLVE_BENEATH, RESOLVE_IN_ROOT, RESOLVE_NO_SYMLINKS};
        if (r == 0 && (k == 13 || k == 4)) continue;
        printf("     %s %d\n", all[k], r);
        DO(within(d, all[k], O_RDONLY, how[r]));
    }
    DO(within(d, "folder", O_RDONLY | O_NOFOLLOW, RESOLVE_BENEATH));
    DO(within(d, "folder", O_PATH | O_NOFOLLOW, RESOLVE_NO_SYMLINKS));
    DO(within(d, "a/new", O_RDWR | O_CREAT | O_EXCL, RESOLVE_BENEATH));
    DO(within(d, "a/new", O_RDWR | O_CREAT | O_EXCL, RESOLVE_BENEATH));
    DO(within(d, "a/far", O_RDWR | O_CREAT, RESOLVE_IN_ROOT));
    DO(access("in/out", F_OK));
    DO(within(AT_FDCWD, "in/f", O_RDONLY, RESOLVE_BENEATH));
    DO(within(99, "f", O_RDONLY, RESOLVE_BENEATH));
    DO(within(d, "f", O_RDONLY, 1 << 10));
    DO(within(d, "f", O_RDONLY, RESOLVE_BENEATH | RESOLVE_IN_ROOT));
    struct open_how how = {.flags = O_RDONLY, .mode = 0644};
    DO(syscall(SYS_openat2, d, "f", &how, sizeof how));
    how.mode = 0;
    DO(syscall(SYS_openat2, d, "f", &how, 8));
    char big[sizeof how + 8] = "";
    big[sizeof how] = 1;
    DO(syscall(SYS_openat2, d, "f", big, sizeof big));
    close(d);
}

static void later(int n) { (void)n; }

static void channels(void) {
    char b[100];
    int how;
    struct stat s;
    DO(mkfifo("pipe", 0600)); DO(mkfifo("pipe", 0600)); DO(mknod("made", S_IFIFO | 0640, 0));
    DO(stat("pipe", &s)); DO(s.st_mode); DO(s.st_size); DO(stat("made", &s)); DO(s.st_mode);
    DO(open("pipe", O_WRONLY | O_NONBLOCK));
    int r = DO(open("pipe", O_RDONLY | O_NONBLOCK));
    DO(read(r, b, 10));
    struct pollfd p = {r, POLLIN, 0};
    DO(poll(&p, 1, 0)); DO(p.revents);
    int w = DO(open("pipe", O_WRONLY | O_NONBLOCK));
    DO(read(r, b, 10)); DO(write(w, "hello", 5)); DO(poll(&p, 1, 0)); DO(p.revents); DO(read(r, b, 10));
    close(w);
    DO(poll(&p, 1, 0)); DO(p.revents); DO(read(r, b, 10));
    w = open("pipe", O_WRONLY); DO(poll(&p, 1, 0)); DO(write(w, "again", 5)); close(w); DO(read(r, b, 10)); DO(read(r, b, 10));
    DO(fstat(r, &s)); DO(s.st_mode); close(r);
    int both = DO(open("pipe", O_RDWR));
    p.fd = both; p.events = POLLIN | POLLOUT;
    DO(poll(&p, 1, 0)); DO(p.revents); DO(write(both, "both", 4)); DO(poll(&p, 1, 0)); DO(p.revents); DO(ioctl(both, FIONREAD, &how));
    DO(how); DO(read(both, b, 100)); close(both);
    fflush(stdout);
    if (!fork()) { usleep(20000); int f = open("pipe", O_WRONLY); if (write(f, "from a child", 12) != 12) _exit(1); _exit(0); }
    r = DO(open("pipe", O_RDONLY)); DO(read(r, b, 100)); DO(read(r, b, 100)); wait(&how); DO(how); close(r);
    if (!fork()) { usleep(20000); int f = open("pipe", O_RDONLY); _exit(read(f, b, 100)); }
    w = DO(open("pipe", O_WRONLY)); DO(write(w, "to a child", 10)); wait(&how); DO(WEXITSTATUS(how));
    signal(SIGPIPE, SIG_IGN); DO(write(w, "x", 1)); close(w);
    struct sigaction a = {.sa_handler = later};
    sigaction(SIGALRM, &a, 0);
    struct itimerval t = {.it_value = {0, 30000}};
    setitimer(ITIMER_REAL, &t, 0);
    DO(open("pipe", O_RDONLY));
    int e = epoll_create1(0);
    r = open("pipe", O_RDONLY | O_NONBLOCK);
    struct epoll_event v = {EPOLLIN | EPOLLET, {.fd = 7}}, got[2];
    epoll_ctl(e, EPOLL_CTL_ADD, r, &v); DO(epoll_wait(e, got, 2, 0));
    if (!fork()) { usleep(20000); int f = open("pipe", O_WRONLY); if (write(f, "wake", 4) != 4) _exit(1); usleep(20000); _exit(0); }
    DO(epoll_wait(e, got, 2, 2000)); DO(read(r, b, 100)); wait(&how); DO(epoll_wait(e, got, 2, 2000)); DO(got[0].events & EPOLLHUP);
    int ends[2];
    if (pipe2(ends, O_NONBLOCK)) exit(1);
    close(ends[1]); DO(read(ends[0], b, 1)); close(ends[0]);
    if (pipe(ends)) exit(1);
    close(ends[0]); DO(write(ends[1], b, 1)); p.fd = ends[1]; p.events = POLLOUT; DO(poll(&p, 1, 0)); DO(p.revents & POLLERR); close(ends[1]);
    struct timespec q = {0, 1000000};
    DO(syscall(SYS_epoll_pwait2, e, got, 2, &q, 0, 8));
    close(r); close(e); DO(unlink("pipe")); DO(rename("made", "other")); DO(unlink("other"));
}

static void space(void) {
    char b[9000], *m;
    struct stat s;
    int f = open("room", O_RDWR | O_CREAT | O_TRUNC, 0644);
    memset(b, 'x', sizeof b);
    DO(pwrite(f, b, 9000, 0)); DO(fallocate(f, 0, 0, 20000)); fstat(f, &s); DO(s.st_size); DO(fallocate(f, FALLOC_FL_KEEP_SIZE, 0, 90000));
    fstat(f, &s); DO(s.st_size); DO(fallocate(f, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, 100, 5000));
    DO(pread(f, b, 9000, 0)); int n = 0; for (int i = 0; i < 9000; i++) n += b[i] == 0; DO(n); DO(fallocate(f, 0, 0, 0)); DO(fallocate(f, 0, -1, 5));
    DO(posix_fallocate(f, 30000, 5)); fstat(f, &s); DO(s.st_size); DO(fallocate(1000, 0, 0, 5));
    m = mmap(0, 8192, PROT_READ | PROT_WRITE, MAP_SHARED, f, 0);
    m[0] = 'M'; DO(msync(m, 8192, MS_SYNC)); DO(msync(m, 100, MS_ASYNC)); DO(msync(m + 1, 100, MS_SYNC)); DO(msync(m, 100, MS_SYNC | MS_ASYNC));
    DO(pread(f, b, 1, 0)); DO(b[0]); munmap(m, 8192); DO(msync(m, 8192, MS_SYNC));
    struct iovec v[2] = {{b, 3}, {b + 10, 4}};
    DO(preadv2(f, v, 2, 5, 0)); DO(lseek(f, 6, SEEK_SET)); DO(preadv2(f, v, 2, -1, 0)); DO(lseek(f, 0, SEEK_CUR)); DO(pwritev2(f, v, 2, -1, 0)); DO(lseek(f, 0, SEEK_CUR));
    DO(syncfs(f)); DO(mlock(b, 100)); DO(munlock(b, 100));
    close(f);
    struct utimbuf u = {5, 6};
    DO(utime("room", &u)); stat("room", &s); DO(s.st_mtime);
    struct timeval t[2] = {{7, 1}, {8, 2}};
    DO(utimes("room", t)); stat("room", &s); DO(s.st_mtime); DO(s.st_mtim.tv_nsec); t[1].tv_usec = 1000000; DO(utimes("room", t));
    DO(futimesat(AT_FDCWD, "room", 0)); stat("room", &s); DO(s.st_mtime > 1000000);
}

static void persons(void) {
    struct sched_param p = {0};
    DO(setuid(0)); DO(setgid(0)); DO(setresuid(-1, 0, -1)); DO(setreuid(-1, -1)); DO(setresgid(0, 0, 0));
    errno = 0; DO(getpriority(PRIO_PROCESS, 0)); DO(setpriority(PRIO_PROCESS, 0, 5)); DO(getpriority(PRIO_PROCESS, 0));
    DO(setpriority(PRIO_PROCESS, 0, 100)); DO(getpriority(PRIO_PROCESS, 0)); DO(getpriority(9, 0)); DO(getpriority(PRIO_PROCESS, 99999));
    DO(sched_getparam(0, &p)); DO(p.sched_priority); DO(sched_setscheduler(0, SCHED_IDLE, &p)); DO(sched_getscheduler(0));
    p.sched_priority = 3; DO(sched_setscheduler(0, SCHED_OTHER, &p)); p.sched_priority = 100; DO(sched_setscheduler(0, SCHED_FIFO, &p));
    DO(sched_get_priority_max(SCHED_FIFO)); DO(sched_get_priority_min(SCHED_RR)); DO(sched_get_priority_max(SCHED_OTHER)); DO(sched_get_priority_max(77));
}

static int shared;
static void children(void) {
    int how, number = 0;
    fflush(stdout);
    struct clone_args a = {.flags = CLONE_PARENT_SETTID, .parent_tid = (uintptr_t)&number, .exit_signal = SIGCHLD};
    long c = syscall(SYS_clone3, &a, sizeof a);
    if (!c) _exit(9);
    DO(c > 0 && number == c); DO(waitpid(c, &how, 0) == c); DO(WEXITSTATUS(how));
    DO(syscall(SYS_clone3, &a, 8)); a.exit_signal = 200; DO(syscall(SYS_clone3, &a, sizeof a));
    a.exit_signal = SIGCHLD; a.stack = 4096; DO(syscall(SYS_clone3, &a, sizeof a));
    siginfo_t i;
    c = fork(); if (!c) _exit(3);
    memset(&i, 0, sizeof i);
    DO(waitid(P_PID, c, &i, WEXITED | WNOWAIT)); DO(i.si_status); DO(i.si_code == CLD_EXITED); DO(i.si_pid == c); DO(i.si_signo == SIGCHLD);
    DO(waitid(P_ALL, 0, &i, WEXITED)); DO(i.si_pid == c); DO(waitid(P_ALL, 0, &i, WEXITED)); DO(waitid(P_ALL, 0, &i, 0));
    c = fork(); if (!c) { raise(SIGSTOP); raise(SIGTERM); }
    DO(waitid(P_PID, c, &i, WSTOPPED)); DO(i.si_code == CLD_STOPPED); DO(i.si_status == SIGSTOP); kill(c, SIGCONT);
    DO(waitid(P_PGID, getpgrp(), &i, WEXITED)); DO(i.si_code == CLD_KILLED); DO(i.si_status == SIGTERM);
}
static void *add(void *p) { for (int k = 0; k < 1000; k++) __atomic_add_fetch(&shared, 1, __ATOMIC_RELAXED); return p; }

int main(void) {
    char folder[] = "/tmp/callsXXXXXX";
    if (!mkdtemp(folder) || chdir(folder)) return 1;
    umask(022);
    names(); channels(); space(); persons(); children();
    pthread_t t[4];
    for (int k = 0; k < 4; k++) pthread_create(&t[k], 0, add, 0);
    for (int k = 0; k < 4; k++) pthread_join(t[k], 0);
    DO(shared);
    printf("done\n");
    return 0;
}
