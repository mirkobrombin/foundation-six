# The services

The core knows no files, no disks and no networks. Programs around it do, and `sinit` starts them.

## The start

The loader gives the core one archive (cpio). In it are

| File | What it is |
| --- | --- |
| `first` | the program `sinit` |
| `system` | the signed part: an archive with all other programs and a text called `services` |
| `release.json` | what was signed: the SHA-256 sum and the size of `system`, the name of the release, its sequence, the name of the system |
| `release.sig` | the Ed25519 signature of `release.json` |
| `release.key` | the key |
| `release.system` | the name of the system that this machine takes |

`sinit` starts nothing when the signature, the name, the sequence, the size or the sum is wrong. The key lies
next to what it checks, so it is only worth as much as the check of the archive itself. That is the work of the
loader.

## The loader

    boot/build.sh ARCHIVE OUTPUT.efi [KEY.pem CERTIFICATE.pem]

makes one file for the firmware of a PC, `EFI/BOOT/BOOTX64.EFI` on the first partition. It holds the loader, the
core and the archive, so one signature covers all three. With Secure Boot the firmware refuses the file when a
byte of it changed. The first line on the serial port says whether the firmware checks signatures.

The compiler needs `build-image --pic`: the firmware puts the loader anywhere, and the loader is linked twice in
order to find out which of its numbers depend on the place.

When the firmware has a screen with 32 bits for each dot, the loader tells the core where it is, and all messages go there as
well as to the serial port. They end when a driver takes a part of that memory (`call.NewDeviceMemory`): the core writes
nothing there afterwards. `tests/console/watch.py` reads the letters on the screen, and looks for dots that changed after a
program took it while others spoke:

    system/make.sh cover.cpio KEYS system/cover.services
    boot/build.sh cover.cpio cover.efi
    tests/console/watch.py cover.efi PICTURE 6

## The text `services`

One line for each service, in the order in which they start. A line that begins with `#` is a comment.

    # NAME  PROGRAM  MEGABYTES  NUMBER  PATIENCE  THINGS
    disk    disk     64         0       5         board door
    files   files    192        32769   5         gate:disk door file:root.anchor keep:641
    look    look     64         1       0         gate:files

- `PROGRAM` is a file in `system`.
- `MEGABYTES` limits the memory of the service and of everything that it starts.
- `NUMBER` is the first number that the program gets. Each program says what it means. `-` marks a program with the
  runtime, see [programs.md](programs.md): it gets words and named handles instead of a number.
- `PATIENCE` is how often the service may fail in a row. It starts again at once after the first time, and
  later and later after each further one, at most 5 seconds. A service that ran for 10 seconds counts as well
  again. After one failure more than that the service stays away, and whoever calls it hears at once that nobody
  is there. 0 marks a job that ends by itself. `sinit` ends when all jobs did.
- `THINGS` are the handles that the program begins with, after its purse, in this order:
  - `board`: the right to use devices.
  - `door`: the door where the service listens. It stays when the service fails, so callers wait.
  - `gate:NAME`: a way to the door of another service.
  - `change:NAME`: the same, and the program may also change things there, for example files.
  - `clock`: a page with the time of day, for `house.Now`.
  - `file:NAME`: a file of `system`, as memory that can be read.
  - `keep:PAGES`: memory of so many pages, all zeros at first, that stays when the service fails and starts again.
  - `word:TEXT`: a word for a program with the runtime, after its name.
  - `release`: the name of the signed release, as such a word.

  A `+` behind a thing lets the program pass it on.

## The programs

