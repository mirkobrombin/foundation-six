// SPDX-License-Identifier: MPL-2.0
// Watches files with inotify, and says every event as it comes. Linux and SIX have to say the same.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/inotify.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static int news;
static unsigned cookies[64];
static int seen;

static const struct { unsigned bit; const char *name; } names[] = {
    {IN_ACCESS, "access"}, {IN_MODIFY, "modify"}, {IN_ATTRIB, "attrib"}, {IN_CLOSE_WRITE, "close-write"},
    {IN_CLOSE_NOWRITE, "close"}, {IN_OPEN, "open"}, {IN_MOVED_FROM, "from"}, {IN_MOVED_TO, "to"},
    {IN_CREATE, "create"}, {IN_DELETE, "delete"}, {IN_DELETE_SELF, "delete-self"}, {IN_MOVE_SELF, "move-self"},
    {IN_UNMOUNT, "unmount"}, {IN_Q_OVERFLOW, "overflow"}, {IN_IGNORED, "ignored"}, {IN_ISDIR, "folder"}};

// Cookies are other numbers each time, so only their order counts.
static int cookie(unsigned value) {
    if (!value) return 0;
    for (int i = 0; i < seen; i++) if (cookies[i] == value) return i + 1;
    if (seen == 64) seen = 0;
    cookies[seen++] = value;
    return seen;
}

static int tell(int from, const char *what) {
    static char room[1 << 17] __attribute__((aligned(8)));
    int count = 0;
    printf("%s:\n", what);
    for (;;) {
        ssize_t size = read(from, room, sizeof room);
        if (size < 0) {
            if (errno != EAGAIN) printf("  read: %s\n", strerror(errno));
            break;
        }
        for (char *at = room; at < room + size;) {
            struct inotify_event *event = (void *)at;
            printf("  %d", event->wd);
            for (unsigned i = 0; i < sizeof names / sizeof *names; i++) if (event->mask & names[i].bit) printf(" %s", names[i].name);
            if (event->cookie) printf(" #%d", cookie(event->cookie));
            if (event->len) printf(" %s (%u)", event->name, event->len);
            printf("\n");
            at += sizeof *event + event->len;
            count++;
        }
    }
    fflush(stdout);
    return count;
}

static void put(const char *name, const char *text, int flags) {
    int file = open(name, flags, 0644);
    if (file < 0) { printf("%s: %s\n", name, strerror(errno)); return; }
    if (*text && write(file, text, strlen(text)) < 0) perror("write");
    close(file);
}

static void get(const char *name) {
    char room[64];
    int file = open(name, O_RDONLY);
    while (read(file, room, sizeof room) > 0) {}
    close(file);
}

static void said(const char *what, long value) { printf("%s: %ld %s\n", what, value, value < 0 ? strerror(errno) : ""); }

static int child(void (*work)(void)) {
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) { work(); _exit(0); }
    int status;
    waitpid(pid, &status, 0);
    return status;
}

static void writes_and_dies(void) {
    int file = open("d/killed", O_WRONLY | O_CREAT, 0644);
    if (write(file, "x", 1) < 0) perror("write");
    kill(getpid(), SIGKILL);
}

static int shared;
static void closes(void) { close(shared); }

