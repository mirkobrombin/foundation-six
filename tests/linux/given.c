/* SPDX-License-Identifier: MPL-2.0 */
/* Files without a name that programs started in several ways write to. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int count, char **args) {
    if (count > 1) {
        errno = 0;
        int n = write(1, args[1], strlen(args[1]));
        dprintf(3, "  in the program: %d %s\n", n, strerror(errno));
        return 0;
    }
    dup2(1, 3);
    for (int kind = 0; kind < 3; kind++) for (int before = 0; before < 2; before++) for (int way = 0; way < 4; way++) {
        int f = kind == 0 ? open("/tmp", O_TMPFILE | O_RDWR, 0600) : kind == 1 ? memfd_create("m", 0) : open("/tmp/named", O_RDWR | O_CREAT | O_TRUNC, 0600);
        fcntl(f, F_SETFL, O_APPEND);
        if (before && write(f, "first ", 6) != 6) return 1;
        printf("kind %d before %d way %d\n", kind, before, way);
        fflush(stdout);
        for (int turn = 0; turn < 2; turn++) {
            char *with[] = {args[0], turn ? "two" : "one ", 0};
            int child = 0, how;
            if (way == 0) {
                if (!(child = fork())) { dup2(f, 1); execv(args[0], with); _exit(9); }
            } else if (way == 1) {
                if (!(child = vfork())) { dup2(f, 1); execv(args[0], with); _exit(9); }
            } else {
                posix_spawn_file_actions_t a;
                posix_spawn_file_actions_init(&a);
                posix_spawn_file_actions_adddup2(&a, f, 1);
                if (way == 3) posix_spawn_file_actions_addclose(&a, f);
                if (posix_spawn(&child, args[0], &a, 0, with, (char *[]){0})) return 2;
            }
            waitpid(child, &how, 0);
        }
        char text[50] = "";
        pread(f, text, 49, 0);
        printf("  %s\n", text);
        close(f);
    }
    return 0;
}
