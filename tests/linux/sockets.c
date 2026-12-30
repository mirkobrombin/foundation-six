/* SPDX-License-Identifier: MPL-2.0 */
/* Sockets between processes. Says what each request gives, so that two systems can be compared line by line. */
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
#include <sys/eventfd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/uio.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

static int step;
static void say(const char *what, long got) {
    int why = errno;
    printf("%3d %s: %ld%s%s\n", ++step, what, got, got < 0 ? " " : "", got < 0 ? strerrorname_np(why) : "");
    fflush(stdout);
}
#define DO(x) ({ errno = 0; long r_ = (x); say(#x, r_); r_; })
static void text(const char *what, const char *at, long size) {
    printf("%3d %s: [%.*s]\n", ++step, what, size < 0 ? 0 : (int)size, at);
    fflush(stdout);
}
static void head(const char *what) { printf("== %s\n", what); }
static int look(int fd) {
    struct pollfd p = {fd, POLLIN | POLLOUT | POLLRDHUP | POLLPRI, 0};
    poll(&p, 1, 0);
    return p.revents;
}
static struct sockaddr_un name(const char *path, socklen_t *size) {
    struct sockaddr_un a = {AF_UNIX, ""};
    size_t n = strlen(path);
    memcpy(a.sun_path, path, n);
    if (path[0] == '@') a.sun_path[0] = 0;
    *size = offsetof(struct sockaddr_un, sun_path) + n + (path[0] != '@');
    return a;
}
static int bound(int type, const char *path) {
    socklen_t n;
    struct sockaddr_un a = name(path, &n);
    int s = socket(AF_UNIX, type, 0);
    if (bind(s, (void *)&a, n)) perror("bind");
    return s;
}
static int reach(int s, const char *path) {
    socklen_t n;
    struct sockaddr_un a = name(path, &n);
    return connect(s, (void *)&a, n);
}
static void told(const char *what, struct sockaddr_un *a, socklen_t n) {
    printf("%3d %s: %d bytes", ++step, what, (int)n);
    if (n > 2) {
        printf(" family %d ", a->sun_family);
        for (int i = 0; i < (int)n - 2; i++) printf("%c", a->sun_path[i] ? a->sun_path[i] : '@');
    }
    printf("\n");
}
static long give(int s, const void *at, size_t size, const int *files, int count, int flags) {
    char room[CMSG_SPACE(sizeof(int) * 64)] = {0};
    struct iovec v = {(void *)at, size};
    struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1};
    if (count) {
        m.msg_control = room;
        m.msg_controllen = CMSG_SPACE(sizeof(int) * count);
        struct cmsghdr *c = CMSG_FIRSTHDR(&m);
        c->cmsg_level = SOL_SOCKET;
        c->cmsg_type = SCM_RIGHTS;
        c->cmsg_len = CMSG_LEN(sizeof(int) * count);
        memcpy(CMSG_DATA(c), files, sizeof(int) * count);
    }
    return sendmsg(s, &m, flags);
}
static int got[64], gots;
static long take(int s, void *at, size_t size, size_t control, int flags) {
    char room[1024] = {0};
    struct iovec v = {at, size};
    struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = control ? room : 0, .msg_controllen = control};
    errno = 0;
    long n = recvmsg(s, &m, flags);
    int why = errno;
    gots = 0;
    if (n >= 0) {
        printf("    flags %x control %zu\n", m.msg_flags, (size_t)m.msg_controllen);
        for (struct cmsghdr *c = CMSG_FIRSTHDR(&m); c; c = CMSG_NXTHDR(&m, c)) {
            if (c->cmsg_type == SCM_RIGHTS) {
                int k = (c->cmsg_len - CMSG_LEN(0)) / 4;
                for (int i = 0; i < k; i++) memcpy(&got[gots++], CMSG_DATA(c) + i * 4, 4);
                printf("    %d files\n", k);
            } else if (c->cmsg_type == SCM_CREDENTIALS) {
                struct ucred u;
                memcpy(&u, CMSG_DATA(c), sizeof u);
                printf("    from %s %d %d\n", !u.pid ? "nobody" : u.pid == getpid() ? "me" : u.pid == getppid() ? "my parent" : "another", u.uid == getuid() ? 0 : (int)u.uid, u.gid == getgid() ? 0 : (int)u.gid);
            }
        }
    }
    errno = why;
    return n;
}
static int pipes;
static void broken(int n) { (void)n; pipes++; }
static void rang(int n) { (void)n; }

