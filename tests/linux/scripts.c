// SPDX-License-Identifier: MPL-2.0
// Runs scripts by the program that their first line names, and says with which words that began.
// It has to say the same on Linux and on SIX.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static char self[256];
static const char *folder = "/tmp/scripts";

static void put(const char *name, const char *text, size_t size, int mode) {
    char path[300];
    snprintf(path, sizeof path, "%s/%s", folder, name);
    unlink(path);
    int file = open(path, O_CREAT | O_WRONLY | O_TRUNC, 0700);
    if (file < 0 || write(file, text, size) != (ssize_t)size) printf("no file %s\n", name);
    fchmod(file, mode);
    close(file);
}

static void run(const char *what, const char *name, char *const words[]) {
    fflush(stdout);
    pid_t child = fork();
    if (child == 0) {
        char path[300];
        snprintf(path, sizeof path, "%s/%s", folder, name);
        char *none[] = {"KEY=value", NULL};
        execve(path, words, none);
        printf("%s: %s\n", what, strerrorname_np(errno));
        fflush(stdout);
        _exit(1);
    }
    int state = 0;
    waitpid(child, &state, 0);
    printf("%s: ended with %d\n", what, WIFEXITED(state) ? WEXITSTATUS(state) : -WTERMSIG(state));
}

static void line(const char *what, const char *form) {
    char text[1024];
    char *words[] = {"first", "second", "a third", NULL};
    int size = snprintf(text, sizeof text, form, self);
    put("one", text, size, 0700);
    run(what, "one", words);
}

int main(int count, char **words) {
    if (count > 1 || strcmp(words[0], "say") == 0) {
        for (int at = 0; at < count; at++) printf("  [%s]\n", strcmp(words[at], self) && !strstr(words[at], "/bin/scripts") ? words[at] : "SELF");
        return getenv("KEY") ? 3 : 4;
    }
    ssize_t length = readlink("/proc/self/exe", self, sizeof self - 1);
    self[length > 0 ? length : 0] = 0;
    // A short name of the same length everywhere.
    mkdir(folder, 0700);
    unlink("/tmp/bin/scripts");
    mkdir("/tmp/bin", 0700);
    int from = open(self, O_RDONLY), to = open("/tmp/bin/scripts", O_CREAT | O_WRONLY | O_TRUNC, 0700);
    char bytes[65536];
    for (ssize_t some; (some = read(from, bytes, sizeof bytes)) > 0;) if (write(to, bytes, some) != some) return 2;
    close(from);
    close(to);
    strcpy(self, "/tmp/bin/scripts");

    chdir("/proc");
    line("plain", "#!%s\nrest\n");
    line("one word", "#!%s word\n");
    line("two words are one", "#!%s two words\n");
    line("spaces before", "#!   %s\n");
    line("tabs", "#!\t%s\tword\t\n");
    line("spaces at the end", "#!%s word   \n");
    line("no end of the line", "#!%s word");
    line("a return", "#!%s\r\n");
    line("nobody there", "#!/tmp/missing\n");
    line("a folder", "#!/tmp\n");
    line("no name", "#!\n");
    line("only spaces", "#!   \n");
    line("only the sign", "#!");
    line("nothing", "");
    line("no script", "echo hello\n");
    line("a relative name", "#!bin/scripts\n");
    line("only a gap", "#! ");
    line("a name alone", "#!%s");
    chdir("/tmp");
    line("a relative name that is there", "#!bin/scripts\n");
    chdir("/");

    char text[1024];
    char *few[] = {"first", NULL};
    // The line counts up to its 256th byte.
    for (int size = 252; size <= 260; size++) {
        int begun = snprintf(text, sizeof text, "#!%s ", self);
        memset(text + begun, 'w', sizeof text - begun);
        text[size - 1] = '\n';
        put("one", text, 700, 0700);
        snprintf(bytes, 100, "a line of %d", size);
        run(bytes, "one", few);
        memset(text, ' ', sizeof text);
        memcpy(text, "#!", 2);
        memcpy(text + size - 1 - strlen(self), self, strlen(self));
        text[size - 1] = '\n';
        put("one", text, 700, 0700);
        snprintf(bytes, 100, "a name that ends at %d", size);
        run(bytes, "one", few);
    }
    // Scripts for scripts.
    int depth = 1;
    snprintf(text, sizeof text, "#!%s w0\n", self);
    put("s0", text, strlen(text), 0700);
    for (; depth < 8; depth++) {
        char name[20];
        snprintf(text, sizeof text, "#!%s/s%d w%d\n", folder, depth - 1, depth);
        snprintf(name, sizeof name, "s%d", depth);
        put(name, text, strlen(text), 0700);
        snprintf(bytes, 100, "%d scripts", depth + 1);
        run(bytes, name, few);
    }
    snprintf(text, sizeof text, "#!%s/self\n", folder);
    put("self", text, strlen(text), 0700);
    run("a script for itself", "self", few);
    snprintf(text, sizeof text, "#!%s\n", self);
    put("still", text, strlen(text), 0600);
    run("nobody may run it", "still", few);
    char *nobody[] = {NULL};
    put("bare", text, strlen(text), 0700);
    run("no words", "bare", nobody);
    snprintf(text, sizeof text, "#!%s/still\n", folder);
    put("over", text, strlen(text), 0700);
    run("the reader may not run", "over", few);
    printf("scripts: all said\n");
    return 0;
}
