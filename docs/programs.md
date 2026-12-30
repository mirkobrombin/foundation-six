# Programs with the runtime

A usual program, such as `ls`, uses the package `runtime`. It turns files, memory, threads, pipes and other programs into
requests to the core and to the services. No C library and no layer for Linux is involved.

## The start

Whoever starts a program writes a block for it (package `start`): the words and variables, the folder, the user, the
open files, and a list of handles with names. The block has a version and a size at its beginning, so it can grow. The
program can only read it.

| Name | Handle |
| --- | --- |
| `purse` | pays for the memory of the program and of all that it starts |
| `files` | a gate to the service for files |
| `desk` | the memory that it shares with that service |
| `clock` | a page with the time of day |

A program that is missing one of them starts anyway, and what needs it gives an error.

`_start` in `runtime` reads the block and calls the function `foundation_main` with the words.

## The end

The parent gives each program a page for its report. The program writes its number there and leaves. A token on the same
page tells the parent that the program is gone, however that happened. So `six_wait` tells apart a program that gave a
number and one that something else ended.

## Memory and threads

A program that does not give back all its blocks ends with a message about it: each thread counts what it took
and gave back.

Blocks up to 32 KB come from chunks of 64 KB with blocks of one size, larger ones are runs of chunks. Each thread keeps free
blocks of its own. Every stack is 8 MB large and begins at a multiple of that, so a thread finds what belongs to it from
the address of its stack. A thread that is done waits for the next work.

## Pipes

A pipe is memory that all programs with one of its ends share: counts of the written and the read bytes, and a ring of
64 KB. The core is asked only to wait and to wake.

- Readers take no lock. They copy first and then move the count, and begin again when another one was faster.
- Writers have a lock, because up to 4096 bytes of one write may not mix with others. The lock names its owner.
- Each program with an end has tokens in the pipe. When it ends in the middle of a write, the next one takes over the
  lock, and what was half written was never counted.

Writing to a pipe that nobody reads ends the program with 141, unless it asked for an error instead.

## Files

`six_open`, `six_read` and the other functions for files give a number below zero when something is wrong, with the
numbers that Linux uses for its errors. Everything about a file comes in one message, and names in a folder come with
their kind, so listing a folder needs no message for each file.

Some names mean open files or devices and not files on the disk:

| Name | What it opens |
| --- | --- |
| `/dev/stdin`, `/dev/stdout`, `/dev/stderr` | the first three open files |
| `/dev/fd/N`, `/proc/self/fd/N` | the open file N |
| `/dev/null`, `/dev/zero`, `/dev/full`, `/dev/random`, `/dev/urandom` | the device |

A device file on the disk opens the device with its number.

## The standard library

`std.fs`, `std.io` and `std.time` of Foundation call functions of the runtime. For SIX these functions are in the package
`library`, written in Foundation. They give the same answers as on Linux, also for names that are wrong, too long, or
lead in a circle. Watching files for changes and `std.net` are not there yet.

`tests/library/build.sh` builds a program that does the same random operations on both systems, and
`tests/library/run.sh KEYS SEED COUNT` runs it on Linux and in a virtual machine, and compares every answer and the
files that are there at the end.
