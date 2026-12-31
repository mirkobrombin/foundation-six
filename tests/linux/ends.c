/* SPDX-License-Identifier: MPL-2.0 */
/* Numbers that stand for processes (pidfd): waiting for an end, signals, children that nobody asked for, and passing on. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/epoll.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

#define PERSON 3
#define NUMBERED 0x1000

static long opened(int process, unsigned flags) { return syscall(SYS_pidfd_open, process, flags); }
static long sent(int number, int signal, void *info, unsigned flags) { return syscall(SYS_pidfd_send_signal, number, signal, info, flags); }

static void say(const char *what, long got) {
    int why = errno;
    printf("%s: %ld %s\n", what, got < 0 ? -1 : got, got < 0 ? strerror(why) : "");
    fflush(stdout);
}

static int ready(int number, int time) {
    struct pollfd one = {number, POLLIN | POLLOUT, 0};
    int count = poll(&one, 1, time);
    return count < 0 ? -1 : one.revents;
}

static int child(int time, int code) {
    int process = fork();
    if (process) return process;
    if (time < 0) for (;;) pause();
    usleep(time * 1000);
    _exit(code);
}

static void waited(const char *what, int number, int options) {
    siginfo_t info = {0};
    long got = syscall(SYS_waitid, PERSON, number, &info, options, 0);
    say(what, got);
    if (!got) printf("  code %d status %d someone %d\n", info.si_code, info.si_status, info.si_pid != 0);
    fflush(stdout);
}

static volatile int heard, value;
static void hear(int number, siginfo_t *info, void *more) { (void)more; heard = number; value = info->si_value.sival_int; }

/* What a process sees of another one: its file, its folder, and its root, and that it can open them. */
static void others(void) {
    int go[2], back[2];
    char name[64], text[256], own[256], b;
    if (pipe(go) || pipe(back)) return;
    mkdir("/tmp/elsewhere", 0755);
    int process = fork();
    if (!process) {
        say("child goes elsewhere", chdir("/tmp/elsewhere"));
        if (write(back[1], "x", 1) != 1 || read(go[0], &b, 1) != 1) _exit(1);
        _exit(0);
    }
    if (read(back[0], &b, 1) != 1) return;
    ssize_t size = readlink("/proc/self/exe", own, sizeof own - 1);
    own[size < 0 ? 0 : size] = 0;
    const char *all[] = {"exe", "cwd", "root", "nothing"};
    for (int i = 0; i < 4; i++) {
        snprintf(name, sizeof name, "/proc/%d/%s", process, all[i]);
        size = readlink(name, text, sizeof text - 1);
        text[size < 0 ? 0 : size] = 0;
        printf("%s of another one: %s\n", all[i], i ? text : strcmp(text, own) ? "WRONG" : "the same as here");
        int f = open(name, O_RDONLY | O_NONBLOCK | O_CLOEXEC | (i == 1 || i == 2 ? O_DIRECTORY : 0));
        say("  opened", f < 0 ? -1 : 0);
        if (i == 2) say("  tmp below it", faccessat(f, "tmp", F_OK, 0));
        if (f >= 0) close(f);
    }
    if (write(go[1], "x", 1) != 1) return;
    say("child ended", waitpid(process, 0, 0) == process);
    snprintf(name, sizeof name, "/proc/%d/root", process);
    say("root of one that is gone", open(name, O_RDONLY));
    rmdir("/tmp/elsewhere");
}

