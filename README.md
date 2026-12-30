# SIX

SIX is an operating system kernel for x86-64 PCs, written in Foundation. The kernel keeps only what has to run with
the rights of the processor: threads, memory, messages between programs, and access to devices. Drivers, file systems
and the network stack are ordinary programs, so one that fails is started again while the rest goes on. Many
programs built for Linux run without changes, such as bash, coreutils and Python; those that use the network do not yet.

It runs in QEMU so far. It has not been tried on a real PC, so do not use it for data that you need.

| Folder | What is in it |
| --- | --- |
| `core` | The kernel. `start.S` holds the entry and exit, everything else is Foundation |
| `call` | The system calls, for programs written for SIX |
| `programs` | Programs: `sinit` starts the services, `disk`, `nvme` and `net` are drivers, `cage` runs a driver of Linux, `files`, `inet` and `linux` are services, `compositor` is the desktop. `first`, `ask`, `many`, `rules`, `stray`, `device` and `guest` test the kernel. `host` starts Linux as a guest |
| `library` | What `std.fs`, `std.io` and `std.time` of Foundation need from the system, for programs written for SIX |
| `personality` | The Linux system calls. It is mapped into each Linux process and answers most calls there |
| `session` | What `personality` and the service `linux` share: processes, open files, terminals |
| `archive`, `load` | Reading cpio archives and ELF files |
| `erofs`, `f2fs`, `verity` | The two file systems, and the check of a read-only image against its root hash |
| `files`, `store`, `tree`, `blocks`, `paths` | What both file systems share, the page cache, and how programs reach disks and files |
| `pci`, `virtio`, `queue` | Finding devices and talking to those of a virtual machine |
| `drives` | What the drivers of disks share: their clients, the requests of these, and what happens when a driver fails |
| `container` | What makes Linux itself a program that lends SIX one of its drivers: settings and one module |
| `desktop`, `wayland`, `lines`, `glass`, `window`, `frame`, `interface` | Windows, menus, pointer, keyboard, and clipboard after the protocols of Wayland, how programs and the screen reach them, and the window of a program written for SIX, with its frame and with `foundation.ui` |
| `virtual`, `chips` | Virtual machines: what the kernel and a program share about a processor of a guest, and the chips around it |
| `ring`, `flow` | Passing numbers and bytes between programs through shared memory |
| `pairs` | Two programs that talk both ways through shared memory, as a stream or in messages, and hand each other files |
| `inet`, `talks`, `links`, `echoes`, `names`, `address` | TCP, UDP, ICMP, ARP, DHCP and DNS, and how programs reach the network and its card |
| `house` | What `sinit` and its services agree on, and the time of day |
| `runtime`, `start` | What a program for SIX is linked with: files, memory, threads, pipes, other programs, text and numbers |
| `userland` | The layer under `cat`, `ls`, `grep`, `sort` and other commands of the Foundation userland |
| `boot`, `release`, `sign` | The UEFI loader and the check of signatures |
| `linux` | Programs that run the same file system and network code on Linux, to test it there |
| `docs` | [How the kernel works](docs/design.md) and [how the services work](docs/services.md), [how programs for Linux run](docs/linux.md), and [how drivers of Linux run](docs/drivers.md) |

## Build and run

You need LLVM 21 with clang and LLD, `cpio`, QEMU for x86-64, and a Foundation compiler with additions that no
published version has yet:

- `build-image`, which builds a program with no system below it, with `--script`, `--kernel`, `--native` and `--pic`
- the target `freestanding` for packages, and the part of the standard library that works there
- inline assembly and `std.atomic` for such programs
- moving values that contain an atomic
- C data symbols with initial values, and large tables of them
- the target `six`, for programs with the standard library

Foundation 1.7.7 cannot build SIX.

```sh
export FOUNDATIONC=/path/to/foundationc
./build.sh
./run.sh
```

`build.sh` builds only what changed. `run.sh` starts the kernel with its tests in QEMU and needs access to `/dev/kvm`,
or `ACCEL=tcg` without it. `check.sh` builds, starts the machine fifty times, compares the output with
`expected.txt`, and fails when the build takes longer or gets larger than `limits` allows.

`tests/native/build.sh KEYS` builds a system with one program that tests the runtime of [programs](docs/programs.md),
and `tests/native/disk.sh` makes a disk for it with f2fs-tools:

```sh
READONLY=off FENCE=none MEMORY=1024 system/run.sh build/native/bundle.cpio build/native/disk
```

## Commands

`cat`, `ls`, `grep` and `sort` run on SIX with its own system calls. `userland/build.sh` builds them from the sources
of the Foundation userland.

`tests/commands` compares them with Linux: `record.py` runs the test cases of the userland on Linux and keeps the
words, variables, input and files of each start, and SIX repeats them on a disk with F2FS. `judge.py` lists the
differences.

| Result on 30 December 2026 | Starts |
| --- | --- |
| Compared | 2511 |
| Same output, messages, exit code and written files | 2264 |
| Other numbers of files, sizes of folders or used blocks | 191 |
| Other order of names that the command does not sort | 34 |
| Files of the system, dates of the test, random order, `/proc`, a missing locale | 22 |

These cases run as user 0 with the C locale. Two smaller sets, `letters.cases` for text in UTF-8 and `rights.cases` for
another user, are compared in the same way. Cases that need a terminal are left out.

```sh
python3 tests/commands/record.py USERLAND/compare/cases LINUX_COMMANDS cases cat ls grep sort
tests/commands/build.sh KEYS USERLAND cat ls grep sort
tests/commands/disk.sh cases
READONLY=off FENCE=none MEMORY=1024 system/run.sh build/commands/bundle.cpio build/commands/disk > output
python3 tests/commands/judge.py cases.json output
```

## License

[Mozilla Public License 2.0](LICENSE), apart from the folder `container`, which is GPL-2.0 because it is built into Linux, and the letters
of the messages on the screen, which are drawn after DejaVu and have [its license](core/LETTERS-LICENSE).