| Program | What it does | Its number |
| --- | --- | --- |
| `disk` | a virtio disk, protocol in `blocks` | which disk, from 0 |
| `nvme` | an NVMe disk, protocol in `blocks` | which disk, from 0 |
| `files` | EROFS and F2FS on a disk, protocol in `paths`. Files can be packed with LZ4, LZMA, Deflate, Zstandard, and LZO | bit 0: check every page against an anchor. Bit 1: files on F2FS can change, needs `clock` and 8 megabytes of cache. The last thing is `keep:641`, memory for the users of its clients. From bit 8 on: megabytes of cache |
| `screen` | a virtio graphics card, protocol in `screens` | which card, from 0 |
| `input` | virtio keyboards, mice, and touch screens, protocol in `inputs` | none |
| `net` | a virtio network card, protocol in `links` | which card, from 0 |
| `inet` | TCP, UDP and ICMP over that card, protocol in `talks` | the address, or 0 to ask the network for one |
| `names` | finds the addresses of names with DNS, protocol in `names` | none |

The number of `inet` holds the address in its lowest 32 bits, with the first part of the address highest. From bit 32 on
it has the size of the network, such as 24, and from bit 40 on the last part of the address of the gateway, or 0
without one.

`look`, `wire`, `talk`, `paint`, `hear` and `frail` are tests: they read every file, send packets, talk over TCP and
UDP, draw pictures, say every key that is pressed, and let another service die at work.

A disk, the files and a network card may fail at any time. Their clients ask again, share their memory again
with the new one, and go on. Packets on the way get lost, and `inet` sends them again, so that connections last when the
card fails. When `inet` fails, its connections are gone, and its clients hear at once that they broke, not only when the
next `inet` is there. One more thread of the client, which begins with the first failure, waits for that next one. It
lets listeners go on with the ports that they had before anybody calls.

A listener names the places where new connections go. A call can come before the first place, and `inet` keeps up to
32 of these for 10 seconds and answers them as soon as there is a place, so that nobody has to call a second time.

Up to 1024 programs can use `inet`, with 1024 ports for messages and 8192 connections in all. A program can also call
itself or another one at 127.0.0.1, `::1` and the own address. A port that is open at 127.0.0.1 cannot be reached from the
network. There is no IPv6 over the card yet.

When files can change, changes stay in memory until a program asks to keep them, or for at most five seconds. If
`files` fails before that, they are gone, and every client hears `Lost` once. A file that was kept is never lost.

`Pages` gives the memory of a file with only the pages that somebody uses, up to 32 GB. Its first page has the size and the
times, and what a program writes there or in the pages behind it goes to the disk like any other change. These pages have
a purse of their own: what is left of the megabytes of `files` after its cache and its tables.

Changed pages go to the disk early: from an eighth of the cache on, `files` writes while it goes on answering, and only
at half of the cache does it wait. Four threads write for it.

A program that starts another one asks `files` for a gate for it with `Share`. The new gate belongs to a client of its
own, which can change files only if the one who asked can. There can be 4096 clients at a time.

`Whole` gives the memory of a file, which all programs share. The page behind the last one of the file says with its
first four bytes whether the memory is still right: 0, or 1 from the moment before the file changes. `paths.MarkOf`
gives its place. It also becomes 1 when `files` fails, because the core writes it when a token of `files` is gone.

Each client of `files` works for one user. The gates that `sinit` makes are for the user 0, who may do everything.
`ShareFor` makes a gate for another user with its groups, and only the user 0 can name one. For any other user `files`
checks the rights of folders and files as Linux does: modes, lists of rights, folders in which only owners remove
files, and folders that hand on their group. A user has to hold a file before its number is good for something, and
keeps what was allowed at that moment, whatever others change. `ShareFor` can also hand on files that a program holds.
The users stand in the memory that `sinit` keeps, so they stay the same when `files` fails. Without that memory the
gates of other users end with it.

Programs of the machine talk with each other through `pairs`: memory that both share, with a ring of bytes for each
direction, either as a stream or in messages. Nobody stands between them, and both sides hear when the other one is
gone. `files` brings them together. A program listens with `Meet` at a file of the kind Socket that belongs to its
user, or at a name that exists only as long as somebody listens there. Another one connects with `Reach`, if the
rights of the socket allow it to write there, and `Accept` gives the first one the pair and says which program and
which user it is. When `files` fails, pairs go on, and those who listen are told to do so again.