static void folders(void) {
    int d = inotify_add_watch(news, "d", IN_ALL_EVENTS);
    said("folder", d);
    tell(news, "nothing yet");
    put("d/a", "one", O_WRONLY | O_CREAT);
    tell(news, "a new file");
    put("d/a", "", O_WRONLY | O_CREAT);
    tell(news, "the same, without a byte");
    put("d/a", "two", O_WRONLY | O_CREAT | O_TRUNC);
    tell(news, "cut and written");
    put("d/a", "", O_WRONLY | O_TRUNC);
    put("d/a", "", O_WRONLY | O_TRUNC);
    tell(news, "cut twice");
    put("d/a", "three", O_WRONLY | O_APPEND);
    get("d/a");
    tell(news, "written and read");
    int file = open("d/a", O_RDWR);
    char letter;
    for (int i = 0; i < 3; i++) if (pread(file, &letter, 1, i) != 1) perror("pread");
    for (int i = 0; i < 3; i++) if (pwrite(file, "z", 1, i) != 1) perror("pwrite");
    if (pread(file, &letter, 1, 100) != 0) perror("pread");
    if (ftruncate(file, 2)) perror("ftruncate");
    if (fchmod(file, 0600)) perror("fchmod");
    int other = dup(file);
    close(file);
    tell(news, "places, size, and mode");
    close(other);
    tell(news, "the last number closes it");
    chmod("d/a", 0644);
    chown("d/a", 0, 0);
    struct timespec times[2] = {{5, 0}, {6, 0}};
    utimensat(AT_FDCWD, "d/a", times, 0);
    times[0].tv_nsec = UTIME_OMIT;
    utimensat(AT_FDCWD, "d/a", times, 0);
    truncate("d/a", 1);
    truncate("d/a", 1);
    tell(news, "what is known about it");
    rename("d/a", "d/b");
    rename("d/b", "e/b");
    rename("e/b", "d/c");
    tell(news, "other names");
    link("d/c", "d/link");
    symlink("c", "d/soft");
    mkfifo("d/pipe", 0600);
    mkdir("d/in", 0755);
    tell(news, "links and folders");
    put("d/in/deep", "deep", O_WRONLY | O_CREAT);
    DIR *folder = opendir("d/in");
    while (readdir(folder)) {}
    closedir(folder);
    chmod("d/in", 0700);
    tell(news, "one folder further");
    unlink("d/in/deep");
    rmdir("d/in");
    unlink("d/link");
    unlink("d/soft");
    unlink("d/pipe");
    tell(news, "all gone");
    file = open("d/open", O_RDWR | O_CREAT, 0644);
    unlink("d/open");
    if (write(file, "x", 1) != 1) perror("write");
    tell(news, "gone and still open");
    close(file);
    tell(news, "closed at last");
    folder = opendir("d");
    while (readdir(folder)) {}
    closedir(folder);
    tell(news, "the folder itself");
    child(writes_and_dies);
    tell(news, "whoever wrote was killed");
    shared = open("d/both", O_WRONLY | O_CREAT, 0644);
    child(closes);
    tell(news, "another process closed its number");
    close(shared);
    tell(news, "and this one too");
    said("away", inotify_rm_watch(news, d));
    put("d/c", "", O_WRONLY);
    tell(news, "no more news");
    said("away again", inotify_rm_watch(news, d));
}

static void files(void) {
    put("f", "text", O_WRONLY | O_CREAT);
    int f = inotify_add_watch(news, "f", IN_ALL_EVENTS);
    said("file", f);
    said("the same file", inotify_add_watch(news, "f", IN_ALL_EVENTS));
    get("f");
    put("f", "more", O_WRONLY);
    tell(news, "a file");
    int d = inotify_add_watch(news, ".", IN_ALL_EVENTS);
    get("f");
    chmod("f", 0600);
    tell(news, "a file and its folder");
    link("f", "g");
    unlink("f");
    tell(news, "another name");
    rename("g", "f");
    put("h", "new", O_WRONLY | O_CREAT);
    rename("h", "f");
    tell(news, "replaced");
    f = inotify_add_watch(news, "f", IN_ALL_EVENTS);
    said("the new one", f);
    int file = open("f", O_RDONLY);
    unlink("f");
    tell(news, "gone and still open");
    char letter;
    if (read(file, &letter, 1) != 1) perror("read");
    close(file);
    tell(news, "closed at last");
    inotify_rm_watch(news, d);
    tell(news, "only the word that it is over");
    mkdir("m", 0755);
    int m = inotify_add_watch(news, "m", IN_ALL_EVENTS);
    rename("m", "n");
    rmdir("n");
    said("a folder", m);
    tell(news, "a folder that moves and goes");
}