static void streams(void) {
    int p[2];
    char b[256];
    head("a pair of streams");
    DO(socketpair(AF_UNIX, SOCK_STREAM, 0, p));
    DO(look(p[0]));
    DO(write(p[0], "hello", 5));
    DO(write(p[0], " world", 6));
    DO(look(p[1]));
    int n = 0;
    DO(ioctl(p[1], FIONREAD, &n));
    DO(n);
    text("peek", b, DO(recv(p[1], b, 8, MSG_PEEK)));
    text("read", b, DO(read(p[1], b, sizeof b)));
    DO(recv(p[1], b, sizeof b, MSG_DONTWAIT));
    DO(fcntl(p[1], F_SETFL, O_NONBLOCK));
    DO(read(p[1], b, sizeof b));
    struct iovec v[3] = {{"one ", 4}, {"", 0}, {"two", 3}};
    DO(writev(p[1], v, 3));
    char c[2], d[20];
    struct iovec w[2] = {{c, 2}, {d, 20}};
    DO(readv(p[0], w, 2));
    text("first", c, 2);
    text("second", d, 5);
    DO(shutdown(p[0], SHUT_WR));
    DO(look(p[0]));
    DO(look(p[1]));
    DO(read(p[1], b, 1));
    DO(send(p[0], "x", 1, MSG_NOSIGNAL));
    DO(write(p[0], "x", 1));
    DO(pipes);
    DO(write(p[1], "still", 5));
    text("read", b, DO(read(p[0], b, sizeof b)));
    DO(close(p[1]));
    DO(look(p[0]));
    DO(read(p[0], b, 1));
    DO(lseek(p[0], 0, SEEK_SET));
    DO(close(p[0]));
    head("the other side leaves with bytes unread");
    DO(socketpair(AF_UNIX, SOCK_STREAM, 0, p));
    DO(write(p[0], "lost", 4));
    DO(write(p[1], "kept", 4));
    DO(close(p[1]));
    DO(look(p[0]));
    text("read", b, DO(read(p[0], b, sizeof b)));
    DO(read(p[0], b, sizeof b));
    DO(read(p[0], b, sizeof b));
    DO(look(p[0]));
    DO(send(p[0], "x", 1, MSG_NOSIGNAL));
    close(p[0]);
    head("all of it");
    DO(socketpair(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK, 0, p));
    static char big[1 << 20];
    int full = 0;
    long sum = 0, r;
    while ((r = write(p[0], big, sizeof big)) > 0) sum += r;
    DO(errno == EAGAIN);
    full = look(p[0]);
    DO(full & POLLOUT);
    long back = 0;
    while ((r = read(p[1], big, sizeof big)) > 0) back += r;
    DO(sum == back);
    DO(look(p[0]));
    close(p[0]);
    close(p[1]);
    DO(socketpair(AF_UNIX, SOCK_STREAM, 0, p));
    pid_t child = fork();
    if (!child) {
        close(p[0]);
        for (int i = 0; i < 3 << 20;) {
            char part[1777];
            for (int k = 0; k < 1777; k++) part[k] = (char)((i + k) * 7 >> 3);
            int size = (3 << 20) - i < 1777 ? (3 << 20) - i : 1777;
            if (write(p[1], part, size) != size) _exit(1);
            i += size;
        }
        _exit(0);
    }
    close(p[1]);
    long at = 0, wrong = 0;
    while ((r = read(p[0], big, 5000)) > 0) {
        for (long k = 0; k < r; k++) wrong += big[k] != (char)((at + k) * 7 >> 3);
        at += r;
    }
    DO(at);
    DO(wrong);
    int how;
    waitpid(child, &how, 0);
    DO(how);
    close(p[0]);
    DO(socketpair(AF_UNIX, SOCK_STREAM, 0, p));
    child = fork();
    if (!child) {
        for (int i = 0; i < 4; i++) { write(p[1], "abcd", 4); usleep(20000); }
        _exit(0);
    }
    text("all", b, DO(recv(p[0], b, 14, MSG_WAITALL)));
    waitpid(child, &how, 0);
    struct timeval t = {0, 30000};
    DO(setsockopt(p[0], SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t));
    DO(read(p[0], b, 2));
    DO(read(p[0], b, 2));
    signal(SIGALRM, SIG_DFL);
    struct sigaction s = {.sa_handler = rang};
    sigaction(SIGALRM, &s, 0);
    t.tv_usec = 0;
    setsockopt(p[0], SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t);
    struct itimerval i = {{0, 0}, {0, 30000}};
    setitimer(ITIMER_REAL, &i, 0);
    DO(read(p[0], b, 2));
    close(p[0]);
    close(p[1]);
}