A program can give open files and handles to the other side of a pair. It puts them into a parcel with `Pack` and
writes the key of the parcel along with some bytes. The other side opens it with `Unpack`, and may do with a file at
most what the first one could. A parcel that nobody can open any more goes away.

A program reaches the network in one of two ways, both in `talks`. `Net` is for one thread that looks after many
connections itself, and never waits. `Sockets` is for programs with threads: each request waits until it is done or a
date comes, and any number of threads can wait at the same time. When `inet` fails, sockets answer `Lost`, and those
who listen go on at the next one.

When all jobs are done, `sinit` ends the services, the last one first. A service that has a door hears that a gate
with the mark `house.End` is gone. It then finishes its work and leaves. After three seconds `sinit` stops it.

## Trying it

    ./build.sh
    system/make.sh build/look.cpio KEYS system/look.services
    system/run.sh build/look.cpio IMAGE

`make.sh` makes a key for tests in the folder `KEYS` when there is none.

`linux/build.sh` builds the same packages into a program for Linux, `build/tool`. It reads the same images,
measures, and tests the readers with damaged images and the queue with a device that breaks the rules.

## Screens

`screen` shows pictures for one client, the program that puts all windows together. The pictures are memory of the
client, and the card reads them from there. `screen` cannot see them.

- `Add` tells about a picture once. `Show` puts it on a screen with the next frame. The offer goes through shared
  memory, and only a service that sleeps gets a message.
- For each frame the client hears its number and its time, and for each picture when nobody reads it any more. Of
  several pictures for the same frame only the last one is seen.
- `NextFrame` says when the next frame comes, so the client can sleep until shortly before that.
- `MovePointer` needs no frame.
- The client waits for one number in shared memory, together with those of other services, by `call.WaitAny`. When
  `screen` ends, however it ends, the core changes that number. `Again` begins with the new one, which gets the same
  pictures.

A virtio card has no beat of its own. `screen` counts the frames, as often as the screen says that it shows one, or 60
times in a second. It uses no functions of the card for drawing.

`tests/screens/watch.py` starts a system and compares every pixel of the screen with what `paint` drew:

    system/make.sh paint.cpio KEYS system/paint.services
    tests/screens/watch.py paint.cpio DISK

`system/sizes.services` changes the size of the screens from outside, with SCREENS=2 also of a second one, and in
`system/frailpaint.services` the service fails every 1.1 seconds. In `system/lostpaint.services`, with LOST=3, three
clients fail before the one that is compared.

The package `glass` joins the screen and the input for the one program with the runtime that draws the desktop. That
program draws a whole frame into memory of its own and says which part changed. `glass` copies this part into a picture
that the screen does not read right now, brings the pictures back when a service failed, and tells when the screen has
another size.

`tests/window` has a program with a window and text. It is built for Linux too, and there it writes the pixels that have
to be on the screen. The test presses keys and moves the pointer by chance:

    tests/window/build.sh DRAWING
    system/make.sh window.cpio KEYS system/window.services
    tests/window/watch.py window.cpio DISK FONT SEED ROUNDS

DRAWING is a folder with the packages for fonts and drawing, which are not part of this repository.

## Windows

`compositor` is the desktop. Programs connect to its socket among the files and speak Wayland with it, over `pairs` with
the memory of their pictures as handles in parcels. The package `lines` has both ends of such a connection.

What the desktop does lies in the package `desktop`, which makes no system calls. It gets bytes and memory, and gives
events and points back. A picture is copied when the program commits it, so that a program that ends or changes its
memory later changes nothing on the screen, and only what changed is drawn again. It draws with the processor.

