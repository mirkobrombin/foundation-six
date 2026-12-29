# SIX

SIX is an operating system core written in Foundation. The core keeps only what has to run with the
rights of the processor: threads, memory, messages, and the first step of a fault. Drivers, file
systems, and networks are programs.

| Folder | What is in it |
| --- | --- |
| `core` | The core. `start.S` holds the way in and out, everything else is Foundation |
| `call` | What a program uses to talk to the core and to other programs |
| `programs` | The first programs |

## Build and run

It needs the Foundation compiler with `build-image`, LLVM 21 with clang and LLD, `cpio`, and QEMU for x86-64.

```sh
export FOUNDATIONC=/path/to/foundationc
./build.sh
./run.sh
```

`build.sh` builds only what changed. `check.sh` builds, starts the machine fifty times, compares what it
says, and holds the build to the limits in `limits`.

## License

[Mozilla Public License 2.0](LICENSE)
