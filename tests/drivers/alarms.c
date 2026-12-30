// SPDX-License-Identifier: MPL-2.0
// Timers that ring while a thread waits for files. User Mode Linux sleeps like that.
// It says the same on Linux and on SIX.
#define _GNU_SOURCE
#include <errno.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <sys/epoll.h>
#include <sys/select.h>
#include <sys/signalfd.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

// Long after the timer. Whoever gets that far was not woken.
enum { patience = 3000 };

static long begin;

static long now(void) {
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return time.tv_sec * 1000 + time.tv_nsec / 1000000;
}

static const char *when(void) { return now() - begin < patience ? "in time" : "too late"; }

static timer_t timer;
static int number;
static volatile int calls;

static void count(int signal) { (void)signal; calls++; }

static void make(void) {
    struct sigevent event = {.sigev_notify = SIGEV_THREAD_ID, .sigev_signo = SIGALRM};
    event._sigev_un._tid = syscall(SYS_gettid);
    printf("make %d\n", timer_create(CLOCK_MONOTONIC, &event, &timer));
}

static void start(void) {
    struct itimerspec date = {.it_value.tv_nsec = 500000000};
    begin = now();
    printf("set %d\n", timer_settime(timer, 0, &date, NULL));
}

static void take(void) {
    struct signalfd_siginfo told = {0};
    long size = read(number, &told, sizeof told);
    printf("signal %u of %d\n", told.ssi_signo, size == sizeof told);
}

static void blocked(void) {
    struct pollfd one = {.fd = number, .events = POLLIN};
    start(); int ready = poll(&one, 1, patience); printf("poll %d %x %s\n", ready, one.revents, when()); take();
    int set = epoll_create1(0);
    struct epoll_event event = {.events = EPOLLIN};
    epoll_ctl(set, EPOLL_CTL_ADD, number, &event);
    start(); ready = epoll_wait(set, &event, 1, patience); printf("epoll %d %s\n", ready, when()); take();
    close(set);
    fd_set reads; FD_ZERO(&reads); FD_SET(number, &reads);
    struct timeval time = {.tv_sec = patience / 1000};
    start(); ready = select(number + 1, &reads, NULL, NULL, &time); printf("select %d %s\n", ready, when()); take();
}

static void *other(void *nothing) {
    make(); blocked(); timer_delete(timer);
    return nothing;
}

int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    sigset_t alarm; sigemptyset(&alarm); sigaddset(&alarm, SIGALRM);
    sigprocmask(SIG_BLOCK, &alarm, NULL);
    number = signalfd(-1, &alarm, SFD_CLOEXEC | SFD_NONBLOCK);
    make(); blocked();
    puts("== another thread");
    pthread_t thread; pthread_create(&thread, NULL, other, NULL); pthread_join(thread, NULL);
    puts("== with a function");
    struct sigaction action = {.sa_handler = count}; sigaction(SIGALRM, &action, NULL);
    sigprocmask(SIG_UNBLOCK, &alarm, NULL);
    make(); start(); errno = 0;
    int ready = poll(NULL, 0, patience); printf("nothing %d %d, calls %d %s\n", ready, errno == EINTR, calls, when());
    int ends[2]; if (pipe(ends)) return 1;
    struct pollfd one = {.fd = ends[0], .events = POLLIN};
    start(); errno = 0;
    ready = poll(&one, 1, patience); printf("pipe %d %d, calls %d %s\n", ready, errno == EINTR, calls, when());
    return 0;
}