static void messages(void) {
    int p[2];
    char b[256];
    head("messages with a connection");
    DO(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, p));
    DO(send(p[0], "first", 5, 0));
    DO(send(p[0], "", 0, 0));
    DO(send(p[0], "second", 6, 0));
    int n = 0;
    ioctl(p[1], FIONREAD, &n);
    text("short", b, DO(take(p[1], b, 3, 0, 0)));
    DO(recv(p[1], b, sizeof b, 0));
    DO(recv(p[1], b, 2, MSG_TRUNC | MSG_PEEK));
    text("whole", b, DO(recv(p[1], b, sizeof b, 0)));
    DO(recv(p[1], b, sizeof b, MSG_DONTWAIT));
    static char big[300000];
    DO(send(p[0], big, sizeof big, 0));
    DO(close(p[0]));
    DO(look(p[1]));
    DO(recv(p[1], b, sizeof b, 0));
    DO(send(p[1], "x", 1, 0));
    DO(pipes);
    close(p[1]);
    head("messages without one");
    DO(socketpair(AF_UNIX, SOCK_DGRAM, 0, p));
    DO(look(p[0]));
    DO(send(p[0], "one", 3, 0));
    DO(send(p[0], "", 0, 0));
    DO(send(p[0], "three", 5, 0));
    DO(ioctl(p[1], FIONREAD, &n));
    DO(n);
    text("one", b, DO(recv(p[1], b, sizeof b, 0)));
    DO(recv(p[1], b, sizeof b, 0));
    text("short", b, DO(take(p[1], b, 2, 0, 0)));
    DO(recv(p[1], b, sizeof b, MSG_DONTWAIT));
    DO(close(p[0]));
    DO(look(p[1]));
    DO(recv(p[1], b, sizeof b, MSG_DONTWAIT));
    DO(send(p[1], "x", 1, 0));
    DO(send(p[1], "x", 1, 0));
    DO(pipes);
    close(p[1]);
    head("messages to names");
    unlink("/tmp/a.sock");
    unlink("/tmp/b.sock");
    int a = bound(SOCK_DGRAM, "/tmp/a.sock"), c = bound(SOCK_DGRAM, "@second"), d = socket(AF_UNIX, SOCK_DGRAM, 0);
    struct sockaddr_un from;
    socklen_t size;
    struct sockaddr_un to = name("/tmp/a.sock", &size);
    DO(sendto(c, "from c", 6, 0, (void *)&to, size));
    DO(sendto(d, "from d", 6, 0, (void *)&to, size));
    DO(send(d, "x", 1, 0));
    for (int i = 0; i < 2; i++) {
        size = sizeof from;
        memset(&from, 0, sizeof from);
        text("came", b, DO(recvfrom(a, b, sizeof b, 0, (void *)&from, &size)));
        told("from", &from, size);
    }
    to = name("@second", &size);
    DO(sendto(a, "back", 4, 0, (void *)&to, size));
    size = sizeof from;
    text("came", b, DO(recvfrom(c, b, sizeof b, 0, (void *)&from, &size)));
    told("from", &from, size);
    DO(reach(d, "/tmp/a.sock"));
    DO(send(d, "joined", 6, 0));
    text("came", b, DO(recv(a, b, sizeof b, 0)));
    size = sizeof from;
    DO(getpeername(d, (void *)&from, &size));
    told("peer", &from, size);
    DO(reach(a, "@second"));
    DO(send(d, "no", 2, 0));
    DO(send(a, "yes", 3, 0));
    text("came", b, DO(recv(c, b, sizeof b, 0)));
    to = name("/tmp/none", &size);
    DO(sendto(d, "x", 1, 0, (void *)&to, size));
    to = name("@none", &size);
    DO(sendto(d, "x", 1, 0, (void *)&to, size));
    struct sockaddr none = {AF_UNSPEC, ""};
    DO(connect(d, &none, sizeof none));
    DO(send(d, "x", 1, 0));
    DO(listen(d, 1));
    DO(accept(d, 0, 0));
    close(a);
    close(c);
    DO(reach(d, "/tmp/a.sock"));
    close(d);
    unlink("/tmp/a.sock");
}

