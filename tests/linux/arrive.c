/* SPDX-License-Identifier: MPL-2.0 */
/* Programs that start and at once connect to one socket with a path, as they do with a bus, while others start, signals
   come, and threads of the same program open and close files. No connection may fail. Says only what is the same each
   time. The last line says whether all is right, and so does the code at the end. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

#define PATH "/tmp/arrive"
static struct sockaddr_un place = {AF_UNIX, "." PATH};
static volatile int goes = 1;
static void nothing(int signal) { (void)signal; }

static int reach(int flags) {
    int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | flags, 0);
    if (s < 0) return -errno;
    while (connect(s, (void *)&place, sizeof place)) {
        int why = errno;
        /* Linux says these two to a caller that does not wait, or gets a signal. */
        if (why == EINTR || ((flags & SOCK_NONBLOCK) && why == EAGAIN)) { usleep(1000); continue; }
        close(s);
        return -why;
    }
    return s;
}

/* One line there and back. The answer ends with the number of the caller, as the server learned it. */
static int talk(int s) {
    char out[64], in[64];
    int size = snprintf(out, sizeof out, "%d", getpid()) + 1, got = 0;
    if (send(s, out, size, MSG_NOSIGNAL) != size) return 100 + errno % 50;
    while (got < size) {
        struct pollfd p = {s, POLLIN, 0};
        if (poll(&p, 1, 20000) == 0) return 90;
        long r = read(s, in + got, sizeof in - got);
        if (r < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (r <= 0) return 91;
        got += r;
    }
    return memcmp(in, out, size) ? 92 : 0;
}

static void *noise(void *unused) {
    while (goes) {
        int f = open("/proc/self/exe", O_RDONLY | O_CLOEXEC);
        void *m = mmap(0, 4096, PROT_READ, MAP_PRIVATE, f, 0);
        if (m != MAP_FAILED) munmap(m, 4096);
        close(f);
        int p[2];
        if (!pipe2(p, O_CLOEXEC)) { close(p[0]); close(p[1]); }
    }
    return unused;
}

static void *calls(void *flags) {
    for (int i = 0; i < 12; i++) {
        int s = reach((int)(long)flags);
        if (s < 0) return (void *)(long)-s;
        int why = talk(s);
        close(s);
        if (why) return (void *)(long)why;
    }
    return 0;
}

/* A program that was started: two threads connect, one makes noise, and a clock and children send signals. */
static int arrived(void) {
    signal(SIGALRM, nothing);
    signal(SIGCHLD, nothing);
    pthread_t loud, one, two;
    pthread_create(&loud, 0, noise, 0);
    struct itimerval often = {{0, 700}, {0, 300}};
    setitimer(ITIMER_REAL, &often, 0);
    pthread_create(&one, 0, calls, (void *)SOCK_NONBLOCK);
    pthread_create(&two, 0, calls, 0);
    for (int i = 0; i < 3; i++) if (!fork()) _exit(0);
    void *first, *second;
    pthread_join(one, &first);
    pthread_join(two, &second);
    goes = 0;
    pthread_join(loud, 0);
    return first ? (int)(long)first : (int)(long)second;
}

static void serve(int s, int backlog) {
    listen(s, backlog);
    for (;;) {
        int c = accept4(s, 0, 0, SOCK_CLOEXEC);
        if (c < 0) continue;
        /* The answers come from this thread, so callers have to wait now and then. */
        char b[64];
        long r = read(c, b, sizeof b);
        if (r > 0) send(c, b, r, MSG_NOSIGNAL);
        close(c);
    }
}

int main(int count, char **words) {
    if (count > 1) return arrived();
    int bad = 0;
    mkdir("./tmp", 0755);
    for (int round = 0; round < 3; round++) {
        int backlogs[] = {30, 1, 128}, waves = 12, people = 10, wrong = 0;
        unlink(place.sun_path);
        int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (bind(s, (void *)&place, sizeof place)) return 1;
        listen(s, backlogs[round]);
        pid_t server = fork();
        if (!server) serve(s, backlogs[round]);
        for (int wave = 0; wave < waves; wave++) {
            pid_t who[16];
            for (int k = 0; k < people; k++) if (!(who[k] = fork())) {
                execl("/proc/self/exe", words[0], "arrived", (char *)0);
                _exit(99);
            }
            for (int k = 0; k < people; k++) {
                int how;
                waitpid(who[k], &how, 0);
                if (how) { wrong++; printf("  a program ended with %x: %s\n", how, strerror(how >> 8 & 255)); }
            }
        }
        kill(server, SIGKILL);
        waitpid(server, 0, 0);
        printf("%d programs with %d connections each, room for %d: %d wrong\n", waves * people, 24, backlogs[round], wrong);
        fflush(stdout);
        bad += wrong;
        /* Nobody listens any more, and then there is no file. */
        close(s);
        int late = reach(0);
        printf("nobody listens: %s\n", strerror(-late));
        unlink(place.sun_path);
        late = reach(0);
        printf("no file: %s\n", strerror(-late));
        fflush(stdout);
    }
    puts(bad ? "WRONG" : "all is right");
    return bad != 0;
}