static void wishes(void) {
    put("w", "", O_WRONLY | O_CREAT);
    symlink("w", "s");
    int w = inotify_add_watch(news, "w", IN_MODIFY);
    put("w", "x", O_WRONLY);
    tell(news, "only one kind");
    said("more", inotify_add_watch(news, "w", IN_OPEN | IN_MASK_ADD) == w);
    put("w", "x", O_WRONLY);
    tell(news, "two kinds");
    said("another", inotify_add_watch(news, "w", IN_CLOSE) == w);
    put("w", "x", O_WRONLY);
    tell(news, "only the last kind");
    said("a new one", inotify_add_watch(news, "w", IN_OPEN | IN_MASK_CREATE));
    said("through a link", inotify_add_watch(news, "s", IN_OPEN) == w);
    int s = inotify_add_watch(news, "s", IN_ALL_EVENTS | IN_DONT_FOLLOW);
    said("the link itself", s != w);
    unlink("s");
    tell(news, "a link");
    said("once", inotify_add_watch(news, "w", IN_OPEN | IN_ONESHOT) == w);
    get("w");
    get("w");
    tell(news, "once");
    said("no folder", inotify_add_watch(news, "w", IN_OPEN | IN_ONLYDIR));
    said("nothing there", inotify_add_watch(news, "nothing", IN_OPEN));
    said("no name", inotify_add_watch(news, "", IN_OPEN));
    said("no kind", inotify_add_watch(news, "w", 0));
    said("no kind but a wish", inotify_add_watch(news, "w", IN_ONESHOT));
    said("both", inotify_add_watch(news, "w", IN_OPEN | IN_MASK_ADD | IN_MASK_CREATE));
    int file = open("w", O_RDONLY);
    said("no news file", inotify_add_watch(file, "w", IN_OPEN));
    said("no news file either", inotify_rm_watch(file, 1));
    close(file);
    said("no number", inotify_add_watch(999, "w", IN_OPEN));
    said("wrong wish", inotify_init1(1));
    mkdir("x", 0755);
    int x = inotify_add_watch(news, "x", IN_MODIFY | IN_CLOSE | IN_EXCL_UNLINK);
    file = open("x/y", O_RDWR | O_CREAT, 0644);
    if (write(file, "x", 1) != 1) perror("write");
    unlink("x/y");
    if (write(file, "x", 1) != 1) perror("write");
    close(file);
    tell(news, "nothing about files without a name");
    inotify_rm_watch(news, x);
    tell(news, "end");
}

static void reads(void) {
    char room[4096];
    int size = 0;
    mkdir("r", 0755);
    int r = inotify_add_watch(news, "r", IN_CREATE | IN_DELETE);
    put("r/a", "", O_WRONLY | O_CREAT);
    put("r/a-name-of-more-than-sixteen-letters", "", O_WRONLY | O_CREAT);
    ioctl(news, FIONREAD, &size);
    printf("waiting: %d\n", size);
    said("too small", read(news, room, 16));
    said("one", read(news, room, 40));
    ioctl(news, FIONREAD, &size);
    printf("waiting: %d\n", size);
    said("write", write(news, room, 16));
    said("seek", lseek(news, 0, SEEK_CUR));
    struct stat about;
    fstat(news, &about);
    printf("mode %o size %ld\n", about.st_mode, (long)about.st_size);
    struct pollfd wait = {news, POLLIN | POLLOUT, 0};
    printf("poll %d %x\n", poll(&wait, 1, 0), wait.revents);
    said("the rest", read(news, room, sizeof room));
    printf("poll %d %x\n", poll(&wait, 1, 0), wait.revents);
    int set = epoll_create1(0);
    struct epoll_event event = {EPOLLIN | EPOLLET, {.fd = 7}};
    epoll_ctl(set, EPOLL_CTL_ADD, news, &event);
    said("epoll", epoll_wait(set, &event, 1, 0));
    unlink("r/a");
    said("epoll", epoll_wait(set, &event, 1, 1000));
    said("epoll", epoll_wait(set, &event, 1, 0));
    close(set);
    tell(news, "gone");
    // Somebody waits, and another process does something.
    int waits = inotify_init1(IN_CLOEXEC);
    said("flags", fcntl(waits, F_GETFL));
    said("waits", inotify_add_watch(waits, "r", IN_CREATE));
    if (!fork()) {
        usleep(50000);
        put("r/late", "", O_WRONLY | O_CREAT);
        _exit(0);
    }
    said("came", read(waits, room, sizeof room));
    wait4(-1, 0, 0, 0);
    // The other process reads from the same queue, also when it got it through a socket.
    put("r/fork", "", O_WRONLY | O_CREAT);
    fflush(stdout);
    if (!fork()) {
        said("child", read(waits, room, sizeof room));
        exit(0);
    }
    wait4(-1, 0, 0, 0);
    int both[2];
    socketpair(AF_UNIX, SOCK_STREAM, 0, both);
    char control[CMSG_SPACE(sizeof(int))] = {0};
    struct iovec piece = {room, 1};
    struct msghdr message = {.msg_iov = &piece, .msg_iovlen = 1, .msg_control = control, .msg_controllen = sizeof control};
    struct cmsghdr *head = CMSG_FIRSTHDR(&message);
    *head = (struct cmsghdr){CMSG_LEN(sizeof(int)), SOL_SOCKET, SCM_RIGHTS};
    memcpy(CMSG_DATA(head), &waits, sizeof(int));
    said("sent", sendmsg(both[0], &message, 0));
    close(waits);
    said("got", recvmsg(both[1], &message, 0));
    memcpy(&waits, CMSG_DATA(CMSG_FIRSTHDR(&message)), sizeof(int));
    put("r/sent", "", O_WRONLY | O_CREAT);
    said("through a socket", read(waits, room, sizeof room));
    close(waits);
    inotify_rm_watch(news, r);
    tell(news, "end");
}