static void names(void) {
    char b[256];
    struct sockaddr_un a;
    socklen_t size;
    head("names");
    unlink("/tmp/s.sock");
    DO(socket(AF_UNIX, SOCK_RDM, 0));
    DO(socket(AF_UNIX, SOCK_STREAM, 5));
    DO(socket(77, SOCK_STREAM, 0));
    int s = socket(AF_UNIX, SOCK_STREAM, 0), t = socket(AF_UNIX, SOCK_STREAM, 0);
    DO(look(s));
    DO(read(s, b, 1));
    DO(write(s, b, 1));
    size = sizeof a;
    DO(getsockname(s, (void *)&a, &size));
    told("no name", &a, size);
    DO(getpeername(s, (void *)&a, &size));
    DO(listen(s, 3));
    a = name("/tmp/s.sock", &size);
    umask(022);
    DO(bind(s, (void *)&a, size));
    DO(bind(s, (void *)&a, size));
    DO(bind(t, (void *)&a, size));
    struct stat st;
    DO(stat("/tmp/s.sock", &st));
    printf("    mode %o\n", st.st_mode);
    fstat(s, &st);
    printf("    mode %o\n", st.st_mode);
    DO(open("/tmp/s.sock", O_RDWR));
    DO(reach(t, "/tmp/s.sock"));
    DO(accept(s, 0, 0));
    DO(listen(s, 3));
    DO(fcntl(s, F_SETFL, O_NONBLOCK));
    DO(accept(s, 0, 0));
    DO(look(s));
    DO(reach(t, "/tmp/s.sock"));
    DO(look(s));
    DO(look(t));
    DO(reach(t, "/tmp/s.sock"));
    DO(write(t, "early", 5));
    size = sizeof a;
    int c = accept4(s, (void *)&a, &size, SOCK_CLOEXEC | SOCK_NONBLOCK);
    DO(c >= 0);
    told("came", &a, size);
    DO(fcntl(c, F_GETFD));
    DO(fcntl(c, F_GETFL));
    text("early", b, DO(read(c, b, sizeof b)));
    size = sizeof a;
    DO(getsockname(c, (void *)&a, &size));
    told("own", &a, size);
    size = 7;
    memset(&a, 0, sizeof a);
    DO(getpeername(t, (void *)&a, &size));
    told("peer", &a, size);
    struct ucred u;
    size = sizeof u;
    DO(getsockopt(t, SOL_SOCKET, SO_PEERCRED, &u, &size));
    printf("    %d %d %d %d\n", u.pid == getpid(), u.uid == getuid(), u.gid == getgid(), (int)size);
    int v = 0;
    size = sizeof v;
    DO(getsockopt(s, SOL_SOCKET, SO_ACCEPTCONN, &v, &size));
    DO(v);
    DO(getsockopt(s, SOL_SOCKET, SO_TYPE, &v, &size));
    DO(v);
    DO(getsockopt(s, SOL_SOCKET, SO_DOMAIN, &v, &size));
    DO(v);
    DO(getsockopt(s, SOL_SOCKET, SO_ERROR, &v, &size));
    DO(v);
    DO(getsockopt(s, SOL_SOCKET, SO_SNDBUF, &v, &size));
    DO(v);
    DO(getsockopt(s, SOL_SOCKET, 200, &v, &size));
    DO(setsockopt(s, 6, 1, &v, sizeof v));
    DO(getsockopt(0, SOL_SOCKET, SO_TYPE, &v, &size));
    DO(getsockopt(99, SOL_SOCKET, SO_TYPE, &v, &size));
    close(t);
    DO(read(c, b, 1));
    close(c);
    t = socket(AF_UNIX, SOCK_STREAM, 0);
    DO(reach(t, "/tmp/none"));
    DO(reach(t, "/etc"));
    DO(reach(t, "@nobody"));
    int g = socket(AF_UNIX, SOCK_DGRAM, 0);
    DO(reach(g, "/tmp/s.sock"));
    close(g);
    DO(rename("/tmp/s.sock", "/tmp/moved.sock"));
    DO(reach(t, "/tmp/s.sock"));
    DO(symlink("moved.sock", "/tmp/link.sock"));
    DO(chdir("/tmp"));
    DO(reach(t, "link.sock"));
    close(t);
    t = socket(AF_UNIX, SOCK_STREAM, 0);
    DO(shutdown(s, SHUT_RD));
    DO(fcntl(s, F_SETFL, 0));
    c = accept(s, 0, 0);
    DO(c >= 0);
    close(c);
    close(s);
    DO(reach(t, "/tmp/moved.sock"));
    DO(unlink("/tmp/moved.sock"));
    DO(unlink("/tmp/link.sock"));
    DO(chdir("/"));
    close(t);
    head("names that are no files");
    s = bound(SOCK_STREAM, "@six-test");
    size = sizeof a;
    getsockname(s, (void *)&a, &size);
    told("own", &a, size);
    t = socket(AF_UNIX, SOCK_STREAM, 0);
    a = name("@six-test", &size);
    DO(bind(t, (void *)&a, size));
    DO(bind(t, (void *)&a, 2));
    size = sizeof a;
    getsockname(t, (void *)&a, &size);
    DO(size);
    DO(a.sun_path[0]);
    listen(s, 1);
    int waits[4];
    for (int i = 0; i < 4; i++) {
        waits[i] = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK, 0);
        DO(reach(waits[i], "@six-test"));
    }
    close(s);
    DO(look(waits[0]));
    DO(read(waits[0], b, 1));
    s = bound(SOCK_STREAM, "@six-test");
    listen(s, 0);
    pid_t child = fork();
    if (!child) {
        int one = socket(AF_UNIX, SOCK_STREAM, 0), two = socket(AF_UNIX, SOCK_STREAM, 0);
        _exit(reach(one, "@six-test") | reach(two, "@six-test") | (write(two, "2", 1) != 1) | (read(one, b, 1) != 1));
    }
    int x = accept(s, 0, 0), y = accept(s, 0, 0);
    DO(read(y, b, 1));
    DO(write(x, "1", 1));
    int how;
    waitpid(child, &how, 0);
    DO(how);
    for (int i = 0; i < 4; i++) close(waits[i]);
    close(x);
    close(y);
    close(s);
    close(t);
}

