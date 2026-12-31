// SPDX-License-Identifier: MPL-2.0
// Writes files in many ways, and waits after each one until it is on the disk. With an argument it only says what is
// there. power.py takes the power away in between, and decides whether what is there is right.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

enum { Cells = 40, CellWords = 625, CellSize = CellWords * 8, Slots = 3, RecordSize = 104 };

static uint32_t seed = 1;
static int folder, marks;

static uint32_t chance(uint32_t most) {
    seed = seed * 1664525 + 1013904223;
    return (seed >> 8) % most;
}

static void must(int isGood, const char *what) {
    if (isGood) return;
    printf("power: %s failed: %s\n", what, strerrorname_np(errno));
    exit(1);
}

// Tells the disk itself what comes next, so that its order says what was there when the power went.
static void mark(const char *what, int step, char kind, int slot) {
    char text[64];
    memset(text, ' ', sizeof text);
    int size = snprintf(text, sizeof text, "POWERMARK %s %06d %c %d.", what, step, kind, slot);
    text[size] = ' ';
    must(pwrite(marks, text, sizeof text, 0) == sizeof text, "a mark");
}

static int at(char kind, int slot, int flags) {
    char name[32];
    snprintf(name, sizeof name, "%c%d", kind, slot);
    int file = openat(folder, name, flags, 0644);
    if (file < 0 && (flags & O_CREAT)) must(0, "open");
    return file;
}

// Each word says which step wrote it, and where it belongs.
static void fill(uint64_t *words, int count, int step, int place) {
    for (int word = 0; word < count; word++) words[word] = (uint64_t)step << 32 | (uint32_t)(place << 16 | word);
}

static uint64_t bytes[200000];

static int writeWhole(int file, int step) {
    int words = 1 + step * 7919 % 9000;
    bytes[0] = (uint64_t)words << 32 | (uint32_t)step;
    fill(bytes + 1, words, step, 0);
    return write(file, bytes, (words + 1) * 8) == (words + 1) * 8;
}

static void showWhole(char kind, int slot) {
    int file = at(kind, slot, O_RDONLY);
    if (file < 0) return;
    ssize_t size = read(file, bytes, sizeof bytes);
    int step = size >= 8 ? (int)(uint32_t)bytes[0] : 0, words = size >= 8 ? (int)(bytes[0] >> 32) : 0;
    int isGood = size == (words + 1) * 8l;
    for (int word = 0; isGood && word < words; word++) {
        isGood = bytes[word + 1] == ((uint64_t)step << 32 | (uint32_t)word);
    }
    printf("power: whole %c %d %d %s\n", kind, slot, step, isGood ? "good" : "bad");
    close(file);
}

static void showCells(char kind, int slot) {
    int file = at(kind, slot, O_RDONLY);
    if (file < 0) return;
    for (int cell = 0; cell < Cells; cell++) {
        uint64_t words[CellWords];
        int isGood = pread(file, words, CellSize, cell * CellSize) == CellSize;
        uint32_t least = ~0u, most = 0;
        for (int word = 0; word < CellWords; word++) {
            uint32_t step = words[word] >> 32;
            if ((uint32_t)words[word] != (uint32_t)(cell << 16 | word)) isGood = 0;
            if (step < least) least = step;
            if (step > most) most = step;
        }
        printf("power: cell %c %d %d %u %u %s\n", kind, slot, cell, least, most, isGood ? "good" : "bad");
    }
    close(file);
}

static void showRecords(int slot) {
    int file = at('a', slot, O_RDONLY), count = 0, isGood = 1;
    if (file < 0) return;
    char record[RecordSize + 1], wanted[RecordSize + 1];
    while (isGood && read(file, record, RecordSize) == RecordSize) {
        snprintf(wanted, sizeof wanted, "%0*d\n", RecordSize - 1, count);
        isGood = !memcmp(record, wanted, RecordSize);
        count += isGood;
    }
    printf("power: records a %d %d\n", slot, count);
    close(file);
}

// Another process changes files all the time and waits for none of them, so that the disk always has much to do.
static void disturb(uint32_t first) {
    seed = first;
    memset(bytes, 'x', sizeof bytes);
    int noise = openat(folder, "noise", O_RDONLY | O_DIRECTORY);
    for (int round = 0;; round++) {
        char name[32], other[32];
        snprintf(name, sizeof name, "file %d", chance(40));
        snprintf(other, sizeof other, "file %d", chance(40));
        switch (chance(5)) {
        case 0: unlinkat(noise, name, 0); break;
        case 1: renameat(noise, name, noise, other); break;
        default: {
            int file = openat(noise, name, O_CREAT | O_WRONLY | (chance(2) ? O_TRUNC : 0), 0644);
            if (file < 0) break;
            must(pwrite(file, bytes, chance(300000), chance(500000)) >= 0, "to disturb");
            close(file);
        }
        }
        usleep(2000);
    }
}

