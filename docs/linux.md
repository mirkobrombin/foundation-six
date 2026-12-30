# Programs for Linux

The service `linux` runs programs that were built for Linux, unchanged. Each of their processes is a program of SIX with
a part of ours in its memory, `personality`, which answers the requests that the process makes to Linux. The service
knows what the processes share: files, pipes, terminals, and sockets.

## The archive

The service gets an archive (cpio):

| File | What it is |
| --- | --- |
| `personality` | the part of ours, from `build/bundle` |
| `root.cpio` | the files that the programs find, as another archive |
| `start` | the first program and its words, one on each line |
| `variables` | more variables for it, such as `LANG=C`, one on each line; may be missing |
| `outside` | sockets of programs outside, see below; may be missing |

It is either what the core starts with, and then `linux` is in it as `first`, or a file for a service:

    # NAME  PROGRAM  MEGABYTES  NUMBER  PATIENCE  THINGS
    linux   linux    512        0       0         file:box clock change:files

## Sockets

Sockets of the family `AF_UNIX` work, of the types `SOCK_STREAM`, `SOCK_DGRAM` and `SOCK_SEQPACKET`, with names among the
files, names without a file, and `socketpair`. Bytes go through memory that only the two sides show (`pairs`), and the service
hears of them only when somebody connects or sends more than bytes. With `SCM_RIGHTS` go files, pipes, terminals, counters,
clocks, and other sockets, and `SCM_CREDENTIALS` tells who sent something.

What differs from Linux:

- Sets of `epoll`, `/dev/kvm`, and files of VFIO cannot be sent.
- When a socket is connected after a `fork`, only the process that did it can use the connection.
- A socket that lies in its own queue stays until the system ends.
- There are no urgent bytes (`MSG_OOB`), and no sockets of other families.

`tests/drivers/same.sh sockets` and `same.sh crowd` run the same program on Linux and on SIX and compare what it says.

## Windows

A line of `outside` has a path for the programs here, a space, and the path of a socket among the files of the machine:

    /run/wayland-0 /desktop

Whoever connects to the first one talks to the program that listens at the second one, without anybody in between. Files
made by `memfd_create` and others in memory go along both ways, and nothing else does. When nobody listens there, a
caller waits for up to five seconds, because a service that failed begins anew.

`tests/compositor/circles.py` looks at the window of `weston-simple-shm` from Weston 14 as Debian builds it, with the libraries of a
system for Linux in the folder ROOT. The picture moves with the time, so one pixel tells the time and all others of the
screen have to fit to it:

    tests/compositor/build.sh
    tests/compositor/disk.sh DISK
    tests/compositor/box.sh ROOT box weston-simple-shm
    system/make.sh client.cpio KEYS system/client.services box
    tests/compositor/circles.py client.cpio DISK PICTURE