static void gifts(int type) {
    int p[2], q[2];
    char b[256];
    head(type == SOCK_STREAM ? "files along a stream" : type == SOCK_DGRAM ? "files along messages" : "files along messages with a connection");
    DO(socketpair(AF_UNIX, type, 0, p));
    int file = open("/tmp/gift", O_RDWR | O_CREAT | O_TRUNC, 0644);
    write(file, "0123456789", 10);
    lseek(file, 2, SEEK_SET);
    DO(give(p[0], "a", 1, &file, 1, 0));
    DO(give(p[0], "b", 1, 0, 0, 0));
    DO(give(p[0], "c", 1, 0, 0, 0));
    text("with a file", b, DO(take(p[1], b, sizeof b, 256, 0)));
    if (gots) {
        DO(fcntl(got[0], F_GETFD));
        text("bytes", b, DO(read(got[0], b, 3)));
        DO(lseek(file, 0, SEEK_CUR));
        DO(write(file, "FILE", 4));
        DO(pread(got[0], b, 10, 0));
        text("bytes", b, 10);
        close(got[0]);
    }
    text("rest", b, DO(take(p[1], b, sizeof b, 256, 0)));
    if (type != SOCK_STREAM) DO(take(p[1], b, sizeof b, 256, 0));
    DO(pipe(q));
    int three[3] = {q[0], q[1], file};
    DO(give(p[0], "pipe", 4, three, 3, 0));
    close(q[0]);
    close(q[1]);
    DO(take(p[1], b, sizeof b, 256, MSG_PEEK));
    for (int i = 0; i < gots; i++) close(got[i]);
    text("pipe", b, DO(take(p[1], b, 2, 256, MSG_CMSG_CLOEXEC)));
    if (gots == 3) {
        DO(fcntl(got[0], F_GETFD));
        DO(write(got[1], "through", 7));
        text("through", b, DO(read(got[0], b, sizeof b)));
        close(got[1]);
        DO(read(got[0], b, sizeof b));
        close(got[0]);
        close(got[2]);
    }
    if (type == SOCK_STREAM) DO(take(p[1], b, sizeof b, 256, 0));
    DO(give(p[0], "less", 4, three + 2, 1, 0));
    text("no room", b, DO(take(p[1], b, sizeof b, 0, 0)));
    int two[2] = {file, file};
    DO(give(p[0], "some", 4, two, 2, 0));
    text("room for one", b, DO(take(p[1], b, sizeof b, CMSG_LEN(4), 0)));
    if (gots) close(got[0]);
    int bad = 77;
    DO(give(p[0], "bad", 3, &bad, 1, 0));
    DO(pipe(q));
    DO(give(p[0], "end", 3, &q[1], 1, 0));
    close(q[1]);
    close(p[0]);
    close(p[1]);
    DO(read(q[0], b, 1));
    close(q[0]);
    head("what a file still is on the other side");
    DO(socketpair(AF_UNIX, type, 0, p));
    int r[2];
    socketpair(AF_UNIX, SOCK_STREAM, 0, r);
    int event = eventfd(5, EFD_NONBLOCK), memory = memfd_create("gift", MFD_ALLOW_SEALING);
    ftruncate(memory, 8192);
    char *shown = mmap(0, 8192, PROT_READ | PROT_WRITE, MAP_SHARED, memory, 0);
    int folder = open("/tmp", O_RDONLY | O_DIRECTORY);
    pid_t child = fork();
    if (!child) {
        close(p[0]);
        close(r[0]);
        close(r[1]);
        printf("    child\n");
        text("all", b, DO(take(p[1], b, sizeof b, 256, 0)));
        if (gots != 4) _exit(9);
        DO(write(got[0], "to the parent", 13));
        eventfd_t v = 0;
        DO(eventfd_read(got[1], &v));
        DO(v);
        DO(eventfd_read(got[1], &v));
        DO(eventfd_write(got[1], 9));
        char *mine = mmap(0, 8192, PROT_READ | PROT_WRITE, MAP_SHARED, got[2], 0);
        text("memory", mine + 5000, 6);
        strcpy(mine + 100, "answer");
        DO(fcntl(got[2], F_GET_SEALS));
        DO(faccessat(got[3], "gift", R_OK, 0));
        DO(openat(got[3], "gift", O_RDONLY) >= 0);
        DO(fcntl(got[0], F_SETFL, O_NONBLOCK));
        fflush(stdout);
        pid_t deep = fork();
        if (!deep) {
            DO(write(got[0], "deeper", 6));
            DO(give(p[1], "again", 5, &got[2], 1, 0));
            fflush(stdout);
            _exit(0);
        }
        waitpid(deep, 0, 0);
        _exit(3);
    }
    strcpy(shown + 5000, "shared");
    int four[4] = {r[1], event, memory, folder};
    fflush(stdout);
    long sent = give(p[0], "four", 4, four, 4, 0);
    int how;
    waitpid(child, &how, 0);
    step = 1000;
    DO(sent);
    DO(how);
    text("from it", b, DO(read(r[0], b, sizeof b)));
    text("memory", shown + 100, 6);
    eventfd_t v = 0;
    DO(eventfd_read(event, &v));
    DO(v);
    DO(fcntl(r[1], F_GETFL));
    text("again", b, DO(take(p[0], b, sizeof b, 256, 0)));
    if (gots) {
        char *mine = mmap(0, 8192, PROT_READ, MAP_SHARED, got[0], 0);
        text("memory", mine + 100, 6);
        munmap(mine, 8192);
        close(got[0]);
    }
    munmap(shown, 8192);
    for (int i = 0; i < 4; i++) close(four[i]);
    DO(read(r[0], b, 1));
    close(r[0]);
    close(p[0]);
    close(p[1]);
    close(file);
    unlink("/tmp/gift");
    step = 0;
}