int main(void) {
    others();
    char name[64], target[64] = "";
    say("no process", opened(0, 0));
    say("below zero", opened(-4, 0));
    say("nobody", opened(3999999, 0));
    say("wrong flags", opened(getpid(), 4));

    int process = child(60, 7);
    int number = opened(process, 0);
    say("open", number > 2);
    say("closes", fcntl(number, F_GETFD));
    say("flags", fcntl(number, F_GETFL) & O_NONBLOCK);
    snprintf(name, sizeof name, "/proc/self/fd/%d", number);
    if (readlink(name, target, sizeof target - 1) < 0) target[0] = 0;
    printf("name %s\n", target);
    char byte[8] = "";
    say("read", read(number, byte, 8));
    say("write", write(number, byte, 8));
    say("not yet", ready(number, 0));
    waited("ask", number, WEXITED | WNOHANG);
    say("ready", ready(number, 5000));
    waited("leave", number, WEXITED | WNOWAIT);
    say("signal to one that ended", sent(number, 0, 0, 0));
    int late = opened(process, 0);
    say("open after the end", late > 2);
    say("ready at once", ready(late, 0));
    waited("take", number, WEXITED);
    say("over", ready(number, 0));
    waited("again", number, WEXITED);
    say("signal to nobody", sent(number, 0, 0, 0));
    say("open after all", opened(process, 0));
    close(number);
    close(late);

    process = child(-1, 0);
    number = opened(process, O_NONBLOCK);
    say("no waiting", fcntl(number, F_GETFL) & O_NONBLOCK);
    waited("busy", number, WEXITED);
    waited("busy, asked softly", number, WEXITED | WNOHANG);
    say("wrong signal", sent(number, 65, 0, 0));
    say("wrong way", sent(number, 0, 0, 8));
    say("no number", sent(99, 0, 0, 0));
    say("another file", sent(1, 0, 0, 0));
    say("stop", sent(number, SIGSTOP, 0, 0));
    fcntl(number, F_SETFL, 0);
    waited("stopped", number, WSTOPPED);
    say("lives", ready(number, 0));
    say("go on", sent(number, SIGCONT, 0, 0));
    waited("goes on", number, WCONTINUED);
    say("end", sent(number, SIGTERM, 0, 0));
    say("ready", ready(number, 5000));
    waited("ended", number, WEXITED);
    close(number);

    /* A signal with a value to itself. */
    struct sigaction act = {.sa_sigaction = hear, .sa_flags = SA_SIGINFO};
    sigaction(SIGUSR1, &act, 0);
    number = opened(getpid(), 0);
    siginfo_t info = {0};
    info.si_signo = SIGUSR1;
    info.si_code = SI_QUEUE;
    info.si_value.sival_int = 42;
    say("value", sent(number, SIGUSR1, &info, 0));
    printf("heard %d %d\n", heard == SIGUSR1, value);
    say("another signal inside", sent(number, SIGUSR2, &info, 0));
    say("myself", ready(number, 0));
    waited("not a child", number, WEXITED);
    close(number);
    say("a number that is closed", syscall(SYS_waitid, PERSON, number, &info, WEXITED, 0));

    /* Children that nobody asks for. */
    signal(SIGCHLD, SIG_IGN);
    process = child(40, 0);
    number = opened(process, 0);
    say("ignored child", ready(number, 5000));
    waited("nothing left", number, WEXITED);
    close(number);
    signal(SIGCHLD, SIG_DFL);

    /* In a set, once with an edge, next to a pipe. */
    int set = epoll_create1(0), pipes[2];
    if (pipe(pipes)) return 1;
    process = child(50, 3);
    number = opened(process, 0);
    struct epoll_event event = {EPOLLIN | EPOLLET, {.u64 = 1}}, other = {EPOLLIN, {.u64 = 2}}, got[4];
    epoll_ctl(set, EPOLL_CTL_ADD, number, &event);
    epoll_ctl(set, EPOLL_CTL_ADD, pipes[0], &other);
    say("set, not yet", epoll_wait(set, got, 4, 0));
    int count = epoll_wait(set, got, 4, 5000);
    printf("set %d which %d events %x\n", count, (int)got[0].data.u64, got[0].events);
    say("set, no news", epoll_wait(set, got, 4, 0));
    waited("take", number, WEXITED);
    close(number);

    /* Another process waits for one that is not its child, by a number that it inherited, and by one that came. */
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, pair)) return 1;
    process = child(-1, 0);
    number = opened(process, 0);
    fcntl(number, F_SETFD, 0);
    int watcher = fork();
    if (!watcher) {
        char room[CMSG_SPACE(sizeof(int))], one;
        struct iovec part = {&one, 1};
        struct msghdr message = {.msg_iov = &part, .msg_iovlen = 1, .msg_control = room, .msg_controllen = sizeof room};
        long got = recvmsg(pair[1], &message, 0);
        struct cmsghdr *head = CMSG_FIRSTHDR(&message);
        say("receive", got);
        int came = got == 1 && head ? *(int *)CMSG_DATA(head) : number;
        say("something came", came != number);
        waited("not my child", came, WEXITED);
        say("watch", ready(came, 0));
        say("end it", sent(came, SIGKILL, 0, 0));
        say("inherited", ready(number, 5000) & POLLIN);
        say("came", ready(came, 5000) & POLLIN);
        _exit(0);
    }
    char room[CMSG_SPACE(sizeof(int))] = "", one = 1;
    struct iovec part = {&one, 1};
    struct msghdr message = {.msg_iov = &part, .msg_iovlen = 1, .msg_control = room, .msg_controllen = sizeof room};
    struct cmsghdr *head = CMSG_FIRSTHDR(&message);
    head->cmsg_level = SOL_SOCKET;
    head->cmsg_type = SCM_RIGHTS;
    head->cmsg_len = CMSG_LEN(sizeof(int));
    memcpy(CMSG_DATA(head), &number, sizeof(int));
    say("send", sendmsg(pair[0], &message, 0));
    waitpid(watcher, 0, 0);
    waited("killed", number, WEXITED);
    close(number);

    /* A number together with the new process. */
    number = -1;
    process = syscall(SYS_clone, NUMBERED | SIGCHLD, 0, &number, 0, 0);
    if (!process) _exit(5);
    say("clone", process > 0 && number > 2);
    say("closes", fcntl(number, F_GETFD));
    say("ready", ready(number, 5000));
    waited("cloned", number, WEXITED);
    close(number);
    say("clone with both", syscall(SYS_clone, NUMBERED | CLONE_PARENT_SETTID | SIGCHLD, 0, &number, 0, 0));
    int64_t how[8] = {NUMBERED, (intptr_t)&number, 0, 0, SIGCHLD, 0, 0, 0};
    process = syscall(SYS_clone3, how, sizeof how);
    if (!process) _exit(6);
    say("clone3", process > 0 && number > 2);
    waited("cloned", number, WEXITED);
    close(number);

    /* Many at once, in the order in which they end. */
    int many[40];
    for (int i = 0; i < 40; i++) many[i] = opened(child(i % 7, i), 0);
    int sum = 0;
    for (int i = 0; i < 40; i++) {
        siginfo_t each = {0};
        if (ready(many[i], 5000) != POLLIN || syscall(SYS_waitid, PERSON, many[i], &each, WEXITED, 0)) return 1;
        sum += each.si_status;
        close(many[i]);
    }
    say("many", sum);
    say("no child left", wait(0));
    return 0;
}
