# Drivers of Linux

SIX has few drivers of its own. For everything else it runs the drivers of Linux as they are, inside a small Linux
that is an ordinary program. This page says how. The part *What works* says what has been tried.

## The parts

| Part | What it is | License |
| --- | --- | --- |
| the container | Linux from kernel.org, unchanged, built for `ARCH=um`: a Linux that runs as a program. It has no files, no network and no programs | GPL-2.0 |
| `container/` | what we add to that build: its settings and one module that hands requests over | GPL-2.0, in its own folder |
| `cage` | the service of SIX that starts the container, gives it one device, and speaks with the rest of the system | MPL-2.0 |
| `personality` | answers the requests that the container makes to Linux, like those of any other program for Linux | MPL-2.0 |

No line of Linux is in the core, in `cage` or in `personality`. They were written from public documents: the manual
pages of Linux and `Documentation/driver-api/vfio.rst`, which describe interfaces for programs. The container is a
program of its own that talks to them through those interfaces, and it can be left out of a system.

## How Linux starts without rights

`ARCH=um` is part of Linux. It uses the requests of Linux where other machines use their hardware: its memory is a
file that it shows to itself, its interrupts are signals, its clock is a timer, its processors are threads. So it needs
nothing from SIX but the personality. Three things are new there:

- filters for requests (`seccomp`), because this Linux tries them before it starts;
- `close_range`;
- the files of VFIO, the interface with which Linux gives a device to a program.

It is linked at 0x10000000, because the part of SIX in each process lies at 0x70000000. That is a setting of its
build. Up to 700 MB of memory fit below.

Linux would look for a first program at the end of its start. Our module runs before that and never returns, so there
is no program in the container and nothing that could start one.

## The device

Since version 6.15 this Linux takes PCI devices with VFIO. `cage` finds the device, and only `cage` has the board.
The container gets a gate to `cage`, and the personality turns the files of VFIO into calls through that gate:

| The container asks | What happens |
| --- | --- |
| to show its memory to devices (`VFIO_IOMMU_MAP_DMA`) | `cage` shows that memory, and nothing else, to the device through a sight |
| to read or write the settings of the device | `cage` does it. Of the settings it lets through only what a driver needs: the base addresses, the MSI-X message and the power state stay with `cage` |
| to read or write the registers | the registers lie in the memory of the process, so nobody is asked. The page with the MSI-X table is not among them |
| for interrupts (`VFIO_DEVICE_SET_IRQS`) | `cage` makes a line for each one and writes its address into the MSI-X table |

An interrupt arrives at the door of `cage`, which adds one to the counter that the container waits for (`eventfd`), and
arms the line again.

A container gets at most 32 interrupts. If a device has more, `cage` says 32, and the rest of its list stays silent. The
pages with that list are hidden as a whole.

Some devices only have interrupts of the older kind (MSI), and this Linux cannot pass those on. For them `cage` shows an
MSI-X list with one entry that the device does not have. A driver that insists on the older kind writes its message into the
settings of the device. `cage` keeps it, and tells the module which interrupt to call. There is one such interrupt for
each device.

A counter sends no signal in Linux, so the module starts the helper thread that this Linux has for such files.

The device reaches the memory of the container and nothing else. The container reaches its own memory, the registers
of its device and the shared pages below. It has no other gate, no file and no memory of a client.

**Without an IOMMU there is no container.** `cage` refuses to start one, because the device could write anywhere.

## What leaves the container

The module waits for work on the desk: five pages that `cage` and the container share, with 256 places. For a disk a
place says read, write or flush, the first sector, how many bytes, and where they lie in the memory of Linux. The module
hands a `bio` to the block layer, and writes the result back when the driver is done. For a network card a place stands
for one packet, half of them for each direction.

`cage` serves the protocol of our own drivers, `blocks` for disks and `links` for network cards. `files` and `inet`
cannot tell who is behind the door.

`cage` copies the bytes between the memory of the client and that of the container. This costs one copy, and buys two
things: a driver sees no memory of a client, only the blocks of its own disk, and a request of a client stays with
`cage` when the container ends.

## Time, memory, end

- Time comes from the timers of the personality. The container asks for its next date and sleeps until then.
- The container, its service and `cage`'s view of them are paid from one purse with a fixed size.
- To end a container `cage` first takes the device out of the bus (it clears the bit for bus mastering), then takes
  back the purse. That ends every program in it, the sight and the lines. When `Look` gives 0 the memory is back, and
  `cage` resets the device and starts a new container.