static void who(int type) {
    int p[2], on = 1;
    char b[64];
    head("who sends it");
    socketpair(AF_UNIX, type, 0, p);
    DO(write(p[0], "before", 6));
    DO(setsockopt(p[1], SOL_SOCKET, SO_PASSCRED, &on, sizeof on));
    DO(write(p[0], "after", 5));
    text("it", b, DO(take(p[1], b, sizeof b, 256, 0)));
    if (type != SOCK_STREAM) DO(take(p[1], b, sizeof b, 256, 0));
    else if (look(p[1]) & POLLIN) DO(take(p[1], b, sizeof b, 256, 0));
    DO(write(p[0], "mine", 4));
    pid_t child = fork();
    if (!child) _exit(write(p[0], "child", 5) != 5);
    int how;
    waitpid(child, &how, 0);
    text("it", b, DO(take(p[1], b, sizeof b, 256, 0)));
    text("it", b, DO(take(p[1], b, sizeof b, 256, 0)));
    DO(write(p[0], "cut", 3));
    DO(take(p[1], b, sizeof b, 20, 0));
    DO(write(p[0], "plain", 5));
    DO(read(p[1], b, sizeof b));
    close(p[0]);
    close(p[1]);
}

static void *later(void *at) {
    usleep(30000);
    long n = write(*(int *)at, "!", 1);
    return (void *)n;
}

