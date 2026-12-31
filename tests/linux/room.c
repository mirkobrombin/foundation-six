// SPDX-License-Identifier: MPL-2.0
// Writes and reads files that are larger together than the memory for files, through calls and through memory, from
// several processes at once. disk.sh runs it on Linux and on SIX.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

enum { Writers = 3, Megabytes = 140, Pages = Megabytes * 256, PageWords = 512 };

static uint64_t words[PageWords * 64];

static void fill(uint64_t *at, int writer, long page) {
    for (int word = 0; word < PageWords; word++) at[word] = (uint64_t)writer << 56 | (uint64_t)page << 16 | word;
}

static long wrongIn(const uint64_t *at, int writer, long page) {
    long wrong = 0;
    for (int word = 0; word < PageWords; word++) wrong += at[word] != ((uint64_t)writer << 56 | (uint64_t)page << 16 | word);
    return wrong;
}

static int work(int writer) {
    char name[32];
    snprintf(name, sizeof name, "/data/room%d", writer);
    int file = open(name, O_CREAT | O_RDWR | O_TRUNC, 0644);
    if (file < 0) return 1;
    // The first half goes through write, the second one through memory, from the end to the beginning.
    for (long page = 0; page < Pages / 2; page += 64) {
        for (int each = 0; each < 64; each++) fill(words + each * PageWords, writer, page + each);
        if (write(file, words, sizeof words) != sizeof words) return 2;
    }
    if (ftruncate(file, Pages * 4096l)) return 3;
    uint64_t *shown = mmap(NULL, Pages * 4096l, PROT_READ | PROT_WRITE, MAP_SHARED, file, 0);
    if (shown == MAP_FAILED) return 4;
    for (long page = Pages - 1; page >= Pages / 2; page--) fill(shown + page * PageWords, writer, page);
    long wrong = 0;
    for (long page = 0; page < Pages; page++) wrong += wrongIn(shown + page * PageWords, writer, page);
    if (wrong) return 5;
    // Here and there, as somebody who looks things up.
    for (long turn = 0, page = writer; turn < 20000; turn++) {
        page = (page * 1103515245l + 12345) % Pages;
        if (pread(file, words, 4096, page * 4096) != 4096) return 6;
        wrong += wrongIn(words, writer, page);
    }
    munmap(shown, Pages * 4096l);
    close(file);
    return wrong ? 7 : 0;
}

int main(void) {
    int code;
    for (int writer = 0; writer < Writers; writer++) {
        if (!fork()) _exit(work(writer));
    }
    while (wait(&code) > 0) printf("room: %s %d\n", WIFEXITED(code) ? "code" : "signal", WIFEXITED(code) ? WEXITSTATUS(code) : code);
    // What was written is still right for one who comes later.
    for (int writer = 0; writer < Writers; writer++) {
        char name[32];
        snprintf(name, sizeof name, "/data/room%d", writer);
        int file = open(name, O_RDONLY);
        long wrong = 0, page = 0;
        while (read(file, words, 4096) == 4096) wrong += wrongIn(words, writer, page++);
        printf("room: %ld pages, %ld wrong words\n", page, wrong);
        close(file);
        printf("room: unlink %d\n", unlink(name));
    }
    printf("room: all said\n");
    return 0;
}
