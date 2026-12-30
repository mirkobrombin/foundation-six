/* SPDX-License-Identifier: MPL-2.0 */
/* Many processes at a few sockets, of which some end at any moment. Says only what is the same each time. The last line
   says whether all is right, and so does the code at the end. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

struct note { int from, count; unsigned sum; char fill[200]; };
static int bad;
static unsigned sum(const struct note *n, int size) {
    unsigned s = n->from * 31 + n->count;
    for (int i = 0; i < size; i++) s = s * 33 + (unsigned char)n->fill[i];
    return s;
}
static struct sockaddr_un at(const char *text, socklen_t *size) {
    struct sockaddr_un a = {AF_UNIX, ""};
    strcpy(a.sun_path + 1, text);
    *size = offsetof(struct sockaddr_un, sun_path) + 1 + strlen(text);
    return a;
}

static void letters(int type, int people, int each, int killed) {
    int p[2], end[2];
    socketpair(AF_UNIX, type, 0, p);
    if (pipe(end)) exit(1);
    pid_t who[64];
    for (int k = 0; k < people; k++) if (!(who[k] = fork())) {
        close(p[1]);
        srand(k + 1);
        for (int i = 0; killed || i < each; i++) {
            struct note n = {k, i, 0, ""};
            int size = rand() % 200;
            for (int j = 0; j < size; j++) n.fill[j] = (char)rand();
            n.sum = sum(&n, size);
            if (send(p[0], &n, offsetof(struct note, fill) + size, 0) < 0) _exit(1);
        }
        _exit(0);
    }
    close(p[0]);
    int seen[64] = {0}, wrong = 0, all = 0;
    while (killed ? all < each * people : type == SOCK_DGRAM ? all < each * people : 1) {
        struct note n;
        long r = recv(p[1], &n, sizeof n, 0);
        if (r <= 0) break;
        int size = (int)r - (int)offsetof(struct note, fill);
        if (size < 0 || n.from < 0 || n.from >= people || n.sum != sum(&n, size) || n.count != seen[n.from]) wrong++;
        else seen[n.from]++;
        all++;
        if (killed && all % 50 == 0 && all / 50 < people) kill(who[all / 50], SIGKILL);
    }
    if (killed) for (int k = 0; k < people; k++) kill(who[k], SIGKILL);
    for (int k = 0; k < people; k++) waitpid(who[k], 0, 0);
    const char *kind = type == SOCK_SEQPACKET ? "messages of a connection" : "messages";
    if (killed) printf("%d writers of %s, killed one by one: %d damaged or out of order\n", people, kind, wrong);
    else printf("%d writers of %s: %d of %d came, %d damaged or out of order\n", people, kind, all, each * people, wrong);
    bad += wrong + (!killed && all != each * people);
    fflush(stdout);
    close(p[1]); close(end[0]); close(end[1]);
}

static void echoes(int people, int each) {
    socklen_t size;
    struct sockaddr_un a = at("crowd", &size);
    int s = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK, 0);
    bind(s, (void *)&a, size);
    listen(s, 5);
    for (int k = 0; k < people; k++) if (!fork()) {
        for (int i = 0; i < each; i++) {
            int c = socket(AF_UNIX, SOCK_STREAM, 0);
            if (connect(c, (void *)&a, size)) _exit(1);
            char out[4000], in[4000];
            memset(out, k + i, sizeof out);
            if (write(c, out, sizeof out) != sizeof out) _exit(2);
            if (recv(c, in, sizeof in, MSG_WAITALL) != sizeof in) _exit(3);
            if (memcmp(in, out, sizeof in)) _exit(4);
            close(c);
        }
        _exit(0);
    }
    int e = epoll_create1(0), done = 0, wrong = 0, how, calls = 0;
    struct epoll_event v = {EPOLLIN, {.fd = s}}, w[8];
    epoll_ctl(e, EPOLL_CTL_ADD, s, &v);
    while (done < people) {
        int n = epoll_wait(e, w, 8, 20);
        for (int i = 0; i < n; i++) {
            if (w[i].data.fd == s) {
                int c;
                while ((c = accept4(s, 0, 0, SOCK_NONBLOCK)) >= 0) {
                    v.data.fd = c;
                    v.events = EPOLLIN | (c % 2 ? EPOLLET : 0);
                    epoll_ctl(e, EPOLL_CTL_ADD, c, &v);
                    calls++;
                }
                continue;
            }
            char b[1000];
            long r;
            while ((r = read(w[i].data.fd, b, sizeof b)) > 0) if (write(w[i].data.fd, b, r) != r) wrong++;
            if (!r) close(w[i].data.fd);
        }
        while (waitpid(-1, &how, WNOHANG) > 0) { done++; wrong += how != 0; if (how) printf("  a caller ended with %x\n", how); }
    }
    printf("%d callers: %d of %d calls answered, %d wrong\n", people, calls, people * each, wrong);
    bad += wrong + (calls != people * each);
    fflush(stdout);
    close(s);
    close(e);
}

static int two[2];
static void *writer(void *k) {
    char b[64];
    memset(b, (int)(long)k + 'a', sizeof b);
    for (int i = 0; i < 2000; i++) if (write(two[0], b, sizeof b) != sizeof b) return (void *)1;
    return 0;
}
static void threads(void) {
    socketpair(AF_UNIX, SOCK_STREAM, 0, two);
    pthread_t t[4];
    for (long k = 0; k < 4; k++) pthread_create(&t[k], 0, writer, (void *)k);
    long count[4] = {0}, all = 0;
    while (all < 4 * 2000 * 64) {
        char b[777];
        long r = read(two[1], b, sizeof b);
        for (long i = 0; i < r; i++) count[b[i] - 'a']++;
        all += r;
    }
    for (int k = 0; k < 4; k++) pthread_join(t[k], 0);
    int whole = 0;
    for (int k = 0; k < 4; k++) whole += count[k] == 2000 * 64;
    printf("4 threads at one socket: all bytes came from %d of them\n", whole);
    bad += whole != 4;
    close(two[0]);
    close(two[1]);
}

/* A file that goes from hand to hand, and handles that nobody takes. */
static void hands(void) {
    int before = open("/", O_RDONLY), p[2];
    close(before);
    for (int i = 0; i < 300; i++) {
        int q[2], back = -1;
        if (socketpair(AF_UNIX, SOCK_STREAM, 0, p) || pipe(q)) { printf("no room at %d\n", i); bad++; return; }
        char room[CMSG_SPACE(4)] = {0}, b;
        struct iovec v = {"x", 1};
        struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = room, .msg_controllen = sizeof room};
        struct cmsghdr *c = CMSG_FIRSTHDR(&m);
        c->cmsg_level = SOL_SOCKET; c->cmsg_type = SCM_RIGHTS; c->cmsg_len = CMSG_LEN(4);
        memcpy(CMSG_DATA(c), &q[1], 4);
        if (sendmsg(p[0], &m, 0) != 1) { printf("not sent at %d\n", i); bad++; return; }
        close(q[1]);
        if (i % 2) {
            v.iov_base = &b;
            if (recvmsg(p[1], &m, 0) != 1) { printf("not received\n"); bad++; }
            memcpy(&back, CMSG_DATA(c), 4);
            if (write(back, "y", 1) != 1 || read(q[0], &b, 1) != 1) { printf("wrong pipe\n"); bad++; }
            close(back);
        }
        close(p[0]);
        close(p[1]);
        if (read(q[0], &b, 1) != 0) { printf("the pipe did not end\n"); bad++; }
        close(q[0]);
    }
    int after = open("/", O_RDONLY);
    printf("300 files handed over: %d left open\n", after - before);
    bad += after != before;
    close(after);
}

int main(void) {
    letters(SOCK_SEQPACKET, 8, 400, 0);
    letters(SOCK_DGRAM, 8, 400, 0);
    letters(SOCK_SEQPACKET, 8, 200, 1);
    letters(SOCK_DGRAM, 8, 200, 1);
    echoes(8, 60);
    threads();
    hands();
    printf(bad ? "crowd: WRONG\n" : "crowd: all right\n");
    return bad != 0;
}
