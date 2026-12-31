// SPDX-License-Identifier: MPL-2.0
// Says everything about all files below /data, changes some, and says it again. With an argument it only says it, after
// the machine began anew. The folder comes from a disk, and this has to say the same on Linux and on SIX.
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

static void said(const char *what, long result) {
    printf("%s: %ld%s%s\n", what, result < 0 ? -1 : result, result < 0 ? " " : "", result < 0 ? strerrorname_np(errno) : "");
}

// Changes of every kind, which all have to be there after the machine began anew.
static void changeAll(void) {
    static unsigned char block[300000];
    for (size_t at = 0; at < sizeof block; at++) block[at] = at * 7 + at / 251;
    said("mkdir", mkdir("/data/made", 02750));
    said("mkdir below", mkdir("/data/made/below", 0700));
    said("symlink", symlink("below/some file", "/data/made/link"));
    said("mkfifo", mkfifo("/data/made/pipe", 0640));
    for (int number = 0; number < 300; number++) {
        char path[64];
        snprintf(path, sizeof path, "/data/made/below/number %d", number);
        int file = open(path, O_CREAT | O_EXCL | O_WRONLY, 0600);
        if (write(file, block, number * 37) != number * 37) said("write a number", -1);
        close(file);
        if (number % 3 == 0) unlink(path);
    }
    // Written in pieces, with a hole, and changed through memory that is shared.
    int file = open("/data/made/pieces", O_CREAT | O_RDWR, 0644);
    for (int step = 0; step < 40; step++) said("piece", pwrite(file, block, 5000 + step, step * 9001));
    said("far piece", pwrite(file, block, 4096, 20000000));
    unsigned char *shown = mmap(NULL, 400000, PROT_READ | PROT_WRITE, MAP_SHARED, file, 0);
    for (int at = 0; at < 400000; at += 4099) shown[at] ^= 0x55;
    said("msync", msync(shown, 400000, MS_SYNC));
    shown[12345] = 99;
    munmap(shown, 400000);
    said("fsync", fsync(file));
    said("punch", fallocate(file, FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE, 100000, 150000));
    said("shorter", ftruncate(file, 15000001));
    said("longer", ftruncate(file, 16000000));
    said("fdatasync", fdatasync(file));
    close(file);
    // A file that lost its name goes on until it is closed.
    file = open("/data/even", O_RDWR);
    said("unlink an open file", unlink("/data/even"));
    said("write it", pwrite(file, "still here", 10, 1048570));
    char bytes[16] = {0};
    said("read it", pread(file, bytes, 15, 1048570));
    printf("it has %s\n", bytes);
    close(file);
    said("link", link("/data/made/pieces", "/data/made/below/also"));
    file = open("/data/made/below/also", O_WRONLY | O_APPEND | O_SYNC);
    said("append", write(file, "at the end", 10));
    close(file);
    said("exchange", renameat2(AT_FDCWD, "/data/made/below/number 1", AT_FDCWD, "/data/exact", RENAME_EXCHANGE));
    said("not over", renameat2(AT_FDCWD, "/data/made/below/number 2", AT_FDCWD, "/data/exact", RENAME_NOREPLACE));
    said("over", rename("/data/made/below/number 2", "/data/made/below/number 4"));
    said("over a folder", rename("/data/made/below/number 5", "/data/made/below"));
    said("folder into itself", rename("/data/made", "/data/made/below/made"));
    said("chmod", chmod("/data/made/below/number 7", 04711));
    said("chown", chown("/data/made/below/number 8", 0, 0));
    said("chown link", lchown("/data/made/link", 0, 0));
    struct timespec times[2] = {{1000000000, 5}, {1234567890, 123456789}};
    said("times", utimensat(AT_FDCWD, "/data/made/below/number 10", times, 0));
    said("name too long", open("/data/made/0123456789012345678901234567890123456789012345678901234567890123456789012345678901234567"
        "8901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012"
        "34567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890", O_CREAT, 0600));
    said("rmdir", rmdir("/data/made/below"));
    int folder = open("/data/made", O_RDONLY | O_DIRECTORY);
    said("fsync a folder", fsync(folder));
    close(folder);
    sync();
}

int main(int count, char **texts) {
    (void)texts;
    umask(022);
    if (count > 1) {
        struct stat about;
        show("/data", 1);
        stat("/data/made/below/number 10", &about);
        printf("time %ld.%09ld\n", about.st_mtim.tv_sec, about.st_mtim.tv_nsec);
        printf("disk: all said\n");
        return 0;
    }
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
    changeAll();
    show("/data", 1);
    printf("disk: all said\n");
    return 0;
}