- What a client asked for and nobody answered yet, `cage` asks again in the new container. Reading and writing the same
  blocks twice gives the same result, so nobody notices.
- A write that was answered and not flushed is as safe as with any disk: a reset keeps the cache of the disk, and only
  the loss of power empties it. Linux relies on the same when it resets a disk that does not answer. A client that wants
  more asks for a flush, and gets the answer only when the driver in the container said so.

## What this way cannot do

This Linux has no firmware tables (ACPI, DMI), no ports, and reaches registers through functions, never as memory. So
it can run drivers for PCI devices with interrupts by messages, and it cannot run:

- drivers of the board: `platform/x86`, batteries, lids, fans, touchpads behind I2C on the chipset;
- drivers that Linux itself excludes here (`!UML`), such as those of `accel/ivpu`, `crypto/ccp`, `idxd`, `vmd`;
- `i915`, which wants x86. `amdgpu`, `nouveau`, `radeon` and most of `xe` can be chosen in the settings, but a graphics driver
  shows its registers and its memory to programs, and there is no way for that here.

For those a second container comes later: Linux for x86 in a virtual machine with its own page tables, with the same
`cage` and the same module in front of it. Nothing in this design has to change for that.

## Other ways that we looked at

| Way | Why not |
| --- | --- |
| Linux for x86 in ring 3, as with Xen | keeps every driver, but the core would need guest page tables and mappings in the upper half |
| Linux in a virtual machine from the beginning | needs an extension of the processor, and more of the core, for disks and cards that work without. It stays the way for graphics |
| an architecture of our own in Linux | a lot of code under the GPL that has to follow every version of Linux |
| the functions of Linux written again around each driver | has to follow every version too, and each driver needs others |
| drivers in the core | one mistake in a driver would end the system |

## The drivers that a PC with Sinty OS uses today

Sinty OS has 1030 drivers as modules and 335 more parts inside its Linux 7.3.11. 150 of them are drivers for PCI
devices. `tests/drivers/matrix.py` compares them with what this Linux can be built with.

| Group | Can be chosen | What it needs besides |
| --- | --- | --- |
| Disks: `nvme`, `ahci` and two more for ATA | 4 of 4 | nothing |
| Network with a cable: Intel, Realtek, Broadcom, Marvell and others | 22 of 23 | nothing |
| Wi-Fi: Intel, Realtek, MediaTek, Atheros, Broadcom | 42 of 42 | firmware files, and the part that joins a network |
| USB controllers | 4 of 5 | a service that speaks USB with the others |
| Sound: `snd_hda_intel` | 1 of 1 | a service for sound |
| Sound of newer laptops: SOF, AMD ACP | 0 of 23 | tables of the firmware, so the container in a virtual machine |
| Graphics: `amdgpu`, `nouveau`, `radeon`, `xe` and `bochs` | 5 of 9 | registers as memory, so the container in a virtual machine. `i915` cannot even be chosen |
| Everything else: thermal sensors, I2C, Thunderbolt, crypto | 16 of 43 | mostly tables of the firmware |

The other drivers belong to devices behind these (USB, HID, I2C) or to the board (`platform/x86`, ACPI).

*Can be chosen* only means that the settings of Linux allow it. The next part says what has run.

## What works

Everything here ran in QEMU. No real device has been tried.

| What | Result | Test |
| --- | --- | --- |
| Linux 7.3.11 starts on SIX as an ordinary program and sleeps by its timers | works | `devices.py`, `alarms.c` |
| Filters and closing of ranges, timers while waiting for files | the same lines on Linux and SIX | `same.sh filters`, `same.sh alarms` |
| Counters that tell only news (`EPOLLET`) | the same lines on Linux and SIX | `same.sh edges` |
| Disks of 16 MB with the drivers `virtio_blk`, `ahci`, and `nvme` of Linux | every byte is right, inside and in the file of the disk | `devices.py LINUX virtio 16`, `ahci`, `nvme` |
| The same while 2 containers end at work | no wrong byte. Loss of power was not tried | the same |
| Our own drivers for virtio and NVMe disks | the same bytes | `devices.py - virtio 16`, `nvme` |
| Network cards with the drivers `virtio_net` and `e1000e` of Linux | 200,000 packets of 30 to 1514 bytes, both ways at once, every byte right | `devices.py LINUX virtio-net`, `e1000e` |

A real PC is needed for Wi-Fi, sound, graphics, USB controllers, devices with firmware files, and the loss of power.
