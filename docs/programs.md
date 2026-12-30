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
| `inet` | a gate to the service for the network |
| `names` | a gate to the service that finds the addresses of names |
| `terminal` | the memory of the terminal that it belongs to |

A program that is missing one of them starts anyway, and what needs it gives an error. Things that `sinit` gives a
service come under their names too: `six_thing("screen", 6)` is the handle of `gate:screen`.

`_start` in `runtime` reads the block and calls the function `foundation_main` with the words.

## The end

The parent gives each program a page for its report. The program writes its number there and leaves. A token on the same
page tells the parent that the program is gone, however that happened. So `six_wait` tells apart a program that gave a
number and one that an order ended, and says which order that was.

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

## Terminals

A terminal is memory as well (package `tty`): one ring for what is typed, one for what is shown, and the settings.
`six_new_terminal` gives two open files. Whoever draws the terminal types into the first one and reads there what is
shown, and all programs together have the other one. When no program is left, the first one ends. When nobody types any
more, the programs read the end of their input.

A lock guards the memory, with tokens as in a pipe, so a program that ends in the middle holds nobody up. The settings and
their numbers are those of Linux.

## Orders and jobs

An order is a number, the same as for a signal of Linux. Nothing ever interrupts the code of a program:

- `six_listen` names the orders that a program wants to hear. Then a call that waits comes back with the error 4 when
  one arrives, and `six_heard` says which ones came.
- To all others the core does what the order says: it ends them, halts them or lets them go on.
- The orders of `six_ignore` mean nothing to a program, nor to those that it starts.

A job is a group of programs in a purse of their own (`six_new_job`), so an order reaches everything that was started in
it. A shell leads its terminal with `six_lead`: the keys that are orders come to it, and it passes them on to the job that
it put in front with `six_front`. A program of another job that reads the terminal waits until its job is in front.
`six_wait` also tells when a program of a job halted. The keys of a terminal that nobody leads go to the program that
`six_drive` names.

A program that is halted never holds a lock that others wait for: the core lets it go on until it let go.

## Files

`six_open`, `six_read` and the other functions for files give a number below zero when something is wrong, with the
numbers that Linux uses for its errors. Everything about a file comes in one message, and names in a folder come with
their kind, so listing a folder needs no message for each file.

Some names mean open files or devices and not files on the disk:

| Name | What it opens |
| --- | --- |
| `/dev/stdin`, `/dev/stdout`, `/dev/stderr` | the first three open files |
| `/dev/fd/N`, `/proc/self/fd/N` | the open file N |
| `/dev/tty` | the terminal that the program belongs to |
| `/dev/null`, `/dev/zero`, `/dev/full`, `/dev/random`, `/dev/urandom` | the device |

A device file on the disk opens the device with its number.

## The standard library

`std.fs`, `std.io` and `std.time` of Foundation call functions of the runtime. For SIX these functions are in the package
`library`, written in Foundation. They give the same answers as on Linux, also for names that are wrong, too long, or
lead in a circle. `WatchNext` looks at a file as often as the program asks for, in one thread for all.

`std.net` needs the gates `inet` and `names`, which a program hands on to those that it starts. Without them its
functions give the error `Io`, and only sockets among the files work. One thread waits for everything that the network
owes to the tasks of a program, and up to eight for the pairs between programs of this machine.

What differs from Linux:

- A program has at most 256 connections, listeners in waiting and ports for messages together, and 960 ends of pairs.
- At most 32 callers wait at a port until they are accepted.
- `JoinIPv4Multicast` gives `Io` for a group, and two programs never share a port for messages.
- No other program can take over the socket of a connection.

`tests/library/build.sh` builds a program that does the same random operations on both systems, and
`tests/library/run.sh KEYS SEED COUNT` runs it on Linux and in a virtual machine, and compares every answer and the
files that are there at the end. It does the same with two ordinary programs that name nothing of SIX: `usual`, with
files, folders, text and time, and `chatter`, with connections, sockets among the files, and messages.

`std.math` gets the functions with one right answer from `runtime`, and the curves, such as the sine, from the package
`science`, which has the same bits on every system. `tests/curves` compares 29 functions with Linux at 200,000 places
each. `Asinh`, `Acosh`, `Atanh`, `Erf`, `Erfc`, `Gamma` and `LogGamma` are not there yet, and a program that uses one of
them cannot be linked.
