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
| `programs` | Programs: `sinit` starts the services, `disk` and `net` are drivers, `files`, `inet` and `linux` are services. `first`, `ask`, `many`, `rules`, `stray` and `device` test the kernel |
| `personality` | The Linux system calls. It is mapped into each Linux process and answers most calls there |
| `session` | What `personality` and the service `linux` share: processes, open files, terminals |
| `archive`, `load` | Reading cpio archives and ELF files |
| `erofs`, `f2fs`, `verity` | The two file systems, and the check of a read-only image against its root hash |
| `files`, `store`, `tree`, `blocks`, `paths` | What both file systems share, the page cache, and how programs reach disks and files |
| `pci`, `virtio`, `queue` | Finding devices and talking to those of a virtual machine |
| `ring`, `flow` | Passing numbers and bytes between programs through shared memory |
| `pairs` | Two programs that talk both ways through shared memory, as a stream or in messages, and hand each other files |
| `inet`, `talks`, `links`, `echoes`, `names`, `address` | TCP, UDP, ICMP, ARP, DHCP and DNS, and how programs reach the network and its card |
| `house` | What `sinit` and its services agree on, and the time of day |
| `boot`, `release`, `sign` | The UEFI loader and the check of signatures |
| `linux` | Programs that run the same file system and network code on Linux, to test it there |
| `docs` | [How the kernel works](docs/design.md) and [how the services work](docs/services.md) |

## Build and run

You need LLVM 21 with clang and LLD, `cpio`, QEMU for x86-64, and a Foundation compiler with additions that no
published version has yet:

- `build-image`, which builds a program with no system below it, with `--script`, `--kernel`, `--native` and `--pic`
- the target `freestanding` for packages, and the part of the standard library that works there
- inline assembly and `std.atomic` for such programs
- moving values that contain an atomic
- C data symbols with initial values, and large tables of them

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

## License

[Mozilla Public License 2.0](LICENSE)