It knows `wl_compositor`, `wl_subcompositor`, `wl_shm` with 32 bits for each pixel, `wl_seat` with pointer and keyboard,
`wl_output`, `xdg_wm_base` 5 with windows and menus, `wl_data_device_manager` 3 for the clipboard and for dragging things
from one window to another, `wp_viewporter`, `wp_cursor_shape_manager_v1` with one shape, and `xdg_decoration`, where it
leaves the borders to the program. With `zwlr_layer_shell_v1` 4 programs show panels, docks, and backgrounds, and large
windows leave free what these keep. `zwlr_foreign_toplevel_manager_v1` 3 lists the windows of all programs,
and with `zsingularity_preview_manager_v1` 1 a program gets the picture of one of them, also when it was put away.
`xdg_output` tells the size of the screen. There is one screen, and no touch, and no picture from a graphics card.

Around windows it knows `xdg_activation` to bring a window to the front for another program, `zxdg_exporter_v2` and
`zxdg_importer_v2` for dialogs that belong to the window of another program, `wp_fractional_scale` which always says 1,
`wp_single_pixel_buffer`, and `wp_presentation` with the time at which a picture was seen. `zwp_primary_selection`
pastes with the middle button what was marked last. `ext_idle_notifier_v1` 2 tells when nobody has touched the keys or
the pointer for some time, and `zwp_idle_inhibit` lets a film prevent that.

For letters that no key has there are `zwp_text_input_v3`, `zwp_input_method_v2`, and `zwp_virtual_keyboard_v1`: one
program can write into the field of another, show its proposals beside the cursor, and take the keys meanwhile.

Programs get pictures of the screen with `zwlr_screencopy_manager_v1` 3, and films of the screen, of one window, or of the
pointer with `ext_image_copy_capture_manager_v1`. `ext_foreign_toplevel_list_v1` names the windows for that.
`ext_session_lock_v1` locks the screen: from then on it shows only what the lock draws, and only the lock gets keys. When
the lock fails the screen stays black until another program takes the lock over.

Every program that reaches the socket of the compositor can take pictures of the screen, lock it, and write into the
fields of others.

The second word of the compositor names the keymap, a file in the text format of XKB. Programs get it as memory that they
can only read. `desktop/keys/us.xkb` is a US keyboard. Without a keymap programs get only the numbers of the keys.

`tests/desktop` runs on any computer. Five programs ask for windows, menus, parts, and nonsense by chance, and after each
step the screen that was drawn in parts has to be the same as one that is drawn whole. In the end no memory may be left:

    foundationc build tests/desktop -o build/desktoptest
    build/desktoptest SEED STEPS

`tests/compositor` opens three windows on SIX, moves and closes them from outside, and compares every pixel:

    tests/compositor/build.sh
    system/make.sh panes.cpio KEYS system/panes.services
    tests/compositor/disk.sh DISK
    tests/compositor/watch.py panes.cpio DISK

In `system/frailpanes.services` the screen fails every 1.1 seconds meanwhile.

The package `window` is for a program with the runtime that has one window. `Open` waits for the desktop, `Show` takes a
picture from the memory of the program, and `Next` gives what happens: keys, the pointer, another size, the wish to
close. The program draws its borders itself. `Copy` offers a text to other programs, and after `Paste` the text of another
one comes as something that happened, up to 16 MB of it. Nobody waits meanwhile, also when the other program is slow.

The bytes go through a way that has a writer and a reader, in memory that both see (package `flows`). `tests/clipboard` and
`wl-copy` and `wl-paste` copy words and two megabytes in both directions:

    tests/compositor/build.sh
    tests/clipboard/build.sh
    tests/clipboard/box.sh ROOT box WL-COPY WL-PASTE
    system/make.sh clipboard.cpio KEYS system/clipboard.services box
    tests/compositor/disk.sh DISK
    tests/clipboard/watch.py clipboard.cpio DISK

`about` is such a program. It shows the release that `sinit` checked, which it gets with the thing `release`.
`tests/about` compares it on the screen with the same drawing on Linux, while the pointer moves it, presses its button,
and gives the keys to another place:

    tests/compositor/build.sh
    tests/about/build.sh DRAWING
    RELEASE=NAME system/make.sh about.cpio KEYS system/about.services
    tests/compositor/disk.sh DISK font.ttf
    tests/about/watch.py about.cpio DISK font.ttf NAME

