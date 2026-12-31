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
| `disk` | the path of a folder among the files of the machine, whose files the programs find as well; may be missing, and so may `root.cpio` then |

It is either what the core starts with, and then `linux` is in it as `first`, or a file for a service:

    # NAME  PROGRAM  MEGABYTES  NUMBER  PATIENCE  THINGS
    linux   linux    512        0       0         file:box clock change:files

## Files on the disk

The names of the folder on the disk are read at the beginning. The bytes of a file are memory that `files` keeps for all
processes: a page is read when somebody uses it, and goes when `files` needs the room.

- Names, modes, owners, times and links change on the disk first, and then in the service.
- Bytes go to the disk within five seconds. `fsync`, `fdatasync`, `sync`, `syncfs`, `msync` with `MS_SYNC`, `O_SYNC` and
  `O_DSYNC` wait until they are there. `fsync` of a folder writes everything.
- A file that is in the archive as well is the one from there, also after changes. Folders that only the archive has, and
  files made in them, stay in memory. `rename` and `link` between them and the disk answer `EXDEV`.
- `O_TMPFILE` and `memfd_create` make files in memory.
- A disk that is full is told by `fsync` or `msync`, not by `write`.
- When `files` fails, a program that needs a page of a file gets `SIGBUS`, and the service ends with the next change.

| Test | What it does |
| --- | --- |
| `tests/linux/disk.sh SHELL KEYS` | compares 3000 files and changes of every kind with Linux, before and after a new start, and then 420 MB of files with 220 MB for them; `fsck.f2fs` checks the disk each time |
| `tests/linux/power.sh KEYS SEED MOMENTS STEPS` | writes down every write to the disk, takes the power away at random moments, loses writes without a flush at random, and checks that everything that a program waited for is there |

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

`tests/drivers/same.sh sockets` and `same.sh crowd` run the same program on Linux and on SIX and compare what it says and its exit code.

## Other requests

- Everybody is the first user. A program can only become who it already is, and it has all rights beyond those of others.
- What a program says of its importance is kept and told, and changes nothing: all threads get the same turns. Nobody gets a
  way of sharing processors with a priority.
- `clone3` does what `clone` does. For a group with limits, and for handlers that go back to the usual, it answers as a
  Linux without it, and libraries then use `clone`. There is no `rseq` either.
- `inotify` tells the same news in the same order as Linux. A queue holds 64 KiB of them, after which one says that some
  are missing. Nobody hears of what happens in `/proc`, nor, as on Linux, of changes through `mmap`. A file that was already open when
  somebody began to watch it tells of its end only if the program closes it, not if that program is killed.
- Numbers that stand for processes work with `pidfd_open`, `clone`, `clone3`, `pidfd_send_signal`, `waitid`, `poll`, and
  sets, and can be sent. They stand for whole processes, never for one thread, and `pidfd_getfd` is missing.
- What lies in a pipe with a name is lost when nobody has it open any more, as on Linux.

`same.sh calls`, `same.sh given`, `same.sh ends`, `same.sh scripts`, `same.sh arrive`, and `same.sh watch` compare these, and `tests/linux/tools.sh` is a script for bash that uses Perl, Python, git, gcc,
make and tar, with the same words on Linux and on SIX.

## Windows

A line of `outside` has a path for the programs here, a space, and the path of a socket among the files of the machine:

    /run/wayland-0 /desktop

Whoever connects to the first one talks to the program that listens at the second one, without anybody in between. Files
made by `memfd_create` and others in memory go along both ways. Of anything else, such as the end of a pipe, the program
outside gets a gate. It can only hand that on, and when it comes back to a program here, that one has the same file. With
the end for writing of a pipe goes its memory too, so a program written for SIX can write into it, and this service still
says when the last writer is gone. The other way, what a program for SIX reads from is a socket for a program here. So the
clipboard works between all of them. When nobody listens there, a caller waits for up to five seconds, because a service
that failed begins anew.

`tests/compositor/circles.py` looks at the window of `weston-simple-shm` from Weston 14 as Debian builds it, with the libraries of a
system for Linux in the folder ROOT. The picture moves with the time, so one pixel tells the time and all others of the
screen have to fit to it:

    tests/compositor/build.sh
    tests/compositor/disk.sh DISK
    tests/compositor/box.sh ROOT box weston-simple-shm
    system/make.sh client.cpio KEYS system/client.services box
    tests/compositor/circles.py client.cpio DISK PICTURE

`tests/compositor/clipboard.py` copies words and a file of two megabytes with `wl-copy`, and pastes them with `wl-paste`:

    tests/compositor/clipboard.sh ROOT box WL-COPY WL-PASTE
    system/make.sh client.cpio KEYS system/client.services box
    tests/compositor/clipboard.py client.cpio DISK

`tests/compositor/editor.py` uses the GNOME Text Editor 50 as Ubuntu 26.04 builds it. It types, copies, opens a menu,
searches, makes the window large and small again, saves, and answers the last question with the pointer. The same steps
run on Linux under labwc before, and after each one the window on SIX has to look the same, point by point, and in the
end the saved text has to be the same. The program needs 900 megabytes in the line `linux` of the list of services. ROOT
has the packages of the editor, and labwc, wlr-randr, wtype, grim, and bwrap have to be there:

    tests/compositor/editor.sh ROOT box TREE
    tests/compositor/editor.py linux TREE PICTURES
    system/make.sh client.cpio KEYS client.services box
    tests/compositor/editor.py six client.cpio DISK PICTURES