static void events(void) {
    int p[2], q[2];
    char b[64];
    head("waiting for several");
    socketpair(AF_UNIX, SOCK_STREAM, 0, p);
    socketpair(AF_UNIX, SOCK_DGRAM, 0, q);
    int e = epoll_create1(0);
    struct epoll_event v = {EPOLLIN | EPOLLRDHUP, {.u32 = 1}}, w[4];
    DO(epoll_ctl(e, EPOLL_CTL_ADD, p[0], &v));
    v.data.u32 = 2;
    v.events = EPOLLIN | EPOLLET;
    DO(epoll_ctl(e, EPOLL_CTL_ADD, q[0], &v));
    DO(epoll_wait(e, w, 4, 0));
    pthread_t t;
    pthread_create(&t, 0, later, &p[1]);
    DO(epoll_wait(e, w, 4, 2000));
    DO(w[0].events);
    DO(w[0].data.u32);
    pthread_join(t, 0);
    DO(epoll_wait(e, w, 4, 0));
    read(p[0], b, 1);
    pthread_create(&t, 0, later, &q[1]);
    DO(epoll_wait(e, w, 4, 2000));
    DO(w[0].data.u32);
    pthread_join(t, 0);
    DO(epoll_wait(e, w, 4, 0));
    DO(write(q[1], "?", 1));
    DO(epoll_wait(e, w, 4, 0));
    DO(epoll_wait(e, w, 4, 0));
    DO(shutdown(p[1], SHUT_WR));
    DO(epoll_wait(e, w, 4, 0));
    DO(w[0].events);
    pid_t child = fork();
    if (!child) {
        close(p[0]);
        usleep(30000);
        _exit(0);
    }
    close(p[1]);
    v.events = 0;
    DO(epoll_ctl(e, EPOLL_CTL_MOD, p[0], &v));
    DO(epoll_wait(e, w, 4, 2000));
    DO(w[0].events);
    waitpid(child, 0, 0);
    fd_set in, out;
    FD_ZERO(&in);
    FD_ZERO(&out);
    FD_SET(p[0], &in);
    FD_SET(q[0], &out);
    DO(select(64, &in, &out, 0, 0));
    int s = bound(SOCK_STREAM, "@events");
    listen(s, 4);
    struct pollfd l = {s, POLLIN, 0};
    child = fork();
    if (!child) {
        usleep(30000);
        int c = socket(AF_UNIX, SOCK_STREAM, 0);
        _exit(reach(c, "@events") | (read(c, b, 1) != 1));
    }
    DO(poll(&l, 1, 2000));
    DO(l.revents);
    int c = accept(s, 0, 0);
    DO(write(c, "x", 1));
    int how;
    waitpid(child, &how, 0);
    DO(how);
    int fresh = 0;
    for (int k = 0; k < 100; k++) {
        child = fork();
        if (!child) {
            c = bound(SOCK_STREAM, "@again");
            _exit(listen(c, 1) != 0);
        }
        waitpid(child, &how, 0);
        fresh += how != 0;
    }
    DO(fresh);
    struct mmsghdr m[3] = {0};
    struct iovec i[3] = {{"1", 1}, {"22", 2}, {"333", 3}};
    for (int k = 0; k < 3; k++) { m[k].msg_hdr.msg_iov = &i[k]; m[k].msg_hdr.msg_iovlen = 1; }
    while (recv(q[0], b, 64, MSG_DONTWAIT) > 0) {}
    DO(sendmmsg(q[1], m, 3, 0));
    DO(m[2].msg_len);
    char r[3][8];
    for (int k = 0; k < 3; k++) { i[k].iov_base = r[k]; i[k].iov_len = 8; }
    DO(recvmmsg(q[0], m, 3, MSG_WAITFORONE, 0));
    DO(m[1].msg_len);
    DO(send(q[0], (void *)8, 5, 0));
    DO(recv(q[0], b, 64, MSG_DONTWAIT));
    DO(send(q[1], "ok", 2, 0));
    DO(recv(q[0], (void *)8, 5, 0));
    DO(write(p[0], (void *)8, 5));
    DO(write(q[1], "after", 5));
}

int main(void) {
    struct sigaction s = {.sa_handler = broken};
    sigaction(SIGPIPE, &s, 0);
    streams();
    messages();
    names();
    gifts(SOCK_STREAM);
    gifts(SOCK_DGRAM);
    gifts(SOCK_SEQPACKET);
    who(SOCK_STREAM);
    who(SOCK_DGRAM);
    events();
    printf("done\n");
    return 0;
}
