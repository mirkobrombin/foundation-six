// SPDX-License-Identifier: MPL-2.0
// Says everything about all files below /data, changes some, and says it again. The folder comes from a disk, and this
// has to say the same on Linux and on SIX.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static unsigned long sum(const unsigned char *at, size_t size) {
    unsigned long all = 1469598103934665603ul;
    while (size--) all = (all ^ *at++) * 1099511628211ul;
    return all;
}

static void show(const char *path, int isAfter) {
    struct stat about;
    if (lstat(path, &about)) {
        printf("%s: %s\n", path, strerrorname_np(errno));
        return;
    }
    // Folders have other sizes on every disk.
    printf("%s %o %u:%u", path, about.st_mode, about.st_uid, about.st_gid);
    if (!S_ISDIR(about.st_mode)) printf(" links %lu size %ld", about.st_nlink, about.st_size);
    if (!isAfter) printf(" time %ld.%09ld", about.st_mtim.tv_sec, about.st_mtim.tv_nsec);
    if (S_ISLNK(about.st_mode)) {
        char text[4096];
        ssize_t size = readlink(path, text, sizeof text);
        printf(" to %.*s", (int)size, text);
    }
    if (S_ISREG(about.st_mode)) {
        int file = open(path, O_RDONLY);
        unsigned char *bytes = malloc(about.st_size + 1);
        ssize_t size = read(file, bytes, about.st_size + 1);
        printf(" sum %lx", sum(bytes, size));
        if (about.st_size) {
            unsigned char *shown = mmap(NULL, about.st_size, PROT_READ, MAP_PRIVATE, file, 0);
            printf(" shown %lx", shown == MAP_FAILED ? 0 : sum(shown, about.st_size));
            if (shown != MAP_FAILED) munmap(shown, about.st_size);
        }
        free(bytes);
        close(file);
    }
    printf("\n");
    if (!S_ISDIR(about.st_mode)) return;
    struct dirent **names;
    int count = scandir(path, &names, NULL, alphasort);
    for (int at = 0; at < count; at++) {
        char next[4096];
        snprintf(next, sizeof next, "%s/%s", path, names[at]->d_name);
        if (strcmp(names[at]->d_name, ".") && strcmp(names[at]->d_name, "..")) show(next, isAfter);
        free(names[at]);
    }
    free(names);
}

static void put(const char *path, int flags, const char *text) {
    int file = open(path, flags, 0640);
    printf("write %s: %s %zd\n", path, file < 0 ? strerrorname_np(errno) : "open", file < 0 ? -1 : write(file, text, strlen(text)));
    close(file);
}

int main(void) {
    umask(022);
    show("/data", 0);
    // Whatever changes, no other file does.
    put("/data/small", O_WRONLY | O_APPEND, "more\n");
    put("/data/large", O_WRONLY, "begins");
    put("/data/new", O_WRONLY | O_CREAT | O_EXCL, "new\n");
    put("/data/small", O_WRONLY | O_CREAT | O_EXCL, "never\n");
    put("/data/twin", O_WRONLY | O_APPEND, "both\n");
    printf("rename %d\n", rename("/data/folder/deep", "/data/deep"));
    printf("rename over %d\n", rename("/data/empty", "/data/zeros"));
    printf("unlink %d\n", unlink("/data/other"));
    printf("rmdir %d %s\n", rmdir("/data/many"), strerrorname_np(errno));
    printf("truncate %d\n", truncate("/data/holes", 5000));
    printf("chmod %d\n", chmod("/data/link", 0600));
    fflush(stdout);
    printf("script %d\n", WEXITSTATUS(system("/data/script a 'b c'")));
    show("/data", 1);
    printf("disk: all said\n");
    return 0;
}