static void many(void) {
    char name[64];
    mkdir("many", 0755);
    int d = inotify_add_watch(news, "many", IN_CREATE | IN_MODIFY);
    int file = open("many/one", O_WRONLY | O_CREAT, 0644);
    for (int i = 0; i < 1000; i++) if (write(file, "x", 1) != 1) perror("write");
    close(file);
    tell(news, "a thousand times the same");
    for (int i = 0; i < 1000; i++) {
        snprintf(name, sizeof name, "many/%d", i);
        put(name, "", O_WRONLY | O_CREAT);
    }
    static char room[1 << 16];
    int count = 0, good = 1;
    ssize_t size;
    while ((size = read(news, room, sizeof room)) > 0)
        for (char *at = room; at < room + size; count++) {
            struct inotify_event *event = (void *)at;
            snprintf(name, sizeof name, "%d", count);
            if (event->wd != d || event->mask != IN_CREATE || strcmp(event->name, name)) good = 0;
            at += sizeof *event + event->len;
        }
    printf("a thousand files: %d in order %d\n", count, good);
    // Whatever the most is, the last word says that some are missing.
    struct inotify_event last = {0};
    for (int i = 0; i < 40000; i++) rename(i % 2 ? "many/other" : "many/one", i % 2 ? "many/one" : "many/other");
    inotify_add_watch(news, "many", IN_MOVE | IN_CREATE);
    for (int i = 0; i < 40000; i++) rename(i % 2 ? "many/other" : "many/one", i % 2 ? "many/one" : "many/other");
    int over = 0;
    while ((size = read(news, room, sizeof room)) > 0)
        for (char *at = room; at < room + size;) {
            last = *(struct inotify_event *)at;
            over += last.mask == IN_Q_OVERFLOW;
            at += sizeof last + last.len;
        }
    printf("too many: %d, last %d %x %u\n", over, last.wd, last.mask, last.len);
    put("many/again", "", O_WRONLY | O_CREAT);
    tell(news, "it goes on");
    inotify_rm_watch(news, d);
    tell(news, "end");
}

int main(void) {
    char folder[] = "/tmp/watchXXXXXX";
    if (!mkdtemp(folder) || chdir(folder)) { perror(folder); return 1; }
    mkdir("d", 0755);
    mkdir("e", 0755);
    news = inotify_init1(IN_NONBLOCK);
    if (news < 0) { perror("inotify_init1"); return 1; }
    folders();
    files();
    wishes();
    reads();
    many();
    said("close", close(news));
    printf("watch: end\n");
    return 0;
}