int main(int count, char **texts) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    mkdir("/data/power", 0755);
    folder = open("/data/power", O_RDONLY | O_DIRECTORY);
    must(folder >= 0, "the folder");
    if (count > 1 && !strcmp(texts[1], "show")) {
        for (int slot = 0; slot < Slots; slot++) {
            showWhole('r', slot);
            showWhole('s', slot);
            showWhole('n', slot);
            showCells('i', slot);
            showCells('m', slot);
            showRecords(slot);
        }
        for (int slot = 1; slot < 2000; slot++) showWhole('c', slot);
        printf("power: all said\n");
        return 0;
    }
    int steps = count > 1 ? atoi(texts[1]) : 300;
    seed = count > 2 ? atoi(texts[2]) : 1;
    for (int slot = 0; slot < Slots; slot++) {
        for (int kind = 0; kind < 2; kind++) {
            int file = at("im"[kind], slot, O_CREAT | O_WRONLY);
            for (int cell = 0; cell < Cells; cell++) {
                fill(bytes, CellWords, 0, cell);
                must(write(file, bytes, CellSize) == CellSize, "to write cells");
            }
            close(file);
        }
        close(at('a', slot, O_CREAT | O_WRONLY));
    }
    marks = openat(folder, "marks", O_CREAT | O_RDWR | O_DSYNC, 0644);
    sync();
    mkdirat(folder, "noise", 0755);
    pid_t other = fork();
    if (!other) disturb(seed + 1);
    int records[Slots] = {0};
    static int made[4000];
    int newest = 0, gone = 0;
    for (int step = 1; step <= steps; step++) {
        const char kind = "rrsaaaimmcccdnnw"[chance(16)];
        int slot = (int)chance(Slots), file, cell;
        if (kind == 'd') {
            if (gone == newest) continue;
            slot = made[gone];
        }
        if (kind == 'c') slot = step;
        mark("begin", step, kind, slot);
        switch (kind) {
        case 'r':
            // The usual way to change a file as a whole.
            file = openat(folder, "new", O_CREAT | O_TRUNC | O_WRONLY, 0644);
            must(writeWhole(file, step) && !fsync(file), "to write a file");
            close(file);
            char name[32];
            snprintf(name, sizeof name, "r%d", slot);
            must(!renameat(folder, "new", folder, name) && !fsync(folder), "to rename");
            break;
        case 's':
            file = at('s', slot, O_CREAT | O_TRUNC | O_WRONLY);
            must(writeWhole(file, step) && !fsync(file) && !fsync(folder), "to write again");
            close(file);
            break;
        case 'a':
            file = at('a', slot, O_WRONLY | O_APPEND | (chance(2) ? O_SYNC : 0));
            for (int more = 1 + (int)chance(30); more; more--) {
                char record[RecordSize + 1];
                snprintf(record, sizeof record, "%0*d\n", RecordSize - 1, records[slot]++);
                must(write(file, record, RecordSize) == RecordSize, "to append");
            }
            must(!fsync(file), "fsync");
            close(file);
            break;
        case 'i':
            cell = (int)chance(Cells);
            file = at('i', slot, O_WRONLY);
            fill(bytes, CellWords, step, cell);
            must(pwrite(file, bytes, CellSize, cell * CellSize) == CellSize && !fdatasync(file), "to change bytes");
            close(file);
            printf("power: into %d %d\n", step, cell);
            break;
        case 'm':
            cell = (int)chance(Cells);
            file = at('m', slot, O_RDWR);
            char *shown = mmap(NULL, Cells * CellSize, PROT_READ | PROT_WRITE, MAP_SHARED, file, 0);
            must(shown != MAP_FAILED, "mmap");
            fill((uint64_t *)(shown + cell * CellSize), CellWords, step, cell);
            must(!msync(shown + cell * CellSize / 4096 * 4096, CellSize + 4096, MS_SYNC), "msync");
            munmap(shown, Cells * CellSize);
            close(file);
            printf("power: into %d %d\n", step, cell);
            break;
        case 'c':
            file = at('c', slot, O_CREAT | O_EXCL | O_WRONLY);
            must(writeWhole(file, step) && !fsync(file) && !fsync(folder), "to make a file");
            close(file);
            made[newest++] = slot;
            break;
        case 'd':
            snprintf(name, sizeof name, "c%d", slot);
            must(!unlinkat(folder, name, 0) && !fsync(folder), "to remove a file");
            gone++;
            break;
        case 'n':
            // Nobody waits for this one.
            file = at('n', slot, O_CREAT | O_TRUNC | O_WRONLY);
            must(writeWhole(file, step), "to write");
            close(file);
            break;
        default: sync();
        }
        if (kind == 'a') printf("power: records %d %d\n", step, records[slot]);
        mark("kept", step, kind, slot);
    }
    kill(other, SIGKILL);
    wait(NULL);
    printf("power: all written\n");
    return 0;
}