The packages `frame` and `interface` draw. They use `browser.fonts`, `browser.raster`, and `browser.shapes`, which are not
part of this repository: DRAWING is a folder with them. `frame` has the shadow, the title, and the button that closes, and
writes letters. `interface` shows a program of `foundation.ui` in a window:

    interface.Run<State>(interface.Place { Socket = "/desktop" Fonts = files }, "Title", 720, 560, $state, draw)

The program is the same as for `foundation.ui.window`, and its boxes follow the same formulas. It needs the package
`foundation.ui` of 1.8. These things are missing: letters are those of a keyboard of the USA, and the pointer is always an arrow. `tests/interface` uses a form with buttons, a switch, a bar, a
field, and the wheel, and compares each picture with the one of Linux:

    tests/interface/build.sh DRAWING
    system/make.sh form.cpio KEYS system/form.services
    tests/compositor/disk.sh DISK plain.ttf bold.ttf
    tests/interface/watch.py form.cpio DISK plain.ttf bold.ttf

Programs for Linux can have windows too, see
[linux.md](linux.md).

## Input

`input` drives up to 16 keyboards, mice, tablets, and touch screens for one client, the program that decides which
window hears what. An event has a time, a device, a kind, a code, and a value. Kinds and codes have the numbers of
the input layer of Linux, which virtio devices send too.

- Events that belong together, such as both directions of a mouse, end with one of the kind `End`. They arrive all or
  not at all.
- A client that joins late or was too slow gets the state of a device: an event of the kind `Anew`, every key that is
  down, every place, every finger, then `End`. Whatever is missing there is released.
- `Name`, `Identity`, `Has`, and `Range` tell what a device is, which codes it sends, and between which values.
- `SetLights` turns the lights of a keyboard on and off.
- The client waits for one number in shared memory, as with `screen`. After `input` failed, `Again` begins with the new
  one, and the client releases everything that was down.

- With a gate to `slots`, devices can come and go. A new one is told with the kind `Came`, and its state follows. One
  that left is told with `Gone`, and the client lets go everything that was held on it. `Count` grows with new devices,
  and `IsThere` says whether a number belongs to one.

Limits: 768 keys, 64 axes, and 32 fingers for each device.

`tests/inputs/press.py` starts a system, presses keys and moves mice and fingers by chance, and compares every event
with what `hear` says:

    system/make.sh hear.cpio KEYS system/hear.services
    tests/inputs/press.py hear.cpio DISK SEED COUNT

In `system/frailhear.services` the service fails every 0.9 seconds. With FRAIL=1 the test then compares what is down. In
`system/losthear.services`, with LOST=3, three clients fail while all lights are on.

## Devices that come and go

`slots` looks after the ports of PCI Express whose devices can be changed while the system runs. When a device is
plugged in, it turns the power on, waits for the link, and gives the device addresses from the stretch that the
firmware kept for the port. When somebody wants to take one out, it tells all drivers and turns the power off after
each of them has let go of the device, or after five seconds.

A driver uses the package `slots`: `Begin` with a gate to its own door, `StateOf` for each device, and `Seen` when it has
done what a change asks for. It may begin with a device only while its slot is `Ready`. `input` does this. `disk`, `net`,
and `screen` find their devices only when they start.

Limits: 32 slots and 16 drivers. A switch with more ports behind a slot gets no power. The firmware has to leave the
ports to the system. In QEMU that takes `-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off`.

`tests/inputs/plug.py` plugs keyboards and mice in and pulls them out again, also with buttons held down:

    system/make.sh plug.cpio KEYS system/plug.services
    tests/inputs/plug.py plug.cpio DISK SEED COUNT

In `system/frailplug.services` the program that looks after the slots fails every 0.7 seconds.
